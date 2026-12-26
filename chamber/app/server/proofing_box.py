#!/usr/bin/env python3
"""The temperature in the proofing box, for the iPhone app in ../ios.

There are two of them: the covered Shimmer, which sends its temperature by
radio every four seconds or so, and the base station in its USB dock, which
passes that on and has a sensor of its own. Either can be the one in the box.
This reads the dock, keeps half a day of it, a value a minute, and serves
it to the app (GET /temperature.json) on the home Wi-Fi.
It runs wherever the dock is plugged in: on a Mac to try it, on the Pi for
good. The app finds it by the name it gives itself there, not by address.

    ./proofing_box.py                 # finds the dock
    ./proofing_box.py --port /dev/cu.usbserial-XXXX1
    ./proofing_box.py --docked box    # the base station is the one in the box
    ./proofing_box.py --monitor http://localhost:8790   # while monitor.py has the dock
    ./proofing_box.py --demo          # no dock: a box warming up

The dock has two serial ports. The first only programs the Shimmer, and
opening it holds the chip in reset, so this never does; the second has the
readings.

With --ntfy <topic> it also tells the phone, through the ntfy app, when a box
that was right has been too cold or too warm for a few minutes. That goes over
the internet; nothing else here does.

Python 3.7 or later, standard library only.
"""
import argparse
import collections
import fcntl
import glob
import json
import math
import os
import re
import select
import struct
import subprocess
import sys
import termios
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8081
SERVICE = "_proofing-box._tcp"  # what the app looks for
LOW, HIGH = 25.0, 29.0  # around the 27 the dough wants
SMOOTH_S = 30  # the reading shown is the middle one of this long: the sensor jitters
STALE_S = 60  # by radio it comes every 4 s, and one in three may be lost; older than this, there is none
KEEP_S = 12 * 3600
ALERT_AFTER_S = 5 * 60  # a lid lifted isn't an alarm


# -- what the Shimmer says ---------------------------------------------------------

SYNC, ESCAPE = 0x7E, 0x7D
MAX_FRAME = 300


def crc16(data):
    """TinyOS's: CCITT, from 0."""
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


class Frames:
    """TinyOS's serial frames out of a stream of bytes: between two 7E, with
    7E and 7D sent as 7D and the byte ^ 20, and a CRC (low byte first) at the
    end. One that is damaged is dropped."""

    def __init__(self):
        self.frame, self.escaped, self.lost = bytearray(), False, True

    def feed(self, data):
        out = []
        for byte in data:
            if byte == SYNC:
                f = bytes(self.frame)
                if not self.lost and not self.escaped and len(f) > 2 \
                        and crc16(f[:-2]) == struct.unpack("<H", f[-2:])[0]:
                    out.append(f[:-2])
                self.frame, self.escaped, self.lost = bytearray(), False, False
            elif self.lost:
                continue
            elif byte == ESCAPE:
                self.escaped = True
            else:
                self.frame.append(byte ^ 0x20 if self.escaped else byte)
                self.escaped = False
                self.lost = len(self.frame) > MAX_FRAME
        return out


def message(frame):
    """A frame's active message: (type, sender, payload), or None for another
    kind of frame. 45 comes before one that wants no answer; 44, and a number,
    before one that does."""
    at = {0x45: 1, 0x44: 2}.get(frame[0])
    if at is None or len(frame) < at + 8 or frame[at] != 0:
        return None
    _to, sender, length, _group, kind = struct.unpack(">HHBBB", frame[at + 1:at + 8])
    payload = frame[at + 8:]
    return (kind, sender, payload) if len(payload) == length else None


TEMPERATURE = 0x56  # from the base station: its own; by radio: the sender's
BY_RADIO = 0x57  # a packet it heard: who sent it, its type, how strong it was, and what it said
RADIO_SENDER = 1
BOX, OTHER = "box", "other"  # where a temperature is from, as the app is told
UNITS = {False: "base station", True: "covered Shimmer"}  # by whether it is heard by radio
CAN_BE = -20, 60  # a wire that is off, or a sensor out of its range, gives -50 or 81


def temperature(said):
    """Whether a message's temperature came by radio, and what it is; None for
    any other message. The sensor gives 0 to 1 V for -50 to 150 degrees; it is sent
    in hundredths of a millivolt, after a count and before the supply's
    millivolts."""
    if said is None:
        return None
    by_radio, (kind, _, payload) = False, said
    if kind == BY_RADIO and len(payload) >= 4:
        sender, kind = struct.unpack(">HB", payload[:3])
        by_radio, payload = True, payload[4:]
        if sender != RADIO_SENDER:
            return None
    if kind != TEMPERATURE or len(payload) != 6:
        return None
    return by_radio, struct.unpack(">HHH", payload)[1] / 500 - 50


# -- the dock ----------------------------------------------------------------------

def docks():
    """The readings' ports of the docks plugged in. Never the first of a
    dock's two."""
    found = glob.glob("/dev/serial/by-id/*-if01-port0")
    for path in glob.glob("/dev/cu.usbserial-*1"):
        if os.path.exists(path[:-1] + "0"):
            found.append(path)
    return sorted(found)


def holds_in_reset(port):
    """Whether it is a dock's first port, whatever name it was given by."""
    if re.search(r"/cu\.usbserial-.*0$|/tty\.usbserial-.*0$|-if00-port0$", port):
        return True
    return os.path.realpath(port) in map(os.path.realpath, glob.glob("/dev/serial/by-id/*-if00-port0"))


def open_port(path):
    """115200 baud, 8N1, the bytes as they come, and to nobody else: two
    readers would each get half of them."""
    fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, termios.TIOCEXCL)
        t = termios.tcgetattr(fd)
        t[0], t[1], t[3] = termios.IGNBRK, 0, 0
        t[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        t[4] = t[5] = termios.B115200
        t[6][termios.VMIN], t[6][termios.VTIME] = 0, 0
        termios.tcsetattr(fd, termios.TCSANOW, t)
        termios.tcflush(fd, termios.TCIFLUSH)
    except BaseException:
        os.close(fd)
        raise
    return fd


def listen(fd, heard):
    """Gives heard each temperature that comes, and whether by radio, until the port goes or says
    nothing for a while."""
    frames, last = Frames(), time.monotonic()
    while time.monotonic() - last < STALE_S:
        if not select.select([fd], [], [], 1)[0]:
            continue
        data = os.read(fd, 1024)
        if not data:
            raise OSError("the dock was unplugged")
        for frame in frames.feed(data):
            got = temperature(message(frame))
            if got is not None:
                last = time.monotonic()
                heard(*got)
    raise OSError("no temperature from the dock for %d s" % STALE_S)


def read_dock(port, heard):
    """Reads the dock for good: one that isn't there, or goes, is tried again."""
    said = None
    while True:
        try:
            path = port or next(iter(docks()), None)
            if path is None:
                raise OSError("no dock is plugged in")
            fd = open_port(path)
            try:
                listen(fd, heard)
            finally:
                os.close(fd)
        except (OSError, termios.error) as e:
            if str(e) != said:  # once, not every few seconds
                said = str(e)
                print("%s; trying again" % said, file=sys.stderr, flush=True)
        time.sleep(3)


MONITORS = {"box": BOX, "other": OTHER}  # its names for them


def read_monitor(url, heard, since, placed, seen):
    """The temperatures from monitor.py's page, which has the dock to itself
    while it runs. What it has kept comes first; since says from when, for
    each sensor. placed is told whether the one in the box is the one heard by
    radio, which is the monitor's to say, and seen when each last said anything."""
    said, hours = None, KEEP_S / 3600
    while True:
        try:
            with urllib.request.urlopen("%s/data?hours=%g" % (url.rstrip("/"), hours), timeout=10) as r:
                page = json.loads(r.read())
            placed(not page["otherByRadio"])
            for key, whose in MONITORS.items():
                for at, celsius in page[key]:
                    if at > since[whose]:
                        since[whose] = at
                        heard(whose, celsius, at)
                # It leaves out what can't be, and says that it did, also long
                # after the last it heard: that time says if it is still so.
                info = page.get(key + "Info") or {}
                if info.get("heard"):
                    seen(whose, info["heard"])
                    if info.get("fault"):
                        heard(whose, None, info["heard"])
            hours = 0.1
        except (OSError, ValueError, KeyError, TypeError) as e:
            if str(e) != said:
                said = str(e)
                print("no readings from the monitor: %s; trying again" % said, file=sys.stderr, flush=True)
        time.sleep(5)


def demo(whose, now):
    """A box that warms up over 20 minutes and then wanders about 27, and the
    other one in the kitchen beside it."""
    minutes = now / 60 % 240
    if whose == OTHER:
        return 22.4 + 0.5 * math.sin(minutes / 30) + 0.05 * math.sin(now)
    return 27 - 6 * math.exp(-minutes / 6) + 0.6 * math.sin(minutes / 14) + 0.05 * math.sin(now)


# -- what is kept ------------------------------------------------------------------

class Sensor:
    """One sensor's readings: the newest, and a mean for each minute, in a file as
    well, so a restart doesn't lose the graph."""

    def __init__(self, path=None, now=None):
        self.path = path
        self.recent = collections.deque()
        self.minutes = collections.deque()
        self.minute, self.sum, self.count = None, 0.0, 0
        self.fault_at = None
        self.seen_at = None  # when it last said anything, right or not
        self.lock = threading.Lock()
        if path:
            self._load(time.time() if now is None else now)

    def _load(self, now):
        try:
            with open(self.path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return
        for line in lines:
            try:
                at, celsius = line.split(",")
                at, celsius = int(at), float(celsius)
            except ValueError:
                continue
            if now - KEEP_S <= at <= now and math.isfinite(celsius):
                self.minutes.append((at, celsius))
        # What is too old goes from the file here, and only here.
        with open(self.path + ".new", "w", encoding="utf-8") as f:
            f.writelines("%d,%.2f\n" % m for m in self.minutes)
        os.replace(self.path + ".new", self.path)

    def seen(self, at):
        with self.lock:
            self._seen(at)

    def _seen(self, at):
        self.seen_at = at if self.seen_at is None else max(at, self.seen_at)

    def add(self, celsius, now):
        """One that can't be, or None, is told as a fault, and isn't kept."""
        with self.lock:
            self._seen(now)
            if celsius is None or not CAN_BE[0] < celsius < CAN_BE[1]:
                self.fault_at = now
                return
            self.recent.append((now, celsius))
            while self.recent[0][0] < now - SMOOTH_S:
                self.recent.popleft()
            minute = int(now // 60) * 60
            if self.minute != minute:
                self._close()
                self.minute, self.sum, self.count = minute, 0.0, 0
            self.sum += celsius
            self.count += 1
            while self.minutes and self.minutes[0][0] < now - KEEP_S:
                self.minutes.popleft()

    def _close(self):
        """The minute that is over is kept."""
        if not self.count:
            return
        kept = (self.minute, round(self.sum / self.count, 2))
        self.minutes.append(kept)
        if self.path:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write("%d,%.2f\n" % kept)
            except OSError as e:
                print("couldn't keep a reading: %s" % e, file=sys.stderr, flush=True)

    def _celsius(self, now):
        if not self.recent or now - self.recent[-1][0] > STALE_S:
            return None
        values = sorted(c for _, c in self.recent)
        return round(values[len(values) // 2], 2)

    def celsius(self, now):
        """The temperature now; None when nothing has come for a while."""
        with self.lock:
            return self._celsius(now)

    def state(self, now):
        with self.lock:
            minutes = list(self.minutes)
            at = self.recent[-1][0] if self.recent else minutes[-1][0] if minutes else None
            # While it says both, the good ones count: one bad reading is a spike.
            celsius = self._celsius(now)
            faulty = self.fault_at is not None and now - self.fault_at <= STALE_S \
                and (at is None or self.fault_at - at > SMOOTH_S)
            return {"celsius": None if faulty else celsius, "fault": faulty, "readAt": at,
                    "seenAt": at if self.seen_at is None else self.seen_at, "minutes": minutes}


class Box:
    """Both sensors, and the range that the one in the box should be in."""

    def __init__(self, folder=None, low=LOW, high=HIGH, by_radio=True):
        self.by_radio = by_radio  # whether the one in the box is
        self.low, self.high = low, high
        self.sensors = {whose: Sensor(folder and os.path.join(folder, whose + ".csv")) for whose in (BOX, OTHER)}

    def add(self, whose, celsius, now):
        self.sensors[whose].add(celsius, now)

    def seen(self, whose, at):
        self.sensors[whose].seen(at)

    def placed(self, by_radio):
        self.by_radio = by_radio

    def celsius(self, now):
        return self.sensors[BOX].celsius(now)

    def state(self, now):
        other = UNITS[not self.by_radio]
        names = {BOX: "Box (%s)" % UNITS[self.by_radio], OTHER: other[0].upper() + other[1:]}
        return {"now": now, "low": self.low, "high": self.high,
                "sensors": [dict(self.sensors[whose].state(now), id=whose, name=names[whose])
                            for whose in (BOX, OTHER)]}


class Watch:
    """When to tell the phone: the box has been right, and has then been out
    of its range for a few minutes. Once each time, so an empty box, or one
    still warming up, says nothing."""

    def __init__(self, low, high):
        self.low, self.high = low, high
        self.was_right, self.out_since = False, None

    def look(self, celsius, now):
        """The words for the phone, or None."""
        if celsius is None:
            return None
        if self.low <= celsius <= self.high:
            self.was_right, self.out_since = True, None
            return None
        if not self.was_right:
            return None
        if self.out_since is None:
            self.out_since = now
        if now - self.out_since < ALERT_AFTER_S:
            return None
        self.was_right, self.out_since = False, None
        cold = celsius < self.low
        return ("Proofing box too %s" % ("cold" if cold else "warm"),
                "%.1f \u00b0C, should be %g to %g" % (celsius, self.low, self.high))


def push(server, topic, title, body):
    q = urllib.request.Request("%s/%s" % (server.rstrip("/"), topic), data=body.encode("utf-8"), method="POST",
                               headers={"Title": title, "Priority": "high", "Tags": "thermometer"})
    urllib.request.urlopen(q, timeout=10).close()


def keep_watch(box, topic, server):
    watch, words = Watch(box.low, box.high), None
    while True:
        now = time.time()
        words = watch.look(box.celsius(now), now) or words
        if words:
            try:
                push(server, topic, *words)
                words = None
            except (OSError, ValueError) as e:  # kept, and tried again
                print("couldn't tell the phone: %s" % e, file=sys.stderr, flush=True)
        time.sleep(20)


# -- the app's way in --------------------------------------------------------------

def make_server(box, host, port):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10  # for one that connects and says nothing

        def do_GET(self):
            if self.path.split("?", 1)[0] != "/temperature.json":
                self.send_error(404)
                return
            body = json.dumps(box.state(time.time())).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # a phone asks every few seconds: no log of it

    return ThreadingHTTPServer((host, port), Handler)


def advertise(port):
    """On a Mac, says on the network where this is, as avahi does on the Pi
    (proofing-box.avahi.service)."""
    if sys.platform != "darwin":
        return None
    return subprocess.Popen(["dns-sd", "-R", "Proofing box", SERVICE, "local", str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", help="the dock's second serial port (found by itself if not given)")
    p.add_argument("--dir", default=os.path.expanduser("~/.config/proofing-box"), help="where the readings are kept")
    p.add_argument("--host", default="0.0.0.0", help="the address to listen on (all, so a phone can reach it)")
    p.add_argument("--http-port", type=int, default=PORT)
    p.add_argument("--low", type=float, default=LOW)
    p.add_argument("--high", type=float, default=HIGH)
    p.add_argument("--ntfy", metavar="TOPIC", help="tell the phone when the box has been out of its range")
    p.add_argument("--ntfy-server", default="https://ntfy.sh")
    p.add_argument("--docked", choices=(BOX, OTHER), default=OTHER,
                   help="whether the base station's own sensor is the one in the box (default: other)")
    p.add_argument("--monitor", metavar="URL", help="ask monitor.py instead, and leave the dock alone")
    p.add_argument("--demo", action="store_true", help="made-up readings, and nothing is kept")
    a = p.parse_args()
    if a.ntfy is not None and not re.match(r"^[A-Za-z0-9_-]{1,64}$", a.ntfy):
        p.error("a topic has only letters, digits, _ and -")
    if not a.low < a.high:
        p.error("--low must be under --high")
    if a.port and holds_in_reset(a.port):
        p.error("%s is the dock's first port, which holds the Shimmer in reset: use the second" % a.port)
    if a.demo:
        box, now = Box(None, a.low, a.high), time.time()
        for whose, sensor in box.sensors.items():
            sensor.minutes.extend((int(now // 60 - i) * 60, round(demo(whose, now - i * 60), 2))
                                  for i in range(180, 0, -1))
    else:
        os.makedirs(a.dir, exist_ok=True)
        box = Box(a.dir, a.low, a.high, by_radio=a.docked == OTHER)
    server = make_server(box, a.host, a.http_port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if a.ntfy and not a.demo:
        threading.Thread(target=keep_watch, args=(box, a.ntfy, a.ntfy_server), daemon=True).start()
    told = advertise(server.server_address[1])
    print("serving the proofing box on port %d%s" % (server.server_address[1], ", made up" if a.demo else ""),
          flush=True)
    try:
        while a.demo:
            for whose in box.sensors:
                box.add(whose, demo(whose, time.time()), time.time())
            time.sleep(1)
        if a.monitor:
            read_monitor(a.monitor, box.add, {whose: sensor.minutes[-1][0] + 60 if sensor.minutes else 0
                                              for whose, sensor in box.sensors.items()},
                         box.placed, box.seen)
        radio = BOX if a.docked == OTHER else OTHER
        read_dock(a.port, lambda by_radio, celsius: box.add(radio if by_radio else a.docked, celsius, time.time()))
    except KeyboardInterrupt:
        pass
    finally:
        if told:
            told.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())

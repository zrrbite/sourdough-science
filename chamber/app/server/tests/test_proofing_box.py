import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import proofing_box as pb  # noqa: E402

# Caught from the real Shimmer, 2026-12-26, with what it had measured.
CAUGHT = [("7e4500ffff000006005601d095980b97d5d07e", 26.59),
          ("7e4500ffff000006005601d1959a0b95a6347e", 26.60),
          ("7e4500ffff000006005601d2959b0b9465fd7e", 26.60)]
# The older program's, with no temperature in it.
CAUGHT_BY_RADIO = "7e4500ffff0000130057000154d300ae06ffffff00000000ca240000008a397e"

# Made up, as the program for the box sends it: 27.0, at -60 dBm.
BY_RADIO_27 = "7e4500ffff00000a0057000156f1002a96640b9575f97e"


def framed(body):
    body += struct.pack("<H", pb.crc16(body))
    return b"\x7e" + b"".join(bytes([0x7D, b ^ 0x20]) if b in (0x7E, 0x7D) else bytes([b])
                              for b in body) + b"\x7e"


ODD = bytes([0x45, 0, 0xFF, 0xFF, 0, 1, 2, 0, 7, 0x7E, 0x7D])


class Wire(unittest.TestCase):
    def test_both_are_heard_and_nobody_else(self):
        everything = "".join(c for c, _ in CAUGHT) + CAUGHT_BY_RADIO + BY_RADIO_27
        said = [pb.message(f) for f in pb.Frames().feed(bytes.fromhex(everything))]
        got = [t and (t[0], round(t[1], 2)) for t in map(pb.temperature, said)]
        self.assertEqual(got, [(False, c) for _, c in CAUGHT] + [None, (True, 27.0)])
        kind, sender, payload = said[-1]
        for other in (b"\x00\x02" + payload[2:], payload[:-1], payload[:3], b""):
            self.assertIsNone(pb.temperature((kind, sender, other)))

    def test_crc_is_the_one_in_the_books(self):
        self.assertEqual(pb.crc16(b"123456789"), 0x31C3)

    def test_escapes_and_halves(self):
        f = pb.Frames()
        self.assertEqual(f.feed(b"\x01\x02" + framed(ODD)), [ODD])
        self.assertEqual(pb.message(ODD), (7, 1, b"\x7e\x7d"))
        self.assertEqual([f.feed(bytes([b])) for b in framed(ODD)][-1], [ODD])

    def test_a_damaged_frame_is_dropped_and_the_next_is_not(self):
        f, broken = pb.Frames(), bytearray(framed(ODD))
        broken[4] ^= 1
        self.assertEqual(f.feed(bytes(broken)), [])
        self.assertEqual(f.feed(framed(ODD)), [ODD])

    def test_noise_does_not_pile_up(self):
        f = pb.Frames()
        self.assertEqual(f.feed(b"\x7e" + b"x" * 5000), [])
        self.assertLessEqual(len(f.frame), pb.MAX_FRAME + 1)

    def test_not_a_message(self):
        for frame in (b"\x45", b"\x43\x01", ODD[:-1]):
            self.assertIsNone(pb.message(frame))

    def test_a_loose_wire_is_no_temperature(self):
        for centimv in (0, 65535):
            sensor = pb.Sensor()
            sensor.add(27.0, 0)
            for at in range(1, 61):
                sensor.add(pb.temperature((pb.TEMPERATURE, 0, struct.pack(">HHH", 1, centimv, 2967)))[1], at)
                state = sensor.state(at)
                # A bad one or two are a spike; after a while it is a fault.
                self.assertEqual((state["celsius"], state["fault"]), (27.0, False) if at <= 30 else (None, True))
            sensor.add(None, 61)
            self.assertTrue(sensor.state(61)["fault"])
            self.assertEqual((sensor.state(61)["readAt"], sensor.state(61)["seenAt"]), (0, 61))
            sensor.seen(50)  # never back in time
            self.assertEqual(sensor.state(61)["seenAt"], 61)
            self.assertFalse(sensor.state(61 + pb.STALE_S + 1)["fault"])  # silent now, whatever it was
            sensor.add(26.0, 62)
            self.assertEqual(sensor.state(62)["celsius"], 26.0)
            self.assertFalse(sensor.state(62)["fault"])
            self.assertEqual(sensor.minutes[0], (0, 27.0))


class Dock(unittest.TestCase):
    def test_the_port_that_resets_the_chip_is_known(self):
        for port in ("/dev/cu.usbserial-ABC0", "/dev/serial/by-id/usb-x-if00-port0"):
            self.assertTrue(pb.holds_in_reset(port))
        for port in ("/dev/cu.usbserial-ABC1", "/dev/serial/by-id/usb-x-if01-port0"):
            self.assertFalse(pb.holds_in_reset(port))

    def test_the_monitor_is_asked_and_nothing_is_heard_twice(self):
        class Monitor(BaseHTTPRequestHandler):
            pages = [{"box": [[100, 26.1], [160, 26.2]], "other": [], "otherByRadio": False}, {},
                     {"box": [[160, 26.2], [165, 26.3]], "other": [[90, 20], [165, 21.5]],
                      "otherByRadio": True, "boxInfo": {"fault": False, "heard": 167},
                      "otherInfo": {"fault": True, "heard": 168}}]

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dict(Monitor.pages.pop(0), now=170)).encode())

            def log_message(self, *args):
                pass

        server, heard = HTTPServer(("127.0.0.1", 0), Monitor), []
        placed, seen = [], {}
        threading.Thread(target=server.serve_forever, daemon=True).start()

        class Enough(Exception):
            pass

        def sleep(_):
            if not Monitor.pages:
                raise Enough

        with mock.patch.object(pb.time, "sleep", sleep), self.assertRaises(Enough):
            pb.read_monitor("http://127.0.0.1:%d/" % server.server_address[1], lambda *got: heard.append(got),
                            {pb.BOX: 100, pb.OTHER: 100}, placed.append, seen.__setitem__)
        server.shutdown()
        server.server_close()
        self.assertEqual(placed, [True, False])
        self.assertEqual(seen, {pb.BOX: 167, pb.OTHER: 168})
        self.assertEqual(heard.pop(), (pb.OTHER, None, 168))
        self.assertEqual(heard, [(pb.BOX, 26.2, 160), (pb.BOX, 26.3, 165), (pb.OTHER, 21.5, 165)])

    def test_a_real_terminal_is_read_until_it_goes(self):
        ours, theirs = os.openpty()
        fd = pb.open_port(os.ttyname(theirs))
        os.close(theirs)
        os.write(ours, bytes.fromhex(CAUGHT[0][0] + BY_RADIO_27))
        heard = []

        def hear(by_radio, celsius):
            heard.append((by_radio, round(celsius, 2)))
            if len(heard) == 2:
                os.close(ours)

        with self.assertRaises(OSError):
            pb.listen(fd, hear)
        os.close(fd)
        self.assertEqual(heard, [(False, 26.59), (True, 27.0)])


class Kept(unittest.TestCase):
    T = 1800000000

    def test_spikes_minutes_and_a_restart(self):
        t = self.T
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "readings.csv")
            box = pb.Sensor(path, now=t)
            self.assertEqual(box.state(t), {"celsius": None, "fault": False, "readAt": None, "seenAt": None,
                                            "minutes": []})
            for i in range(150):
                box.add(27.0 if i % 10 else 80.0, t + i)  # a spike now and then
            s = box.state(t + 150)
            self.assertEqual((s["celsius"], s["readAt"]), (27.0, t + 149))
            self.assertEqual([m[0] for m in s["minutes"]], [t, t + 60])
            self.assertIsNone(box.celsius(t + 149 + pb.STALE_S + 1))
            self.assertEqual(pb.Sensor(path, now=t + 200).state(t + 200)["seenAt"], t + 60)
            with open(path, "a") as f:
                f.write("rubbish\n%d,nan\n" % t)
            self.assertEqual(list(pb.Sensor(path, now=t + 200).minutes), s["minutes"])
            self.assertFalse(pb.Sensor(path, now=t + pb.KEEP_S + 200).minutes)
            with open(path) as f:
                self.assertEqual(f.read(), "")

    def test_the_phone_is_told_once_and_not_of_a_box_that_never_was_right(self):
        w, said = pb.Watch(25, 29), []
        a_day = [20] * 30 + [27] * 5 + [24] * 3 + [27] * 2 + [24] * 30 + [None] * 5 + [27] + [30] * 9
        for minute, c in enumerate(a_day):
            words = w.look(c, minute * 60)
            if words:
                said.append((minute, words[0]))
        self.assertEqual(said, [(45, "Proofing box too cold"), (81, "Proofing box too warm")])


class Served(unittest.TestCase):
    def test_the_app_is_answered(self):
        now, box = time.time(), pb.Box()
        box.add(pb.OTHER, 21, now)
        self.assertIsNone(box.celsius(now))
        box.add(pb.BOX, 26.4, now)
        self.assertEqual(box.celsius(now), 26.4)
        server = pb.make_server(box, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % server.server_address[1]
        try:
            with urllib.request.urlopen(url + "/temperature.json", timeout=5) as r:
                got = json.loads(r.read())
            self.assertEqual((got["low"], got["high"]), (25, 29))
            main, other = got["sensors"]
            self.assertEqual((main["id"], main["celsius"]), ("box", 26.4))
            self.assertAlmostEqual(main["readAt"], now, delta=1)
            self.assertEqual((other["id"], other["celsius"], other["fault"]), ("other", 21, False))
            self.assertEqual((main["name"], other["name"]), ("Box (covered Shimmer)", "Base station"))
            box.placed(False)
            self.assertEqual([s["name"] for s in box.state(now)["sensors"]], ["Box (base station)", "Covered Shimmer"])
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(url + "/", timeout=5)
            self.assertEqual(e.exception.code, 404)
            e.exception.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()

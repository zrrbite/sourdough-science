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

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import proofing_box as pb  # noqa: E402

# Caught from the real Shimmer, 2026-12-26, with what it had measured.
CAUGHT = [("7e4500ffff000006005601d095980b97d5d07e", 26.59),
          ("7e4500ffff000006005601d1959a0b95a6347e", 26.60),
          ("7e4500ffff000006005601d2959b0b9465fd7e", 26.60)]
# The older program's, with no temperature in it.
CAUGHT_BY_RADIO = "7e4500ffff0000130057000154d300ae06ffffff00000000ca240000008a397e"

# Made up, as the box's program is to send it: 27.0, at -60 dBm.
FROM_THE_BOX = "7e4500ffff00000a0057000156f1002a96640b9575f97e"


def framed(body):
    body += struct.pack("<H", pb.crc16(body))
    return b"\x7e" + b"".join(bytes([0x7D, b ^ 0x20]) if b in (0x7E, 0x7D) else bytes([b])
                              for b in body) + b"\x7e"


ODD = bytes([0x45, 0, 0xFF, 0xFF, 0, 1, 2, 0, 7, 0x7E, 0x7D])


class Wire(unittest.TestCase):
    def test_the_box_is_heard_by_radio_and_nobody_else(self):
        everything = "".join(c for c, _ in CAUGHT) + CAUGHT_BY_RADIO + FROM_THE_BOX
        said = [pb.message(f) for f in pb.Frames().feed(bytes.fromhex(everything))]
        self.assertEqual([pb.temperature(m) for m in said], [None] * 4 + [27.0])
        kind, sender, payload = said[-1]
        for other in (b"\x00\x02" + payload[2:], payload[:-1], payload[:3], b""):
            self.assertIsNone(pb.temperature((kind, sender, other)))

    def test_the_docked_ones_own_readings(self):
        got = [pb.temperature(pb.message(f), docked=True) for f in
               pb.Frames().feed(bytes.fromhex("".join(c for c, _ in CAUGHT) + CAUGHT_BY_RADIO))]
        self.assertEqual([c and round(c, 2) for c in got], [c for _, c in CAUGHT] + [None])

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
            self.assertIsNone(pb.temperature((pb.TEMPERATURE, 0, struct.pack(">HHH", 1, centimv, 2967)), docked=True))


class Dock(unittest.TestCase):
    def test_the_port_that_resets_the_chip_is_known(self):
        for port in ("/dev/cu.usbserial-ABC0", "/dev/serial/by-id/usb-x-if00-port0"):
            self.assertTrue(pb.holds_in_reset(port))
        for port in ("/dev/cu.usbserial-ABC1", "/dev/serial/by-id/usb-x-if01-port0"):
            self.assertFalse(pb.holds_in_reset(port))

    def test_a_real_terminal_is_read_until_it_goes(self):
        ours, theirs = os.openpty()
        fd = pb.open_port(os.ttyname(theirs))
        os.close(theirs)
        os.write(ours, bytes.fromhex(CAUGHT[0][0] + FROM_THE_BOX + FROM_THE_BOX))
        heard = []

        def hear(celsius):
            heard.append(round(celsius, 2))
            if len(heard) == 2:
                os.close(ours)

        with self.assertRaises(OSError):
            pb.listen(fd, hear)
        os.close(fd)
        self.assertEqual(heard, [27.0, 27.0])


class Kept(unittest.TestCase):
    T = 1800000000

    def test_spikes_minutes_and_a_restart(self):
        t = self.T
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "readings.csv")
            box = pb.Box(path, now=t)
            self.assertEqual(box.state(t), {"now": t, "celsius": None, "readAt": None, "low": 25.0, "high": 29.0,
                                            "minutes": []})
            for i in range(150):
                box.add(27.0 if i % 10 else 80.0, t + i)  # a spike now and then
            s = box.state(t + 150)
            self.assertEqual((s["celsius"], s["readAt"]), (27.0, t + 149))
            self.assertEqual([m[0] for m in s["minutes"]], [t, t + 60])
            self.assertIsNone(box.celsius(t + 149 + pb.STALE_S + 1))
            with open(path, "a") as f:
                f.write("rubbish\n%d,nan\n" % t)
            self.assertEqual(list(pb.Box(path, now=t + 200).minutes), s["minutes"])
            self.assertFalse(pb.Box(path, now=t + pb.KEEP_S + 200).minutes)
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
        box.add(26.4, now)
        server = pb.make_server(box, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % server.server_address[1]
        try:
            with urllib.request.urlopen(url + "/temperature.json", timeout=5) as r:
                got = json.loads(r.read())
            self.assertEqual(got["celsius"], 26.4)
            self.assertAlmostEqual(got["readAt"], now, delta=1)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(url + "/", timeout=5)
            self.assertEqual(e.exception.code, 404)
            e.exception.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()

# Proofing — the box's temperature on an iPhone

An app with one screen: the temperature in the box and at a second sensor, whether the box is
right for the dough (25 to 29 °C), and a graph of the last 1, 3 or 12 hours.

    covered Shimmer → radio → base station in its USB dock → Mac or Pi → Wi-Fi → iPhone

<img src="proofing.png" width="260" alt="The app with made-up readings: 27.6°, just right, and a graph of three hours. An earlier version, with one sensor">

An iPhone can't read the dock itself, so a small server does, on whichever
machine the dock is plugged into. The app finds it on the home Wi-Fi.

| | |
|---|---|
| [`server/proofing_box.py`](server/proofing_box.py) | reads the dock and serves the temperature. Standard library only |
| [`ios/`](ios/) | the app |

Two temperatures are shown. **Box** is the one that matters: it is shown large, judged
against the range, and told about. The other one is shown under it. One comes by radio
from the covered Shimmer, every four seconds or so (a third of them may be lost on the
way); the other is the base station's own, from the Shimmer in the dock. Either can be the
one in the box, and the app says which it is. The server can't tell where they are: it
goes by `monitor.py`, or, when it reads the dock itself, by `--docked box` if the base
station is the one in the box.

Under each temperature is when that Shimmer was last seen, to the second. After a minute
with nothing from it, its temperature gives way to "Silent". One that
says what can't be, such as 81 °C, is shown as a fault: a wire may be off.

**The sensors have not been checked against another thermometer.** Until they have,
the numbers may be off by a degree or more.

## Trying it on the Mac

    chamber/app/server/proofing_box.py --demo     # made-up readings, no dock
    chamber/app/server/proofing_box.py            # the real ones

Only one program can read the dock at a time. While `monitor.py` has it, get the
temperatures from that instead, with `--monitor http://localhost:8790`. The Mac has to stay awake, and may ask whether Python can accept
connections: it has to, for the phone to get in. Stop it when the dock moves to
the Pi, since the app shows whichever of the two it finds first.

## The app on the phone

1. Open `ios/Proofing.xcodeproj` in Xcode. Under *Signing & Capabilities*,
   choose your team, or put it in `ios/Team.xcconfig` (`Config.xcconfig` says how).
2. Pick the phone at the top of the window and press Run.
3. Say yes when it asks about the local network.

With a free Apple Account an install lasts 7 days, and a phone holds three such apps.

`ios/check.sh` builds the app's package and runs its tests on the Mac.

## On the Pi

[`server/proofing-box.service`](server/proofing-box.service) runs it from boot;
how to install it is at the top of the file. Not tried on the Pi yet.

## Told when it goes wrong

The app only looks while it is open. To be told otherwise, install the
[ntfy](https://ntfy.sh) app, subscribe to a topic with a name nobody would guess, and give
it to the server:

    proofing_box.py --ntfy <topic>

It says so once when the box has been right and then has been outside 25 to 29 °C
(`--low`, `--high`) for five minutes. An empty box, or one still warming up, says
nothing. A sensor or server that goes quiet isn't told either: the app shows
that, the notifications don't. Anyone who knows the topic can read it.

## Tests

    cd chamber/app/server && python3 -m unittest discover -s tests -t .
    chamber/app/ios/check.sh

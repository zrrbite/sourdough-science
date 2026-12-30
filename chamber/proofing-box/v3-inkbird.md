# V3: Inkbird

![V3: the V2 thermostat feeds an Inkbird controller, which switches the mat](v3-inkbird.svg)

An Inkbird ITC-308 WiFi takes over the control, and the kitchen Pi shows the box temperature. The
V2 thermostat stays, as an independent cut-out.

This follows Martin's build plan of 25 December 2026, which chose the WiFi model because the box
will not stand close enough to the Pi for a cable. The idea is older in this repository: option 2 in
[the chamber design, §15](../../docs/superpowers/specs/2026-09-13-fermentation-chamber-design.md)
("ITC-308 plug-in thermostat + heat mat, ~€50") and
[the controller section of the temperature note](../../notes/holding-temperature.md#an-inkbird-style-controller-in-a-box).
The design spec set it aside because it *"holds but does not log"*. Over WiFi the Pi can do that.

## Parts

- [ ] Everything from [V2](v2-heat-mat.md)
- [ ] **Inkbird ITC-308 WiFi,** [549 DKK at TBS Grillshop](https://tbsgrillshop.dk/shop/582-elektroniske-styringer-til-roegeovne-eller-mi/2514-inkbird-itc-308-termostat-med-wifi-temperatur/),
      230 V and in stock on 26 December 2026. The page does not name the plug, so ask the shop.

With the 50 L box and the Dragon mat that comes to about 960 DKK before shipping, plus the V2
thermostat.

**Is the V2 thermostat worth buying just as a backup?** For runs while you are home, you can do
without it and plug the Inkbird straight into the wall. For overnight or unattended proofs, get
it. The 25 December plan does not have one, and there a relay stuck on, or an Inkbird probe that
has slipped out of the box, would keep the mat heating.

## Wire it, all with ordinary plugs

**Wall → V2 thermostat → Inkbird → HEATING socket → mat**

- **The order matters.** The thermostat, set to **3°C above the target** (30°C here), normally stays on and just passes power
  through. If the Inkbird's relay sticks on, the box passes 30°C and the thermostat cuts power to
  everything.
- **A dark Inkbird,** which also drops off the Pi, **means the backup has tripped.** Find out why before you carry on.
  The thermostat switches back on by itself when the box cools.
- **Leave the COOLING socket empty.**
- **Both probes go in the air,** side by side, where the V2 probe was. Tape both cables down.

## Settings

| Code | Meaning | Default | Set to | Why |
| --- | --- | --- | --- | --- |
| TS | Target | 25°C | **27.0** | Heating stops here. The 25 December plan uses 26 for bread and 27 for starter |
| HD | Heating differential | 2.0 | **0.5** | Heating restarts at TS − HD, so at 26.5°C. The default would let it fall to 25°C |
| CD | Cooling differential | 2.0 | 2.0 | Not used |
| AH | High alarm | 90°C | **28** | 1°C above the target and the top of the 25 to 28°C range, so it warns before the backup trips. That plan had 35°C, which is late for a 27°C proof |
| AL | Low alarm | −40°C | **24** | Catches an open lid or a dead mat. It will also sound while a cold box warms up |
| PT | Compressor delay | See the manual | **0** | Only matters for cooling |
| CA | Calibration | 0 | Your offset | From a stirred ice bath, which is 0°C |

**For another target** in the 24–35°C range, move AH, AL and the backup along with TS.

Codes, defaults and behaviour are from the
[ITC-308 instructions](https://www.themaltmiller.co.uk/wp-content/uploads/2017/04/ITC-308-%E2%80%8BInstructions.pdf).
They describe the plain model. The WiFi one should match, but check its own leaflet. Accuracy is ±1°C, which is why CA is
worth setting.

## Temperature on the kitchen Pi

**Not tried yet;** it has to wait for the unit. The Inkbird is a Tuya device inside, and the
[tuya-local definition for this model](https://github.com/make-all/tuya-local/blob/main/custom_components/tuya_local/devices/inkbird_itc308_thermostat.yaml)
lists what it reports:

| Reading | Data point |
| --- | --- |
| Air temperature, in tenths of a degree | 104 |
| Target, in tenths of a degree | 106 |
| High, low and probe-fault alarms | 111, 112, 113 |
| Heating or idle (3 is heating) | 115 |

1. **Pair it with the Smart Life app,** not the Inkbird app. It needs a
   [2.4 GHz network that is not hidden](https://www.inkbird.com/cdn/shop/files/ITC-308-WIFI_user_manual_english.pdf),
   the same one the Pi is on.
2. **Fetch the local key** with a free Tuya developer account and the
   [TinyTuya](https://github.com/jasonacox/tinytuya) wizard. The key changes if the Inkbird is
   removed and paired again.
3. **Give it a fixed address** in the router.
4. **Read it from the Pi, and only read.** The Inkbird keeps control, so the box carries on when
   the Pi or the WiFi is down.

Close the Smart Life app while the Pi reads: TinyTuya notes that these devices accept one local
connection at a time.

## Test it before the first overnight proof

- [ ] **Backup:** set the thermostat to 25°C with the box at 27°C. The Inkbird should go dark.
      Set it back to 30°C.
- [ ] **Power cut:** unplug everything for a minute. Both devices should come back **with their
      settings and switched on**. If the thermostat does not, it cannot be the backup.
- [ ] **Overshoot:** run 3 hours with a tub of water. If the air peaks near 28°C, lower TS by
      half a degree so that the alarm and backup stay quiet.
- [ ] **Probe fault:** by the manual, a broken probe stops the heating and sounds the buzzer. A
      probe that has merely fallen out of the box does neither, and this is what the backup's
      own, separately taped probe is for.

## What it still does not do

- **Measure the dough.** Its one probe reads the air. Check the dough with a food thermometer.
- **Cool.** In a kitchen above 27°C, the box only slows the warming.
- **Know when the dough is done.** Shimmer 2 and your eyes judge the rise, which makes it the most
  useful Shimmer in this version.

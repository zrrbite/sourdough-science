# V3: Inkbird

![V3: the V2 thermostat feeds an Inkbird controller, which switches the mat](v3-inkbird.svg)

An Inkbird ITC-308 takes over the control. The V2 thermostat stays, as an independent cut-out.

This builds on two earlier ideas in this repository: option 2 in
[the chamber design, §15](../../docs/superpowers/specs/2026-09-13-fermentation-chamber-design.md)
("ITC-308 plug-in thermostat + heat mat, ~€50") and
[the controller section of the temperature note](../../notes/holding-temperature.md#an-inkbird-style-controller-in-a-box).
The design spec set it aside because it *"holds but does not log"*. Here the Shimmers are meant
to do the logging.

## Parts

- [ ] Everything from [V2](v2-heat-mat.md)
- [ ] **Inkbird ITC-308, EU plug.** [€39.99 at Inkbird's EU shop](https://eu.inkbird.com/products/temperature-controller-itc-308)
      when checked. The page does not state the plug type, so confirm it.

The plain model is enough. The Wi-Fi model adds an app, which this design does not need.

## Wire it, all with ordinary plugs

**Wall → V2 thermostat → Inkbird → HEATING socket → mat**

- **The order matters.** The thermostat, set to **30°C**, normally stays on and just passes power
  through. If the Inkbird's relay sticks on, the box passes 30°C and the thermostat cuts power to
  everything.
- **A dark Inkbird therefore means the backup has tripped.** Find out why before you carry on.
  The thermostat switches back on by itself when the box cools.
- **Leave the COOLING socket empty.**
- **Both probes go in the air,** side by side, where the V2 probe was. Tape both cables down.

## Settings

| Code | Meaning | Default | Set to | Why |
| --- | --- | --- | --- | --- |
| TS | Target | 25°C | **27.0** | Heating stops here |
| HD | Heating differential | 2.0 | **0.5** | Heating restarts at TS − HD, so at 26.5°C. The default would let it fall to 25°C |
| CD | Cooling differential | 2.0 | 2.0 | Not used |
| AH | High alarm | 90°C | **29** | Warns before the backup trips at 30°C |
| AL | Low alarm | −40°C | **24** | Catches an open lid or a dead mat. It will also sound while a cold box warms up |
| PT | Compressor delay | See the manual | **0** | Only matters for cooling |
| CA | Calibration | 0 | Your offset | From comparing its probe with the kitchen thermometer |

Codes, defaults and behaviour are from the
[ITC-308 instructions](https://www.themaltmiller.co.uk/wp-content/uploads/2017/04/ITC-308-%E2%80%8BInstructions.pdf).
Newer variants may differ, so check the leaflet in the box. Accuracy is ±1°C, which is why CA is
worth setting.

## Test it before the first overnight proof

- [ ] **Backup:** set the thermostat to 25°C with the box at 27°C. The Inkbird should go dark.
      Set it back to 30°C.
- [ ] **Power cut:** unplug everything for a minute. Both devices should come back **with their
      settings and switched on**. If the thermostat does not, it cannot be the backup.
- [ ] **Overshoot:** run 3 hours with a tub of water. If the air peaks near 29°C, lower TS by
      half a degree so that the alarm and backup stay quiet.
- [ ] **Probe fault:** by the manual, a broken probe stops the heating and sounds the buzzer. A
      probe that has merely fallen out of the box does neither, and this is what the backup's
      own, separately taped probe is for.

## What it still does not do

- **Log.** That waits for the Shimmers' live link.
- **Cool.** In a kitchen above 27°C, the box only slows the warming.
- **Know when the dough is done.** It holds the air; Shimmer 2 and your eyes judge the rise.

# Proofing box: three versions

> **Status, 2026-12-26: designs only.** Nothing here has been bought, built or measured. Temperatures
> and times marked *(model)* come from the estimate at the end of this page.

A styrofoam box that keeps dough at about **27°C** and shows what the dough is doing. Each
version keeps the box and the sensors from the one before and changes only the heat.

| | [V1: warm water](v1-warm-water.md) | [V2: heat mat](v2-heat-mat.md) | [V3: Inkbird](v3-inkbird.md) |
| --- | --- | --- | --- |
| **Heat** | Closed bottles of warm water | 20 W seedling mat | The same mat |
| **Control** | You, by refreshing the water | A plug-in mat thermostat | Inkbird ITC-308 WiFi, with the V2 thermostat as backup |
| **Temperature on the kitchen Pi** | No | No | Yes, over WiFi (not tried yet) |
| **Air temperature** | Drifts by a few degrees | Held, but how tightly depends on the thermostat | 26.5–27°C at the probe, plus some overshoot |
| **Alarm** | No | No | Yes, high and low |
| **Suits** | A proof of a few hours, with you at home | Long proofs, cold kitchens | The same, with a tighter band and alarms |
| **New parts** | Box, two bottles | Mat, thermostat, rack, tile | Inkbird, 549 DKK |

**Start with V1.** Move on when you refresh the water more than once per bake, or want to proof
overnight. **If you go straight to V3, which is Martin's plan of 25 December,** buy the V2 parts
and the Inkbird together: V3 uses every one of them.

This is a gentler relative of [Stage 0](../stage0/), which holds up to 45°C and logs for
experiments. At 27°C a mat is enough, so the ceramic emitter and its
[fire risk next to polystyrene](../ORDER.md) are not needed.

## The parts all three share

- **Box:** the **50 L** [flamingokasse at Harald Nyborg](https://www.harald-nyborg.dk/flamingokasse-med-laag),
  54.7 × 33.1 × 27.9 cm inside. It was 79–89 DKK, sold out online and in stock in most shops,
  on 25–26 December 2026. The 40 L one is only 21.7 cm high inside, which is tight for a tub, the flap
  and, from V2, a rack.
- **Dough tub:** straight-sided, with film or a damp cloth laid on the dough so it does not dry
  out. The flap rests on that, so the tub's own lid stays off.
- **Kitchen thermometer:** the reference for the Shimmers, and enough to run V1 without them.
- **Shimmers:** they only watch. In no version do they switch the heat, so a flat battery or a
  lost radio link costs you the graph and not the dough.

| Shimmer | Where | Measures |
| --- | --- | --- |
| 1 | Taped to the outside of the tub, at dough height, with a scrap of foam over it | Tub-wall temperature. Closer to the dough than the air is, but not a core reading |
| 2 | On a light hinged flap resting on the covered dough | Rise, from the flap's tilt |
| 3 | In the dock, at the Mac | Nothing; it receives |

With only two units, put one on the flap and one in the dock. The temperature reading is then
nearer to the air's than the dough's.

**Rise from tilt:** rise = flap length × change in sin(tilt) ÷ starting dough height. Check it
once against a ruler or a marked jar.

**Keep them dry.** Shimmers are [not waterproof](https://www.shimmersensing.com/support/wireless-sensor-networks-faqs/),
and a proofing box is humid. Seal each one in a small zip bag with the air pressed out, and keep
it off the dough.

### Still to confirm

- [ ] **Which Shimmer model, and how many.** Firmware and radio depend on it.
- [ ] **Whether they have a usable temperature sensor.** If not, Shimmer 1 needs an external one,
      or a cabled thermometer takes its place. Either way, compare it with the kitchen
      thermometer at about 27°C and note the offset.
- [ ] **The live link.** The dashboard exists on simulated data only; nothing reads a real
      Shimmer yet.

## Where the numbers come from

A small heat-balance model: box air, 1 kg of dough starting at 27°C, and the water or the mat.

- **Heat loss.** The [design spec](../../docs/superpowers/specs/2026-09-13-fermentation-chamber-design.md)
  uses 0.63 W per °C for a 35 L cooler. The 50 L flamingokasse, with walls of about 3 cm, comes
  out nearer 1.1. Results are given as a range across the two.
- **At 27°C** that is a loss of about 4–7 W in a 21°C kitchen, and 6–10 W in an 18°C one.
- **Assumed:** heat transfer of 0.55 W per °C for a 1 L bottle and 0.6 for the tub. These are
  textbook-style guesses, and they set how fast the water gives up its heat.
- **Left out:** lid openings, the dough's own heat, and any heat stored in the mat and rack.

**Replace the model with a measurement.** Run V1 once with a tub of water in place of the dough,
and write down air and water temperature every half hour.

# Motor-Actuation

A bench rig for testing the two scissor-lift actuators before they're connected to the webcam detector in `../Human-Detector`.

**Hardware:** Raspberry Pi 4 → 2× BigTreeTech TMC2209 (STEP/DIR standalone mode) → 2× NEMA 17 → lead screw → scissor lift

| File | Purpose |
|---|---|
| `config.py` | GPIO pins, microstepping, lead screw lead, speeds, scissor geometry (**edit this**) |
| `docs/` | Mechanism diagram and the script that draws it from `config.py` |
| `stepper.py` | STEP/DIR driver: trapezoidal acceleration, synchronized two-motor moves, soft limits, homing |
| `scissor_kinematics.py` | Lead-screw steps ↔ horizontal extension math, lookup table, compare-to-measured |
| `console.py` | The bench-test commands (shared by the Pi and UNO Q versions) |
| `motor_test.py` | Interactive bench-test CLI (Raspberry Pi) |
| `unoq/` | **Arduino UNO Q version**: sketch steps the motors, web page for control. See `unoq/README.md` |
| `test_actuation.py` | Tests that don't need hardware |

## Wiring (per driver)

| TMC2209 pin | Connect to |
|---|---|
| VM / GND (power side) | 12–24 V motor supply. Put a ≥100 µF electrolytic capacitor across VM–GND close to the driver |
| VDD (VIO) | Pi 3.3 V (physical pin 1 or 17) |
| GND (logic side) | Pi GND. **The motor supply ground and the Pi ground must be connected** |
| A1 / A2 | One motor coil. Find the pairs with a multimeter: about 1–3 Ω across a coil, open circuit between coils |
| B1 / B2 | The other motor coil |
| MS1, MS2 | GND → 1/8 microstepping (matches `MICROSTEPS = 8`) |
| PDN_UART | Leave unconnected. UART isn't used here |
| STEP, DIR, EN | Pi GPIO, see below |

| Signal | Motor A | Motor B |
|---|---|---|
| STEP | GPIO17 (pin 11) | GPIO23 (pin 16) |
| DIR | GPIO27 (pin 13) | GPIO24 (pin 18) |
| EN (active low) | GPIO22 (pin 15) | GPIO25 (pin 22) |
| Limit switch (optional) | GPIO5 (pin 29) | GPIO6 (pin 31) |

Limit switches are normally-open microswitches wired between the GPIO and GND at the **collapsed** end of travel. The internal pull-up is used. To enable them, set `limit_pin` in `config.py`.

**Safety**
- Never plug or unplug a motor while VM is powered. Doing so can destroy the driver.
- Set the motor current with the Vref potentiometer before connecting the motor. Measure Vref between the pot and GND. On BTT TMC2209 v1.2/v1.3 modules, I_rms ≈ 0.71 × Vref; check your module's manual. Start at about 60–70 % of the motor's rated current.
- Fit the heatsink to the driver.
- Test the mechanism without the TV first, and keep a hand near the power switch.

## Setup

On the Pi (Raspberry Pi OS Bookworm):
```bash
sudo apt install python3-lgpio
cd Motor-Actuation
python3 motor_test.py
```
On a Mac or any machine without GPIO:
```bash
python3 motor_test.py --mock
python3 scissor_kinematics.py
python3 test_actuation.py
```
No pip packages are needed.

## First power-up

1. Run `python3 motor_test.py` and type `enable`. The motors should now hold position.
2. Run `move a 800` (1 mm of nut travel). Check that motor A moves the nut toward **extend**. If it moves the wrong way, set `invert_dir=True` for that motor in `config.py`.
3. Jog the mechanism to fully collapsed. Use `limits off`, then `mm a -1`, etc. When collapsed, run `zero both` and then `limits on`. If you have limit switches, use `home both` instead.
4. Increase `speed` gradually. If the CLI warns that steps are running late, or the motor stutters or skips, you've hit the limit for software step timing or motor torque.

`status` shows each motor's position in steps, nut travel in mm, and the modelled extension.

## Steps ↔ extension

![Scissor layout](docs/scissor_layout.png)

The mechanism, drawn above (redraw it with `python3 docs/draw_scissor.py`):
- **Lead screw:** uxcell T8, 200 mm long, 2 mm lead. That gives 200 × 8 / 2 = **800 microsteps per mm** of nut travel.
- **Base pivots:** the fixed pivot is at the motor end of the screw. The driven pivot rides on the nut and moves toward the fixed pivot to extend the lift.
- **Long bars:** 215 mm pin-to-pin, crossed at their midpoints, forming the bottom X.
- **Short bars:** 110 mm pin-to-pin. They run from the top ends of the long bars and pin together at the output.

With base pivot gap *g*:

```
gap        g = HOME_GAP − steps / 800
extension  E = OFFSET + √(215² − g²) + √(110² − (g/2)²)
inverse    solved numerically (E falls steadily as g grows), see gap_from_extension()
```

The relationship is **nonlinear**. Near collapsed, a small amount of screw travel produces a lot of extension, but the screw has to push much harder. Near full extension the opposite is true. Run `python3 scissor_kinematics.py` and look at the `gain` column: it shows mm of extension per mm of screw travel, which is also roughly the ratio of screw force to the force resisting extension. The gap can't exceed 215 mm, where the long bars lie flat, and starting close to that needs very high force.

The gap range is still TBD. `HOME_GAP_MM` (200) and `MIN_GAP_MM` (60) in `config.py` are placeholders. The travel between them must fit on the 200 mm rod once you subtract the nut length and the end bearing blocks.

The 2 mm lead is self-locking, so the TV's weight won't back-drive the screw when the drivers are disabled. The cost is speed: 5 mm/s of nut travel is already 4,000 steps/s, close to the limit of software step timing. 1/8 microstepping is already the coarsest setting the TMC2209 offers in standalone mode, so going faster will need hardware-timed step pulses (see the integration notes below).

**Calibrating once the mechanism exists:**
1. Measure the collapsed gap, the minimum safe gap, and any bracket offset. Enter them in `config.py`.
2. At several positions, measure the real extension and run `record a <mm>`. This appends to `calibration/a.csv`.
3. Run `python3 scissor_kinematics.py --compare calibration/a.csv` to see the model error. Adjust `HOME_GAP_MM` and `EXTENSION_OFFSET_MM` until the errors are small. Any error left over (link slop, an offset drive point) can be corrected later with a lookup table built from the recorded points.

## Notes for the integration step

- `ScissorLift.steps_from_extension(mm)` together with `stepper.move_to({motor: steps, ...})` is the API the detector loop will call.
- `move_to` blocks until the move finishes, so the detector will need to run it in a thread, or send small incremental moves.
- Software step timing is good up to a few kHz. If you need faster or smoother motion later, consider hardware-timed pulses (pigpio waves, or a small microcontroller) or the TMC2209 UART `VACTUAL` mode.

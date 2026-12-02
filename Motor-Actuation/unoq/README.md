# Arduino UNO Q version

This does the same bench test as the Raspberry Pi version, but the UNO Q's STM32 microcontroller generates the step pulses. It does this in real time, so Linux scheduling hiccups can't make the motors stutter, and the Pi version's ~4,000 steps/s Python limit no longer applies. You control it from a web page.

```
browser (port 7000) ──web_ui──► Linux side: python/main.py ──Bridge──► STM32: sketch/sketch.ino ──STEP/DIR/EN──► TMC2209 ×2
                                console.py commands                    step thread: acceleration + synchronized stepping
                                scissor_kinematics.py
```

| File | Purpose |
|---|---|
| `scissor_motors/` | The App Lab app: `app.yaml`, `sketch/`, `python/`, `assets/` (web page) |
| `scissor_motors/sketch/sketch.ino` | Stepping (pins are set at the top of the file) |
| `scissor_motors/python/main.py` | Web page backend that runs the shared command console |
| `scissor_motors/python/unoq_stepper.py` | Drop-in replacement for `stepper.py` that talks to the sketch through Bridge |
| `install_app.sh` | Builds the runnable app in `~/ArduinoApps/ArduinoApps/scissor_motors`, adding the shared modules |
| `sketch_sim/run.sh` | Compiles the sketch on your computer and simulates moves, including with a real step thread |

## Wiring (one TMC2209 per motor)

Wire the drivers the same way as for the Pi (see `../README.md`). Only the controller pins change. The UNO Q header uses **3.3 V logic**, which matches the TMC2209's logic input.

| TMC2209 pin | Motor A | Motor B |
|---|---|---|
| STEP | D2 | D5 |
| DIR | D3 | D6 |
| EN | D4 | D7 |
| VDD (VIO) | 3.3V | 3.3V |
| GND (logic side) | GND | GND |
| MS1, MS2 | GND | GND |
| Limit switch (optional, NO switch to GND) | D8 | D9 |

- **Free pins:** leave D0 and D1 unconnected. They're the serial port.
- **Limit switches:** set `limitPin` in the `motors[]` table at the top of `sketch.ino`.
- **Shared ground:** the 12 V supply's ground must connect to the UNO Q's GND, through the driver's GND pins.
- **Board power:** power the UNO Q from its USB-C port, not the 12 V supply.

## Run it

```bash
Motor-Actuation/unoq/install_app.sh                  # builds ~/ArduinoApps/ArduinoApps/scissor_motors
cd ~/ArduinoApps/ArduinoApps
python3 tools/deploy.py scissor_motors --board MotorMount
```

`deploy.py` stops any running app, uploads this one, starts it, shows its first log lines, and prints the address of the web page. You can also open the app in App Lab and click **Run**.

**On the page:**
- **Enable drivers** energizes both motors.
- **Jog buttons** move the lead-screw nut ±1 or ±10 mm. "+" extends.
- **Go to extension** moves a motor to a target extension using the kinematic model.
- **STOP** decelerates any move in progress.
- **The command box** takes every `motor_test.py` command (`help`, `move a 800`, `ext both 250`, `limits off`, `zero a`, `record a 251.5`, …). Up and down arrows recall earlier commands.

**Setting home:** run `limits off`, jog to fully collapsed, then `zero both`, then `limits on`.

**Positions:** starting the app reflashes the sketch, which resets its counters. The app reloads the last saved positions from `scissor_motors/data/motor_state.json` on the board. Calibration points go to `data/calibration/`. To copy them back to the Mac, run `python3 tools/deploy.py --pull scissor_motors/data`.

**Editing:** make changes in `TV-Motor-Mount/Motor-Actuation/unoq/scissor_motors/`, or in the shared `../config.py` etc. Then rerun `install_app.sh`. The copy in ArduinoApps is overwritten each time.

## Design notes

These come from reading the installed Arduino_RouterBridge 0.4.3 library source.

- **Why stepping has its own thread:** the library sleeps 1 ms every time `loop()` returns (`__loopHook` → `update_safe()` → `k_msleep(1)`), so stepping from `loop()` would top out near 1,000 steps/s. Instead, a thread at priority `UPDATE_THREAD_PRIORITY + 1`, just below Bridge's own thread, busy-waits between steps. Bridge can still interrupt it to answer `status` and `stop` during a move.
- **Locking:** commands use `Bridge.provide()`, which runs in Bridge's thread. They share state with the step thread through a `k_mutex`.

## Testing without the board

```bash
python3 ../test_actuation.py        # includes the UNO Q backend, using a fake sketch
./sketch_sim/run.sh                 # compiles sketch.ino with stubs; simulated clock, then a real thread
python3 ~/ArduinoApps/ArduinoApps/scissor_motors/python/main.py --fake   # keyboard console, fake sketch
```

## Not yet verified on hardware

- **The real Arduino build** hasn't been tried. The sketch is checked only in the PC simulator. The most likely compile risks are the Zephyr calls the step thread uses: `k_thread_create`, `k_thread_stack_alloc` and `K_FP_REGS`. Bridge uses the same calls itself, so they should be available.
- **Bridge-call response time during moves** hasn't been measured. At high step rates the step thread uses most of the CPU, so status updates on the page may lag. Stepping itself isn't affected.
- **Top step rate** hasn't been measured. 5 mm/s (4,000 steps/s) should be comfortable. `max_late_us` in the sketch's `status` reply shows timing margin.

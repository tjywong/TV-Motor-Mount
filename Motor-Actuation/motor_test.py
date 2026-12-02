"""Interactive bench test for the two scissor-lift stepper motors (Raspberry Pi version).

    python3 motor_test.py          # on the Raspberry Pi
    python3 motor_test.py --mock   # anywhere, no hardware

Type `help` at the prompt for commands. Positions are saved to .motor_state.json on
exit so a restart remembers where the nuts are (wrong if you turn the screws by hand;
re-`zero` or `home` then). For the Arduino UNO Q version see unoq/README.md.
"""
from __future__ import annotations

import argparse
import os

import config
from console import Console
from scissor_kinematics import from_config
from stepper import Stepper, home, move_to, open_backend

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    parser = argparse.ArgumentParser(description="Scissor-lift stepper bench test")
    parser.add_argument("--mock", action="store_true", help="run without GPIO hardware")
    args = parser.parse_args()

    lift = from_config()
    gpio = open_backend(args.mock)
    motors = {name: Stepper(gpio, cfg, lift.max_steps) for name, cfg in config.MOTORS.items()}
    console = Console(motors, move_to, home, lift,
                      state_file=os.path.join(HERE, ".motor_state.json"),
                      calibration_dir=os.path.join(HERE, "calibration"))
    console.load_state()
    console.banner()
    try:
        while True:
            try:
                line = input("> ")
            except EOFError:
                break
            try:
                if not console.execute(line):
                    break
            except KeyboardInterrupt:
                print("\n[STOP] Move interrupted; positions kept up to the last step sent.")
                console.save_state()
    finally:
        console.shutdown()
        gpio.close()
        print("Drivers disabled.")


if __name__ == "__main__":
    main()

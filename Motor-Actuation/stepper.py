"""STEP/DIR control of TMC2209 drivers from a Raspberry Pi 4.

- Uses lgpio (preinstalled on Raspberry Pi OS Bookworm: `sudo apt install python3-lgpio`).
- MockBackend lets everything run on a Mac without hardware (`--mock`).
- Steps are timed in software with a trapezoidal speed profile. Several motors can
  move at once and finish together. Python timing has some jitter; fine for testing,
  but watch the reported "late" figure as you raise the speed.
"""
from __future__ import annotations

import heapq
import math
import time

from config import MotorConfig


# --- GPIO backends ----------------------------------------------------------
class LgpioBackend:
    def __init__(self, chip: int = 0):
        import lgpio
        self.lg = lgpio
        self.handle = lgpio.gpiochip_open(chip)

    def output(self, pin, level=0):
        self.lg.gpio_claim_output(self.handle, pin, level)

    def input(self, pin, pull_up=True):
        self.lg.gpio_claim_input(self.handle, pin, self.lg.SET_PULL_UP if pull_up else self.lg.SET_PULL_NONE)

    def write(self, pin, level):
        self.lg.gpio_write(self.handle, pin, level)

    def read(self, pin):
        return self.lg.gpio_read(self.handle, pin)

    def close(self):
        self.lg.gpiochip_close(self.handle)


class MockBackend:
    """Pretends to be GPIO. Inputs read high (limit switches never pressed)."""

    def __init__(self):
        self.levels = {}

    def output(self, pin, level=0):
        self.levels[pin] = level

    def input(self, pin, pull_up=True):
        self.levels[pin] = 1 if pull_up else 0

    def write(self, pin, level):
        self.levels[pin] = level

    def read(self, pin):
        return self.levels.get(pin, 1)

    def close(self):
        pass


def open_backend(mock: bool = False):
    if mock:
        return MockBackend()
    try:
        return LgpioBackend()
    except ImportError:
        raise SystemExit("lgpio not found. On the Pi: sudo apt install python3-lgpio. "
                         "To test without hardware, run with --mock.")


# --- Motor ------------------------------------------------------------------
class Stepper:
    def __init__(self, gpio, cfg: MotorConfig, max_steps: int):
        self.gpio = gpio
        self.cfg = cfg
        self.name = cfg.name
        self.position = 0            # microsteps from home (0 = collapsed)
        self.min_steps = 0
        self.max_steps = max_steps
        self.limits_enabled = True   # soft limits; turn off only to find home by hand
        self.inverted = cfg.invert_dir   # the console's "reverse" command flips this
        self.enabled = False
        gpio.output(cfg.step_pin, 0)
        gpio.output(cfg.dir_pin, 0)
        if cfg.enable_pin is not None:
            gpio.output(cfg.enable_pin, 1)   # start disabled
        if cfg.limit_pin is not None:
            gpio.input(cfg.limit_pin, pull_up=cfg.limit_active_low)

    def enable(self):
        if self.cfg.enable_pin is not None:
            self.gpio.write(self.cfg.enable_pin, 0)
        self.enabled = True

    def disable(self):
        if self.cfg.enable_pin is not None:
            self.gpio.write(self.cfg.enable_pin, 1)
        self.enabled = False

    def at_limit(self) -> bool:
        if self.cfg.limit_pin is None:
            return False
        return self.gpio.read(self.cfg.limit_pin) == (0 if self.cfg.limit_active_low else 1)

    def check_target(self, target: int):
        if self.limits_enabled and not self.min_steps <= target <= self.max_steps:
            raise ValueError(f"motor {self.name}: target {target} outside soft limits "
                             f"{self.min_steps}..{self.max_steps}")

    def _set_direction(self, forward: bool):
        self.gpio.write(self.cfg.dir_pin, int(forward != self.inverted))

    def _pulse(self):
        # TMC2209 needs ~100 ns high time; two Python GPIO calls take far longer than that.
        self.gpio.write(self.cfg.step_pin, 1)
        self.gpio.write(self.cfg.step_pin, 0)


# --- Motion -----------------------------------------------------------------
def step_times(n: int, max_speed: float, accel: float) -> list[float]:
    """Times (s from move start) of each of n steps under a trapezoidal profile.

    max_speed in steps/s, accel in steps/s^2.
    """
    times, t = [], 0.0
    for i in range(n):
        v = min(max_speed, math.sqrt(2 * accel * (i + 0.5)), math.sqrt(2 * accel * (n - i - 0.5)))
        t += 1.0 / v
        times.append(t)
    return times


def _wait_until(deadline: float):
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return
        if remaining > 0.005:
            time.sleep(remaining - 0.003)   # sleep most of it, busy-wait the last few ms


def move_to(targets: dict[Stepper, int], max_speed: float, accel: float,
            sync: bool = True, stop_on_limit: bool = True) -> dict:
    """Move motors to absolute step targets at the same time.

    sync=True stretches shorter moves so every motor finishes together.
    A motor moving toward home stops early if its limit switch is pressed.
    Returns {"stopped": [motors halted by a limit switch], "max_late_ms": worst timing error}.
    """
    plans = []
    for motor, target in targets.items():
        motor.check_target(target)
        delta = target - motor.position
        if delta == 0:
            continue
        if not motor.enabled:
            raise RuntimeError(f"motor {motor.name} is disabled; enable it first")
        plans.append([motor, 1 if delta > 0 else -1, step_times(abs(delta), max_speed, accel)])
    if not plans:
        return {"stopped": [], "max_late_ms": 0.0}

    if sync:
        duration = max(p[2][-1] for p in plans)
        for p in plans:
            scale = duration / p[2][-1]
            p[2] = [t * scale for t in p[2]]

    for motor, direction, _ in plans:
        motor._set_direction(direction > 0)
    time.sleep(0.0001)   # DIR setup time before the first STEP edge

    events = heapq.merge(*[[(t, i) for t in p[2]] for i, p in enumerate(plans)])
    stopped, max_late = set(), 0.0
    start = time.perf_counter()
    for t, i in events:
        if i in stopped:
            continue
        motor, direction, _ = plans[i]
        _wait_until(start + t)
        late = time.perf_counter() - start - t
        max_late = max(max_late, late)
        if late > 0.0005:
            # Fell behind (OS hiccup): slip the whole schedule instead of bursting
            # catch-up steps, which could stall the motor. Shared start keeps motors in sync.
            start += late
        if stop_on_limit and direction < 0 and motor.at_limit():
            stopped.add(i)
            continue
        motor._pulse()
        motor.position += direction
    return {"stopped": [plans[i][0] for i in stopped], "max_late_ms": max_late * 1000}


def home(motors: list[Stepper], speed: float, backoff_steps: int) -> None:
    """Drive motors toward their limit switches, set zero there, then back off."""
    for m in motors:
        if m.cfg.limit_pin is None:
            raise RuntimeError(f"motor {m.name} has no limit_pin configured; use 'zero' instead")
    saved = {m: m.limits_enabled for m in motors}
    try:
        for m in motors:
            m.limits_enabled = False
            m.position = 0
        search = -int(max(m.max_steps for m in motors) * 1.1) - backoff_steps
        result = move_to({m: search for m in motors}, speed, speed * 10, sync=False)
        missed = [m.name for m in motors if m not in result["stopped"]]
        if missed:
            raise RuntimeError(f"limit switch never triggered on motor(s) {', '.join(missed)}")
        for m in motors:
            m.position = 0
        move_to({m: backoff_steps for m in motors}, speed, speed * 10, sync=False, stop_on_limit=False)
    finally:
        for m, was in saved.items():
            m.limits_enabled = was

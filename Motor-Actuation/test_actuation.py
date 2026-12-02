"""Hardware-free checks. Run with `python3 -m pytest` or `python3 test_actuation.py`."""
import math

from scissor_kinematics import ScissorLift
from stepper import MockBackend, Stepper, move_to, step_times
from config import MotorConfig

import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "unoq", "scissor_motors", "python"))
import unoq_stepper  # noqa: E402


def make_lift():
    # 3-4-5 triangles: long 215 over gap 129 -> 172 high; short 107.5 over half-gap 64.5 -> 86 high
    return ScissorLift(long_bar=215, short_bar=107.5, home_gap=200, min_gap=60, steps_per_mm=800)


def test_known_geometry():
    lift = make_lift()
    assert math.isclose(lift.extension_from_gap(129), 172 + 86)
    assert math.isclose(lift.gap_from_extension(258), 129, abs_tol=1e-9)
    assert lift.steps_from_gap(129) == 71 * 800


def test_gain_matches_numeric_derivative():
    lift = make_lift()
    for steps in (100, 20000, 100000):
        d = 0.001
        numeric = (lift.extension_from_steps(steps + d * 800) - lift.extension_from_steps(steps)) / d
        assert math.isclose(lift.gain(steps), numeric, rel_tol=1e-3)


def test_round_trip_steps_extension():
    lift = make_lift()
    for steps in range(0, lift.max_steps + 1, 3989):
        ext = lift.extension_from_steps(steps)
        assert abs(lift.steps_from_extension(ext) - steps) <= 1


def test_extension_increases_with_steps():
    lift = make_lift()
    exts = [lift.extension_from_steps(s) for s in range(0, lift.max_steps, 2000)]
    assert exts == sorted(exts)


def test_out_of_range_extension_rejected():
    lift = make_lift()
    for bad in (lift.min_extension - 1, lift.max_extension + 1):
        try:
            lift.steps_from_extension(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad} should be rejected")


def test_step_profile_symmetric_and_capped():
    times = step_times(1000, max_speed=2000, accel=8000)
    gaps = [b - a for a, b in zip([0.0] + times, times)]
    assert all(g > 0 for g in gaps)
    assert min(gaps) >= 1 / 2000 - 1e-12
    assert math.isclose(gaps[1], gaps[-2], rel_tol=1e-9)


def test_synced_move_with_mock():
    gpio = MockBackend()
    a = Stepper(gpio, MotorConfig("a", 1, 2, 3), max_steps=1000)
    b = Stepper(gpio, MotorConfig("b", 4, 5, 6), max_steps=1000)
    a.enable(); b.enable()
    move_to({a: 200, b: 50}, max_speed=20000, accel=200000)
    assert (a.position, b.position) == (200, 50)
    move_to({a: 0}, max_speed=20000, accel=200000)
    assert a.position == 0
    try:
        move_to({a: 2000}, max_speed=20000, accel=200000)
    except ValueError:
        pass
    else:
        raise AssertionError("soft limit not enforced")


def test_unoq_backend_with_fake_sketch():
    mcu, motors = unoq_stepper.connect(max_steps=1000, call=unoq_stepper.FakeSketch())
    a, b = motors["a"], motors["b"]
    try:
        unoq_stepper.move_to({a: 10}, 1000, 4000)
    except RuntimeError:
        pass
    else:
        raise AssertionError("disabled motor should be rejected by the sketch")
    a.enable(); b.enable()
    unoq_stepper.move_to({a: 300, b: 40}, 1000, 4000)
    assert (a.position, b.position) == (300, 40)
    unoq_stepper.move_to({b: 0}, 1000, 4000)
    assert (a.position, b.position) == (300, 0)
    try:
        unoq_stepper.move_to({a: 5000}, 1000, 4000)
    except ValueError:
        pass
    else:
        raise AssertionError("soft limit not enforced")
    a.position = 0
    assert mcu.status()["pos"][0] == 0


def test_unoq_homing():
    # switch closes 50 steps below where the motor believes it is
    mcu, motors = unoq_stepper.connect(max_steps=1000, call=unoq_stepper.FakeSketch(switch_at={0: -50}))
    a = motors["a"]
    a.enable()
    unoq_stepper.home([a], speed=500, backoff_steps=20)
    assert a.position == 20 and a.limits_enabled
    try:
        unoq_stepper.home([motors["b"]], 500, 20)
    except RuntimeError:
        pass
    else:
        raise AssertionError("homing without a switch should fail")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok  {name}")

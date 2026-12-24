from datetime import timedelta

import pytest

from brain.engine import SIGNAL_CHECKPOINTS, DecisionEngine
from schema import ControlState, SignalPhase

STATIC = {"historical_model_enabled": False, "spatial_temporal_model_enabled": False}


def run_mission(controls_at, step_s=1.0):
    """Return per-signal phase timelines and the time each signal was passed."""
    engine = DecisionEngine()
    phases = {signal_id: [] for signal_id, _ in SIGNAL_CHECKPOINTS}
    passed = {}
    now = 0.0
    while now < 1200:
        output = engine.tick(now, controls_at(now))
        for signal in output.signals:
            phases[signal.intersection_id].append((now, signal.phase))
        for signal_id in engine._passed_signals:
            passed.setdefault(signal_id, now)
        if output.routing_decision.status == "arrived":
            return phases, passed, now
        now += step_s
    raise AssertionError("mission did not finish")


@pytest.mark.parametrize(
    ("controls_at", "step_s"),
    [
        (lambda now: ControlState(**STATIC), 0.5),
        (lambda now: ControlState(), 1.0),
        (lambda now: ControlState(congestion_scenario=True), 2.0),
        (lambda now: ControlState(**STATIC, accident=now >= 20), 1.0),
    ],
    ids=["static", "forecast", "congestion", "closure-mid-trip"],
)
def test_every_signal_is_green_before_the_ambulance_passes(controls_at, step_s):
    phases, passed, arrived_at = run_mission(controls_at, step_s)
    assert list(passed) == [signal_id for signal_id, _ in SIGNAL_CHECKPOINTS]
    for signal_id, passed_at in passed.items():
        assert passed_at < arrived_at
        before = [phase for at, phase in phases[signal_id] if at < passed_at]
        assert before[-1] == SignalPhase.EV_SERVICE
        green_at = next(at for at, phase in phases[signal_id] if phase == SignalPhase.EV_SERVICE)
        assert 0 < passed_at - green_at < 45
        late = [
            at
            for at, phase in phases[signal_id]
            if at > passed_at and phase == SignalPhase.EV_SERVICE
        ]
        assert not late


def test_signal_requests_expire_on_mission_time():
    engine = DecisionEngine()
    controls = ControlState(**STATIC)
    now = 0.0
    controller = engine._controllers["TL-F1"]
    while controller._request is None:
        engine.tick(now, controls)
        now += 1
        assert now < 200
    issued_at = now - 1
    assert controller._request.eta_s <= 45
    assert controller._request.expires_at == engine._mission_time(issued_at) + timedelta(seconds=90)

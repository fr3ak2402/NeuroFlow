"""Maximum event rate of the cameras in the live view (rate limiter / Event Rate Controller of the
sensor): settings, camera configurations and changes while the view runs."""

import opennve
import pytest

from neuroflow import live


def test_rate_limiter():
    assert live.rate_limiter(None) is None
    assert live.rate_limiter(5) == {"reference_period_us": 200, "maximum_events_per_period": 1000}
    assert live.rate_limiter(0.001)["maximum_events_per_period"] == 1
    assert live.check_max_rate(None) is None and live.check_max_rate("") is None and live.check_max_rate(2) == 2.0
    for wrong in (0, -1, 5000, True, "fast"):
        with pytest.raises(ValueError, match="max_rate"):
            live.check_max_rate(wrong)
    with pytest.raises(ValueError, match="max_rate"):
        live.LiveSettings.from_dict({"source": {"camera": "left"}, "max_rate": -2})


def test_with_max_rate():
    evk4 = opennve.CameraConfig(model="EVK4", name="left", settings={
        "rate_limiter": {"reference_period_us": 100, "maximum_events_per_period": 50}})
    limited = live.with_max_rate(evk4, 4)
    assert limited.settings.rate_limiter.maximum_events_per_period == 800
    assert limited.settings.rate_limiter.reference_period_us == 200
    assert evk4.settings.rate_limiter.maximum_events_per_period == 50  # a copy
    assert live.with_max_rate(evk4, None) is evk4
    assert live._limit(evk4) == {"reference_period_us": 100, "maximum_events_per_period": 50}
    davis = opennve.CameraConfig(model="DAVIS346", name="old")
    assert not live.has_rate_limiter(davis) and live.with_max_rate(davis, 4) is davis


class FakeDevice:
    def __init__(self, config):
        self.config = config
        self.updates = []

    def update_configuration(self, changes):
        self.updates.append(changes)


def test_set_max_rate_while_running():
    session = live.LiveSession.__new__(live.LiveSession)
    session.settings = live.LiveSettings.from_dict({"source": {"cameras": ["left", "right"]}})
    left = FakeDevice(opennve.CameraConfig(model="EVK4", name="left", settings={
        "rate_limiter": {"reference_period_us": 200, "maximum_events_per_period": 4000}}))
    old = FakeDevice(opennve.CameraConfig(model="DAVIS346", name="right"))
    session.devices = {"left": left, "right": old}
    session.original_limits = {"left": live._limit(left.config), "right": None}
    assert session.set_max_rate(2.5) == ["right"]
    assert left.updates[-1] == {"rate_limiter": {"reference_period_us": 200, "maximum_events_per_period": 500}}
    assert session.settings.max_rate == 2.5 and not old.updates
    session.set_max_rate(None)  # back to cameras.json
    assert left.updates[-1] == {"rate_limiter": {"reference_period_us": 200, "maximum_events_per_period": 4000}}

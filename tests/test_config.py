"""The settings a headless run is played under."""

from phantom.config import SimConfig


def test_configs_do_not_share_mutable_defaults():
    a, b = SimConfig(), SimConfig()
    a.owned_abilities["dash"] = True
    assert b.owned_abilities == {}

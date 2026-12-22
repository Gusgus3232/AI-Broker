from pathlib import Path

import yaml


def test_live_trading_is_disabled():
    settings = yaml.safe_load(Path("config/settings.yaml").read_text(encoding="utf-8"))
    assert settings["execution"]["mode"] == "paper"
    assert settings["execution"]["live_trading_enabled"] is False

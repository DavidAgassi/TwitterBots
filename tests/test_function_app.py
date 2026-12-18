import inspect
import json
from pathlib import Path

import function_app

ROOT = Path(__file__).resolve().parents[1]


def test_function_app_imports_and_registers_only_bluesky_timers():
    functions = {item.get_function_name(): item for item in function_app.app.get_functions()}
    assert set(functions) == {"tehilim_bsky_timer", "gilgamesh_bsky_timer"}
    assert functions["tehilim_bsky_timer"].get_trigger().schedule == "0 0 */6 * * *"
    assert functions["gilgamesh_bsky_timer"].get_trigger().schedule == "0 0 3-23/6 * * *"
    assert functions["tehilim_bsky_timer"].get_trigger().run_on_startup is False
    assert functions["gilgamesh_bsky_timer"].get_trigger().run_on_startup is False

    assert inspect.isfunction(function_app.tehilim_timer)
    assert inspect.isfunction(function_app.gilgamesh_timer)
    assert inspect.isfunction(function_app.bibi_quit_timer)
    assert inspect.isfunction(function_app.bibi_quit_api)


def test_disabled_twitter_handlers_keep_their_state_blobs_and_wording():
    tehilim = inspect.getsource(function_app.tehilim_timer)
    gilgamesh = inspect.getsource(function_app.gilgamesh_timer)
    assert "tehilim_state.json" in tehilim
    assert "tehilim_bsky_state.json" not in tehilim
    assert "מצייץ" in tehilim
    assert "gilgamesh_state.json" in gilgamesh
    assert "gilgamesh_bsky_state.json" not in gilgamesh
    assert "מצייץ" in gilgamesh
    assert "bibi_quit" in inspect.getsource(function_app._get_bibi_quit_config)


def test_bluesky_timers_use_dedicated_state_and_credit_env(monkeypatch):
    monkeypatch.setenv("BLOB_CONNECTION_STRING", "UseDevelopmentStorage=true")
    monkeypatch.setenv("TEHILIM_CREDIT_CREATOR", "david")
    monkeypatch.setenv("TEHILIM_BSKY_HANDLE", "tehilim.bsky.social")
    monkeypatch.setenv("TEHILIM_BSKY_APP_PASSWORD", "abcd-efgh-ijkl-mnop")
    monkeypatch.setenv("GILGAMESH_CREDIT_CREATOR", "maker")
    monkeypatch.setenv("GILGAMESH_CREDIT_INSPIRED", "insp")
    monkeypatch.setenv("GILGAMESH_BSKY_HANDLE", "gilgamesh.bsky.social")
    monkeypatch.setenv("GILGAMESH_BSKY_APP_PASSWORD", "wxyz-wxyz-wxyz-wxyz")

    captured = {}

    class FakeBot:
        def __init__(self, config):
            captured["config"] = config

        def run(self):
            captured["ran"] = True
            return True

    monkeypatch.setattr(function_app, "BlueskySequentialBot", FakeBot)

    function_app.tehilim_bsky_timer(None)
    tehilim = captured["config"]
    assert tehilim["state_blob_name"] == "tehilim_bsky_state.json"
    assert tehilim["handle"] == "tehilim.bsky.social"
    assert tehilim["app_password"] == "abcd-efgh-ijkl-mnop"
    assert tehilim["description_template"].format("א") == (
        "מפרסם תהילים להצלת עם ישראל. עכשיו במזמור א'. בוט מאת @david"
    )
    assert "מצייץ" not in tehilim["description_template"]
    assert captured["ran"] is True

    function_app.gilgamesh_bsky_timer(None)
    gilgamesh = captured["config"]
    assert gilgamesh["state_blob_name"] == "gilgamesh_bsky_state.json"
    assert gilgamesh["handle"] == "gilgamesh.bsky.social"
    assert gilgamesh["custom_numbers_path"].endswith("heb_numbers.json")
    assert gilgamesh["description_template"].format("רִאשׁוֹן") == (
        "מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָרִאשׁוֹן. בוט בהשראת @insp מאת @maker"
    )
    assert "מצייץ" not in gilgamesh["description_template"]


def test_settings_template_and_requirements():
    settings = json.loads((ROOT / "SetupUtils" / "local.settings.template.json").read_text(encoding="utf-8"))
    values = settings["Values"]
    assert values["TEHILIM_BSKY_HANDLE"] == "<your-tehilim-handle>.bsky.social"
    assert values["TEHILIM_BSKY_APP_PASSWORD"] == "<your-tehilim-app-password>"
    assert values["GILGAMESH_BSKY_HANDLE"] == "<your-gilgamesh-handle>.bsky.social"
    assert values["GILGAMESH_BSKY_APP_PASSWORD"] == "<your-gilgamesh-app-password>"
    assert "TEHILIM_CREDIT_CREATOR" in values
    assert "GILGAMESH_CREDIT_CREATOR" in values
    assert "GILGAMESH_CREDIT_INSPIRED" in values

    requirements = (ROOT / "AzureFunctions" / "requirements.txt").read_text(encoding="utf-8")
    assert "atproto==0.0.75" in requirements
    assert "tweepy" in requirements

    deploy = (ROOT / "SetupUtils" / "deploy_infra.ps1").read_text(encoding="utf-8")
    assert "TEHILIM_BSKY_HANDLE=<your-tehilim-handle>.bsky.social" in deploy
    assert "GILGAMESH_BSKY_APP_PASSWORD=<your-gilgamesh-app-password>" in deploy

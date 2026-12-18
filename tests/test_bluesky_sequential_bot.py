import json
import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError, ServiceRequestError

from bot_engines.bluesky_sequential_bot import BlueskySequentialBot

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "AzureFunctions" / "Data"


def _content():
    return [
        {
            "chapter_heb_ind": "א",
            "verses": [
                {"verse_heb_ind": "א", "verse_text": "אַשְׁרֵי"},
                {"verse_heb_ind": "ב", "verse_text": "כִּי אִם"},
            ],
        },
        {
            "chapter_heb_ind": "ב",
            "verses": [
                {"verse_heb_ind": "א", "verse_text": "לָמָּה"},
            ],
        },
    ]


def _write_content(tmp_path):
    path = tmp_path / "content.json"
    path.write_text(json.dumps(_content(), ensure_ascii=False), encoding="utf-8")
    return path


def _config(content_path, **overrides):
    config = {
        "handle": "tehilim.bsky.social",
        "app_password": "abcd-efgh-ijkl-mnop",
        "handle_env": "TEHILIM_BSKY_HANDLE",
        "password_env": "TEHILIM_BSKY_APP_PASSWORD",
        "bot_label": "Tehilim",
        "blob_connection_string": "UseDevelopmentStorage=true",
        "state_blob_name": "tehilim_bsky_state.json",
        "content_file_path": str(content_path),
        "minor_list_key": "verses",
        "text_key": "verse_text",
        "major_label_key": "chapter_heb_ind",
        "minor_label_key": "verse_heb_ind",
        "template": "{}\n~ {}', {}'",
        "description_template": "מפרסם תהילים להצלת עם ישראל. עכשיו במזמור {}'. בוט מאת @david",
    }
    config.update(overrides)
    return config


def _storage(download):
    service = MagicMock()
    container = MagicMock()
    blob = MagicMock()
    service.get_container_client.return_value = container
    container.get_blob_client.return_value = blob
    if isinstance(download, Exception):
        blob.download_blob.side_effect = download
    else:
        blob.download_blob.return_value.readall.return_value = json.dumps(download).encode("utf-8")
    return service, container, blob


def _bot(tmp_path, download, **overrides):
    service, container, blob = _storage(download)
    bluesky = MagicMock()
    bot = BlueskySequentialBot(
        _config(_write_content(tmp_path), **overrides),
        blob_service_client=service,
        bluesky_client=bluesky,
    )
    return bot, bluesky, container, blob


def _saved(blob):
    assert blob.upload_blob.called
    return json.loads(blob.upload_blob.call_args.args[0])


def test_compose_tehilim_verse_and_opening_bio(tmp_path):
    bot, _, _, _ = _bot(tmp_path, {"major": 0, "minor": 0})
    text, description = bot.compose(_content(), 0, 0)
    assert text == "אַשְׁרֵי\n~ א', א'"
    assert description == "מפרסם תהילים להצלת עם ישראל. עכשיו במזמור א'. בוט מאת @david"

    text, description = bot.compose(_content(), 0, 1)
    assert text == "כִּי אִם\n~ א', ב'"
    assert description is None


def test_compose_gilgamesh_line_uses_custom_numbers(tmp_path):
    numbers = tmp_path / "numbers.json"
    numbers.write_text(json.dumps(["רִאשׁוֹנָה", "שְׁנִיָּה"], ensure_ascii=False), encoding="utf-8")
    content_path = tmp_path / "gil.json"
    content_path.write_text(
        json.dumps(
            [
                {
                    "tablet_heb_ind": "רִאשׁוֹן",
                    "lines": [{"line_text": "אֲדוֹן הָאָרֶץ"}],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    bot = BlueskySequentialBot(
        _config(
            content_path,
            state_blob_name="gilgamesh_bsky_state.json",
            minor_list_key="lines",
            text_key="line_text",
            major_label_key="tablet_heb_ind",
            minor_label_key=None,
            custom_numbers_path=str(numbers),
            template="{}\n\n~ לוּחַ {} שׁוּרָה {}.",
            description_template="מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָ{}. בוט בהשראת @insp מאת @maker",
        ),
        blob_service_client=MagicMock(),
        bluesky_client=MagicMock(),
    )
    text, description = bot.compose(bot.load_json(content_path), 0, 0)
    assert text == "אֲדוֹן הָאָרֶץ\n\n~ לוּחַ רִאשׁוֹן שׁוּרָה רִאשׁוֹנָה."
    assert description == "מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָרִאשׁוֹן. בוט בהשראת @insp מאת @maker"


def test_real_corpora_format():
    tehilim = BlueskySequentialBot(
        _config(
            DATA / "parsed_tehilim.json",
            description_template="מפרסם תהילים להצלת עם ישראל. עכשיו במזמור {}'. בוט מאת @david",
        ),
        blob_service_client=MagicMock(),
        bluesky_client=MagicMock(),
    )
    text, description = tehilim.compose(tehilim.load_json(DATA / "parsed_tehilim.json"), 0, 0)
    assert text.startswith("אַשְׁרֵי הָאִישׁ")
    assert text.endswith("~ א', א'")
    assert description.startswith("מפרסם תהילים")

    gilgamesh = BlueskySequentialBot(
        _config(
            DATA / "parsed_gilgamesh.json",
            minor_list_key="lines",
            text_key="line_text",
            major_label_key="tablet_heb_ind",
            minor_label_key=None,
            custom_numbers_path=str(DATA / "heb_numbers.json"),
            template="{}\n\n~ לוּחַ {} שׁוּרָה {}.",
            description_template="מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָ{}.",
        ),
        blob_service_client=MagicMock(),
        bluesky_client=MagicMock(),
    )
    text, description = gilgamesh.compose(gilgamesh.load_json(DATA / "parsed_gilgamesh.json"), 0, 0)
    assert "אֲדוֹן הָאָרֶץ" in text
    assert text.endswith("~ לוּחַ רִאשׁוֹן שׁוּרָה רִאשׁוֹנָה.")
    assert description == "מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָרִאשׁוֹן."


def test_missing_blob_starts_at_zero_and_advances(tmp_path):
    bot, bluesky, container, blob = _bot(tmp_path, ResourceNotFoundError("missing"))
    container.create_container.side_effect = ResourceExistsError("exists")

    assert bot.run() is True

    bluesky.update_profile_description.assert_called_once_with(
        "מפרסם תהילים להצלת עם ישראל. עכשיו במזמור א'. בוט מאת @david"
    )
    bluesky.post.assert_called_once_with("אַשְׁרֵי\n~ א', א'")
    assert _saved(blob) == {"major": 0, "minor": 1}
    blob.upload_blob.assert_called_once()
    assert blob.upload_blob.call_args.kwargs["overwrite"] is True


def test_state_progresses_across_verses_and_chapters(tmp_path):
    bot, bluesky, _, blob = _bot(tmp_path, {"major": 0, "minor": 1})
    assert bot.run() is True
    bluesky.update_profile_description.assert_not_called()
    bluesky.post.assert_called_once_with("כִּי אִם\n~ א', ב'")
    assert _saved(blob) == {"major": 1, "minor": 0}

    bot, bluesky, _, blob = _bot(tmp_path, {"major": 1, "minor": 0})
    assert bot.run() is True
    bluesky.update_profile_description.assert_called_once()
    assert "במזמור ב'" in bluesky.update_profile_description.call_args.args[0]
    bluesky.post.assert_called_once_with("לָמָּה\n~ ב', א'")
    assert _saved(blob) == {"major": 0, "minor": 0}


def test_post_failure_does_not_advance(tmp_path):
    bot, bluesky, _, blob = _bot(tmp_path, {"major": 0, "minor": 1})
    bluesky.post.side_effect = RuntimeError("network down")
    assert bot.run() is False
    blob.upload_blob.assert_not_called()


def test_bio_failure_still_posts_and_advances(tmp_path):
    bot, bluesky, _, blob = _bot(tmp_path, {"major": 0, "minor": 0})
    bluesky.update_profile_description.side_effect = RuntimeError("profile write failed")
    assert bot.run() is True
    bluesky.post.assert_called_once()
    assert _saved(blob) == {"major": 0, "minor": 1}


def test_transient_storage_error_does_not_reset_or_post(tmp_path, caplog):
    bot, bluesky, _, blob = _bot(tmp_path, ServiceRequestError("connection reset"))
    with caplog.at_level(logging.ERROR):
        assert bot.run() is False
    bluesky.post.assert_not_called()
    bluesky.update_profile_description.assert_not_called()
    blob.upload_blob.assert_not_called()
    assert "not advancing state" in caplog.text


def test_corrupt_state_does_not_reset_or_post(tmp_path):
    service, _, blob = _storage({"major": 0, "minor": 0})
    blob.download_blob.return_value.readall.return_value = b"not-json"
    bluesky = MagicMock()
    bot = BlueskySequentialBot(
        _config(_write_content(tmp_path)),
        blob_service_client=service,
        bluesky_client=bluesky,
    )
    assert bot.run() is False
    bluesky.post.assert_not_called()
    blob.upload_blob.assert_not_called()

    bot, bluesky, _, blob = _bot(tmp_path, ["nope"])
    # get_state rejects a JSON list before validate_state can rewind it
    blob.download_blob.return_value.readall.return_value = b"[]"
    assert bot.run() is False
    bluesky.post.assert_not_called()
    blob.upload_blob.assert_not_called()

    bot, bluesky, _, blob = _bot(tmp_path, {})
    assert bot.run() is False
    bluesky.post.assert_not_called()
    blob.upload_blob.assert_not_called()


def test_save_failure_is_not_swallowed(tmp_path):
    bot, bluesky, _, blob = _bot(tmp_path, {"major": 0, "minor": 1})
    blob.upload_blob.side_effect = ServiceRequestError("write failed")
    with pytest.raises(ServiceRequestError):
        bot.run()
    bluesky.post.assert_called_once()


@pytest.mark.parametrize(
    "handle,password",
    [
        (None, "abcd-efgh-ijkl-mnop"),
        ("tehilim.bsky.social", None),
        ("tehilim.bsky.social", ""),
        ("tehilim.bsky.social", "   "),
        ("<your-tehilim-handle>.bsky.social", "abcd-efgh-ijkl-mnop"),
        ("tehilim.bsky.social", "<your-tehilim-app-password>"),
        ("tehilim.bsky.social", "PLACEHOLDER"),
        ("your-gilgamesh-handle.bsky.social", "abcd-efgh-ijkl-mnop"),
    ],
)
def test_missing_or_placeholder_credentials_skip_without_advancing(tmp_path, caplog, handle, password):
    bot, bluesky, _, blob = _bot(tmp_path, {"major": 0, "minor": 1}, handle=handle, app_password=password)
    with caplog.at_level(logging.ERROR):
        assert bot.run() is False
    bluesky.post.assert_not_called()
    bluesky.update_profile_description.assert_not_called()
    blob.upload_blob.assert_not_called()
    blob.download_blob.assert_not_called()
    assert "Skipping post without advancing state" in caplog.text
    assert "placeholder" in caplog.text or "missing" in caplog.text

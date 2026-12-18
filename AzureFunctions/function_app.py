import logging
import json
import os
import datetime
import azure.functions as func
from bot_engines.sequential_content_bot import SequentialContentBot
from bot_engines.constant_phrase_bot import ConstantPhraseBot
from bot_engines.bluesky_sequential_bot import BlueskySequentialBot
from zoneinfo import ZoneInfo

# Initialize the function app.
# Twitter/X entry points are not registered. The Functions host indexes only
# triggers applied to this `app` object, so nothing is posted to Twitter/X and
# the anonymous BiBi killswitch/override route is not exposed. Tehilim and
# Gilgamesh post to Bluesky on the timers below. DidBiBiQuitToday and NoBot
# are not migrated. The undecorated Twitter handlers, their engines, data
# files, and Twitter state blob names stay as they are.
app = func.FunctionApp()

# Israel timezone for BiBi bot
ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")

# =============================================================================
# Tehilim Bot - Posts verses from Tehilim (Psalms) on even hours
# Disabled: not registered with the Functions host.
# Was: @app.timer_trigger(schedule="0 0 */2 * * *", arg_name="mytimer", run_on_startup=False)
# =============================================================================

def tehilim_timer(mytimer: func.TimerRequest) -> None:
    """Timer trigger for Tehilim bot - posts on even hours (0, 2, 4, 6, ...)"""
    utc_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logging.info('Tehilim timer trigger function ran at %s', utc_timestamp)

    config = {
        'consumer_key': os.environ['TEHILIM_CONSUMER_KEY'],
        'consumer_secret': os.environ['TEHILIM_CONSUMER_SECRET'],
        'access_token': os.environ['TEHILIM_ACCESS_TOKEN'],
        'access_token_secret': os.environ['TEHILIM_ACCESS_TOKEN_SECRET'],
        'blob_connection_string': os.environ['BLOB_CONNECTION_STRING'],
        'state_blob_name': 'tehilim_state.json',
        'content_file_path': os.path.join(os.path.dirname(__file__), 'Data', 'parsed_tehilim.json'),
        'minor_list_key': 'verses',
        'text_key': 'verse_text',
        'major_label_key': 'chapter_heb_ind',
        'minor_label_key': 'verse_heb_ind',
        'template': "{}\n~ {}', {}'",
        'description_template': "מצייץ תהילים להצלת עם ישראל. עכשיו במזמור {}'. בוט מאת @%s" % (os.environ['TEHILIM_CREDIT_CREATOR'])
    }

    bot = SequentialContentBot(config)
    bot.run()


# =============================================================================
# Gilgamesh Bot - Posts lines from Epic of Gilgamesh on odd hours
# Disabled: not registered with the Functions host.
# Was: @app.timer_trigger(schedule="0 0 1-23/2 * * *", arg_name="mytimer", run_on_startup=False)
# =============================================================================

def gilgamesh_timer(mytimer: func.TimerRequest) -> None:
    """Timer trigger for Gilgamesh bot - posts on odd hours (1, 3, 5, 7, ...)"""
    utc_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logging.info('Gilgamesh timer trigger function ran at %s', utc_timestamp)

    config = {
        'consumer_key': os.environ['GILGAMESH_CONSUMER_KEY'],
        'consumer_secret': os.environ['GILGAMESH_CONSUMER_SECRET'],
        'access_token': os.environ['GILGAMESH_ACCESS_TOKEN'],
        'access_token_secret': os.environ['GILGAMESH_ACCESS_TOKEN_SECRET'],
        'blob_connection_string': os.environ['BLOB_CONNECTION_STRING'],
        'state_blob_name': 'gilgamesh_state.json',
        'content_file_path': os.path.join(os.path.dirname(__file__), 'Data', 'parsed_gilgamesh.json'),
        'minor_list_key': 'lines',
        'text_key': 'line_text',
        'major_label_key': 'tablet_heb_ind',
        'custom_numbers_path': os.path.join(os.path.dirname(__file__), 'Data', 'heb_numbers.json'),
        'template': "{}\n\n~ לוּחַ {} שׁוּרָה {}.",
        'description_template': "מצייץ את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָ{}. בוט בהשראת @%s מאת @%s" % (os.environ['GILGAMESH_CREDIT_INSPIRED'], os.environ['GILGAMESH_CREDIT_CREATOR'])
    }

    bot = SequentialContentBot(config)
    bot.run()


# =============================================================================
# Bluesky — Tehilim and Gilgamesh only
# Staggered every 6 hours so the two accounts do not post in the same minute.
# Bios say "מפרסם" where the Twitter bios said "מצייץ".
# The creator credit is David's Bluesky handle, not the X handle @owl_fruit.
# =============================================================================

def _tehilim_bsky_config():
    # Chapter label is filled later with str.format. The creator credit is fixed.
    description_template = (
        "מפרסם תהילים להצלת עם ישראל. עכשיו במזמור {}'. בוט מאת @owl-fruit.bsky.social"
    )
    return {
        "handle": os.environ.get("TEHILIM_BSKY_HANDLE"),
        "app_password": os.environ.get("TEHILIM_BSKY_APP_PASSWORD"),
        "handle_env": "TEHILIM_BSKY_HANDLE",
        "password_env": "TEHILIM_BSKY_APP_PASSWORD",
        "bot_label": "Tehilim",
        "blob_connection_string": os.environ["BLOB_CONNECTION_STRING"],
        "state_blob_name": "tehilim_bsky_state.json",
        "content_file_path": os.path.join(os.path.dirname(__file__), "Data", "parsed_tehilim.json"),
        "minor_list_key": "verses",
        "text_key": "verse_text",
        "major_label_key": "chapter_heb_ind",
        "minor_label_key": "verse_heb_ind",
        "template": "{}\n~ {}', {}'",
        "description_template": description_template,
    }


def _gilgamesh_bsky_config():
    description_template = (
        "מפרסם את עֲלִילוֹת גִּלְגָּמֶשׁ. עכשיו בלוח הָ{}. בוט בהשראת @%s מאת @owl-fruit.bsky.social"
        % os.environ["GILGAMESH_CREDIT_INSPIRED"]
    )
    return {
        "handle": os.environ.get("GILGAMESH_BSKY_HANDLE"),
        "app_password": os.environ.get("GILGAMESH_BSKY_APP_PASSWORD"),
        "handle_env": "GILGAMESH_BSKY_HANDLE",
        "password_env": "GILGAMESH_BSKY_APP_PASSWORD",
        "bot_label": "Gilgamesh",
        "blob_connection_string": os.environ["BLOB_CONNECTION_STRING"],
        "state_blob_name": "gilgamesh_bsky_state.json",
        "content_file_path": os.path.join(os.path.dirname(__file__), "Data", "parsed_gilgamesh.json"),
        "minor_list_key": "lines",
        "text_key": "line_text",
        "major_label_key": "tablet_heb_ind",
        "custom_numbers_path": os.path.join(os.path.dirname(__file__), "Data", "heb_numbers.json"),
        "template": "{}\n\n~ לוּחַ {} שׁוּרָה {}.",
        "description_template": description_template,
    }


@app.timer_trigger(schedule="0 0 */6 * * *", arg_name="mytimer", run_on_startup=False)
def tehilim_bsky_timer(mytimer: func.TimerRequest) -> None:
    """Post the next Tehilim verse at 00:00, 06:00, 12:00, and 18:00 UTC."""
    utc_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logging.info("Tehilim Bluesky timer trigger function ran at %s", utc_timestamp)

    bot = BlueskySequentialBot(_tehilim_bsky_config())
    bot.run()


@app.timer_trigger(schedule="0 0 3-23/6 * * *", arg_name="mytimer", run_on_startup=False)
def gilgamesh_bsky_timer(mytimer: func.TimerRequest) -> None:
    """Post the next Gilgamesh line at 03:00, 09:00, 15:00, and 21:00 UTC."""
    utc_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logging.info("Gilgamesh Bluesky timer trigger function ran at %s", utc_timestamp)

    bot = BlueskySequentialBot(_gilgamesh_bsky_config())
    bot.run()


# =============================================================================
# DidBiBiQuitToday Bot - Posts constant phrase at specific time daily
# Disabled: timer and anonymous HTTP API are not registered with the Functions host.
# =============================================================================

def _get_bibi_quit_config():
    """Get BiBi Quit bot configuration from environment variables"""
    return {
        'consumer_key': os.environ['BIBI_QUIT_CONSUMER_KEY'],
        'consumer_secret': os.environ['BIBI_QUIT_CONSUMER_SECRET'],
        'access_token': os.environ['BIBI_QUIT_ACCESS_TOKEN'],
        'access_token_secret': os.environ['BIBI_QUIT_ACCESS_TOKEN_SECRET'],
        'blob_connection_string': os.environ['BLOB_CONNECTION_STRING'],
        'bot_name': 'bibi_quit',
        'constant_phrase': os.environ['BIBI_QUIT_PHRASE'],
        'timezone': ISRAEL_TZ,
        'target_hour': int(os.environ['BIBI_QUIT_HOUR'])
    }


# Disabled: not registered with the Functions host.
# Was: @app.timer_trigger(schedule="0 0 20,21 * * *", arg_name="mytimer", run_on_startup=False)
def bibi_quit_timer(mytimer: func.TimerRequest) -> None:
    """Timer trigger for BiBi Quit bot - posts at 23:00 Israel time"""
    utc_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logging.info('DidBiBiQuitToday timer trigger executed at %s', utc_timestamp)

    config = _get_bibi_quit_config()
    bot = ConstantPhraseBot(config)
    bot.run()


# Disabled: not registered with the Functions host.
# Was: @app.route(route="api/bibi", methods=["GET", "POST"], auth_level=func.AuthLevel.ANONYMOUS)
def bibi_quit_api(req: func.HttpRequest) -> func.HttpResponse:
    """HTTP API for managing BiBi Quit bot overrides and kill switch"""
    logging.info('DidBiBiQuitToday API request received.')

    config = _get_bibi_quit_config()
    bot = ConstantPhraseBot(config)
    result = bot.handle_http_request(req)

    return func.HttpResponse(
        json.dumps(result['body'], indent=2, ensure_ascii=False),
        status_code=result['status'],
        mimetype="application/json"
    )

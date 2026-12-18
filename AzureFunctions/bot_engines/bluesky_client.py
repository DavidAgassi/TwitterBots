import logging

from atproto import Client, models

PROFILE_COLLECTION = "app.bsky.actor.profile"
PROFILE_RKEY = "self"

# Values that must never be sent to Bluesky. The settings template and the
# deploy script both ship stand-ins until the accounts exist.
_EXACT_PLACEHOLDERS = {
    "placeholder",
    "changeme",
    "todo",
    "your-handle",
    "your-app-password",
    "your-tehilim-handle",
    "your-gilgamesh-handle",
    "your-tehilim-app-password",
    "your-gilgamesh-app-password",
}
_PLACEHOLDER_FRAGMENTS = (
    "your-tehilim-handle",
    "your-tehilim-app-password",
    "your-gilgamesh-handle",
    "your-gilgamesh-app-password",
    "your-handle",
    "your-app-password",
)


def is_unconfigured_credential(value):
    """Return True when a handle or app password is missing or still a placeholder."""
    if value is None:
        return True
    text = str(value).strip()
    if not text:
        return True
    if "<" in text or ">" in text:
        return True
    lowered = text.lower()
    if lowered in _EXACT_PLACEHOLDERS:
        return True
    return any(fragment in lowered for fragment in _PLACEHOLDER_FRAGMENTS)


def _account_did(client):
    me = getattr(client, "me", None)
    did = getattr(me, "did", None) if me is not None else None
    if not did:
        did = getattr(client, "_auth_session_did", None)
    if not did:
        raise RuntimeError("Bluesky login did not provide an account DID")
    return did


def _record_with_description(value, description):
    """Copy a profile record and set description, keeping every other field."""
    if isinstance(value, dict):
        updated = dict(value)
        updated["description"] = description
        updated.setdefault("$type", PROFILE_COLLECTION)
        return updated

    # DotDict.__getattr__ returns None for unknown names, so hasattr() is not enough.
    model_copy = getattr(value, "model_copy", None)
    if callable(model_copy):
        updated = model_copy(deep=True)
        updated.description = description
        return updated

    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        updated = dict(to_dict())
        updated["description"] = description
        updated.setdefault("$type", PROFILE_COLLECTION)
        return updated

    raise TypeError("Unsupported profile record type: %s" % type(value).__name__)


class BlueskyClient:
    """atproto.Client wrapper for one bot account.

    Posts are Hebrew. The profile bio is an in-place edit of the existing
    app.bsky.actor.profile record (rkey "self"), written back with
    swap_record. A failed read is never turned into a new record: both
    accounts already have an avatar, banner, display name, and Automation
    label, and a bare profile would wipe them.
    """

    def __init__(self, handle, app_password, sdk_client=None):
        self.handle = handle
        self.app_password = app_password
        self._sdk = sdk_client
        self._logged_in = False

    def _ensure_session(self):
        if self._sdk is None:
            self._sdk = Client()
        if not self._logged_in:
            self._sdk.login(self.handle, self.app_password)
            self._logged_in = True
            logging.info("Logged in to Bluesky as %s", self.handle)
        return self._sdk

    def post(self, text):
        client = self._ensure_session()
        return client.send_post(text=text, langs=["he"])

    def update_profile_description(self, description):
        """Set description on the current profile and keep every other field.

        get_record errors, including HTTP 400 "Could not locate record",
        propagate and put_record is not called. The write always passes
        swap_record so it cannot replace the configured profile.
        """
        client = self._ensure_session()
        did = _account_did(client)
        current = client.com.atproto.repo.get_record(
            models.ComAtprotoRepoGetRecord.Params(
                repo=did,
                collection=PROFILE_COLLECTION,
                rkey=PROFILE_RKEY,
            )
        )
        cid = current.cid
        if not cid:
            raise RuntimeError(
                "Bluesky profile record has no CID; refusing to put without swap_record"
            )
        return client.com.atproto.repo.put_record(
            models.ComAtprotoRepoPutRecord.Data(
                repo=did,
                collection=PROFILE_COLLECTION,
                rkey=PROFILE_RKEY,
                record=_record_with_description(current.value, description),
                swap_record=cid,
            )
        )

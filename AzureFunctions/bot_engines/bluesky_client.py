import logging

from atproto import Client, models
from atproto.exceptions import BadRequestError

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


def _is_missing_profile(exc):
    """True only for the getRecord 'record does not exist' response.

    Any other BadRequest must not be treated as an empty profile, or a put
    without swap_record could replace a record that is still there.
    """
    chunks = [str(exc)]
    response = getattr(exc, "response", None)
    content = getattr(response, "content", None)
    if isinstance(content, dict):
        chunks.append(str(content.get("error", "")))
        chunks.append(str(content.get("message", "")))
    elif content is not None:
        chunks.append(str(getattr(content, "error", "")))
        chunks.append(str(getattr(content, "message", "")))
    text = " ".join(chunks).lower()
    return "could not locate record" in text or "record not found" in text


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
    """Thin wrapper around atproto.Client for one bot account.

    Login uses the handle and an app password. Posts are Hebrew. Profile
    updates read app.bsky.actor.profile (rkey 'self') and write it back with
    com.atproto.repo.put_record, passing swap_record when the record exists.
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
        client = self._ensure_session()
        did = _account_did(client)
        params = models.ComAtprotoRepoGetRecord.Params(
            repo=did,
            collection=PROFILE_COLLECTION,
            rkey=PROFILE_RKEY,
        )
        try:
            current = client.com.atproto.repo.get_record(params)
        except BadRequestError as exc:
            if not _is_missing_profile(exc):
                raise
            current = None
            logging.info("Bluesky profile record is missing; creating one")

        if current is None:
            record = models.AppBskyActorProfile.Record(description=description)
            swap_record = None
        else:
            record = _record_with_description(current.value, description)
            swap_record = current.cid
            if not swap_record:
                logging.warning(
                    "Bluesky profile record has no CID; updating description without swap_record"
                )

        data_kwargs = {
            "repo": did,
            "collection": PROFILE_COLLECTION,
            "rkey": PROFILE_RKEY,
            "record": record,
        }
        if swap_record:
            data_kwargs["swap_record"] = swap_record

        return client.com.atproto.repo.put_record(
            models.ComAtprotoRepoPutRecord.Data(**data_kwargs)
        )

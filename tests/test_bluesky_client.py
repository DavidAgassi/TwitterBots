from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from atproto import models
from atproto.exceptions import BadRequestError
from atproto_client.models.blob_ref import BlobRef, IpldLink
from atproto_client.models.dot_dict import DotDict

from bot_engines.bluesky_client import (
    PROFILE_COLLECTION,
    PROFILE_RKEY,
    BlueskyClient,
    is_unconfigured_credential,
)


class _Response:
    def __init__(self, content, status_code=400):
        self.status_code = status_code
        self.content = content


def test_unconfigured_credentials():
    assert is_unconfigured_credential(None)
    assert is_unconfigured_credential("")
    assert is_unconfigured_credential("   ")
    assert is_unconfigured_credential("<your-tehilim-handle>.bsky.social")
    assert is_unconfigured_credential("<your-gilgamesh-app-password>")
    assert is_unconfigured_credential("PLACEHOLDER")
    assert is_unconfigured_credential("your-tehilim-handle.bsky.social")
    assert is_unconfigured_credential("your-gilgamesh-app-password")

    assert not is_unconfigured_credential("tehilim.bsky.social")
    assert not is_unconfigured_credential("abcd-efgh-ijkl-mnop")


def _client(sdk):
    return BlueskyClient("tehilim.bsky.social", "abcd-efgh-ijkl-mnop", sdk_client=sdk)


def _logged_in_sdk():
    sdk = MagicMock()
    sdk.me = SimpleNamespace(did="did:plc:test")
    return sdk


def test_post_logs_in_and_sets_hebrew():
    sdk = _logged_in_sdk()
    with patch("bot_engines.bluesky_client.Client", return_value=sdk) as client_cls:
        BlueskyClient("tehilim.bsky.social", "abcd-efgh-ijkl-mnop").post("שלום")

    client_cls.assert_called_once_with()
    sdk.login.assert_called_once_with("tehilim.bsky.social", "abcd-efgh-ijkl-mnop")
    sdk.send_post.assert_called_once_with(text="שלום", langs=["he"])


def test_profile_update_preserves_fields_and_passes_swap_record():
    record = models.AppBskyActorProfile.Record(
        display_name="תהילים",
        description="ישן",
        avatar=BlobRef(mime_type="image/jpeg", size=10, ref=IpldLink(link="bafkreiavatar")),
        banner=BlobRef(mime_type="image/png", size=20, ref=IpldLink(link="bafkreibanner")),
        labels=models.ComAtprotoLabelDefs.SelfLabels(
            values=[models.ComAtprotoLabelDefs.SelfLabel(val="!no-unauthenticated")]
        ),
        pinned_post=models.ComAtprotoRepoStrongRef.Main(
            uri="at://did:plc:xyz/app.bsky.feed.post/abc",
            cid="bafyreipinned",
        ),
    )
    record.via = "custom-client"

    sdk = _logged_in_sdk()
    sdk.com.atproto.repo.get_record.return_value = SimpleNamespace(cid="bafyreiexisting", value=record)
    client = _client(sdk)

    client.update_profile_description("חדש")
    client.post("פסוק")

    sdk.login.assert_called_once()
    params = sdk.com.atproto.repo.get_record.call_args.args[0]
    assert params.repo == "did:plc:test"
    assert params.collection == PROFILE_COLLECTION
    assert params.rkey == PROFILE_RKEY

    data = sdk.com.atproto.repo.put_record.call_args.args[0]
    updated = data.record
    assert updated is not record
    assert record.description == "ישן"
    assert updated.description == "חדש"
    assert updated.display_name == "תהילים"
    assert updated.avatar.mime_type == "image/jpeg"
    assert updated.avatar.size == 10
    assert updated.avatar.ref.link == "bafkreiavatar"
    assert updated.banner.mime_type == "image/png"
    assert updated.banner.ref.link == "bafkreibanner"
    assert updated.labels.values[0].val == "!no-unauthenticated"
    assert updated.pinned_post.uri == "at://did:plc:xyz/app.bsky.feed.post/abc"
    assert updated.pinned_post.cid == "bafyreipinned"
    assert updated.model_extra["via"] == "custom-client"
    assert data.swap_record == "bafyreiexisting"
    assert data.collection == PROFILE_COLLECTION
    assert data.rkey == PROFILE_RKEY
    sdk.send_post.assert_called_once_with(text="פסוק", langs=["he"])


def test_profile_update_preserves_dict_and_dotdict_fields():
    fields = {
        "$type": PROFILE_COLLECTION,
        "displayName": "גלגמש",
        "description": "old",
        "avatar": {"$type": "blob", "ref": {"$link": "bafkreiavatar"}, "mimeType": "image/jpeg", "size": 10},
        "banner": {"$type": "blob", "ref": {"$link": "bafkreibanner"}, "mimeType": "image/png", "size": 20},
        "labels": {"$type": "com.atproto.label.defs#selfLabels", "values": [{"val": "x"}]},
        "pinnedPost": {"uri": "at://did:plc:xyz/app.bsky.feed.post/abc", "cid": "bafyreipin"},
        "extraField": "keep-me",
    }

    for value in (dict(fields), DotDict(fields)):
        sdk = _logged_in_sdk()
        sdk.com.atproto.repo.get_record.return_value = SimpleNamespace(cid="cid-1", value=value)
        _client(sdk).update_profile_description("חדש")
        data = sdk.com.atproto.repo.put_record.call_args.args[0]
        # put_record's Data model parses a dict record into the profile model.
        dumped = data.record.model_dump(by_alias=True, exclude_none=True)
        assert dumped["description"] == "חדש"
        assert dumped["displayName"] == "גלגמש"
        assert dumped["avatar"]["ref"]["$link"] == "bafkreiavatar"
        assert dumped["avatar"]["mimeType"] == "image/jpeg"
        assert dumped["banner"]["ref"]["$link"] == "bafkreibanner"
        assert dumped["labels"]["values"][0]["val"] == "x"
        assert dumped["pinnedPost"]["uri"] == "at://did:plc:xyz/app.bsky.feed.post/abc"
        assert dumped["pinnedPost"]["cid"] == "bafyreipin"
        assert dumped["extraField"] == "keep-me"
        assert data.swap_record == "cid-1"


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(
            BadRequestError(
                _Response(
                    {
                        "error": "InvalidRequest",
                        "message": "Could not locate record: at://did:plc:test/app.bsky.actor.profile/self",
                    }
                )
            ),
            id="http-400-could-not-locate-record",
        ),
        pytest.param(
            BadRequestError(_Response({"error": "InvalidRequest", "message": "Invalid swap"})),
            id="http-400-other",
        ),
        pytest.param(RuntimeError("transport failure"), id="other-error"),
    ],
)
def test_profile_update_raises_on_get_record_error_without_put(error):
    """A failed read must not create or replace the profile.

    Both accounts already have avatar, banner, display name, and an
    Automation label. put_record of a bare record would wipe them, including
    when get_record returns HTTP 400 "Could not locate record".
    """
    sdk = _logged_in_sdk()
    sdk.com.atproto.repo.get_record.side_effect = error
    with pytest.raises(type(error)):
        _client(sdk).update_profile_description("ביו חדש")
    sdk.com.atproto.repo.put_record.assert_not_called()


def test_profile_update_refuses_put_without_cid():
    sdk = _logged_in_sdk()
    sdk.com.atproto.repo.get_record.return_value = SimpleNamespace(
        cid=None,
        value={"description": "old", "displayName": "שם", "$type": PROFILE_COLLECTION},
    )
    with pytest.raises(RuntimeError, match="swap_record"):
        _client(sdk).update_profile_description("ביו חדש")
    sdk.com.atproto.repo.put_record.assert_not_called()

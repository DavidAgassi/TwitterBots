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


def _missing_profile_error():
    return BadRequestError(
        _Response(
            {
                "error": "InvalidRequest",
                "message": "Could not locate record: at://did:plc:test/app.bsky.actor.profile/self",
            }
        )
    )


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


def test_missing_profile_is_created_without_swap_record():
    sdk = _logged_in_sdk()
    sdk.com.atproto.repo.get_record.side_effect = _missing_profile_error()
    _client(sdk).update_profile_description("ביו חדש")

    data = sdk.com.atproto.repo.put_record.call_args.args[0]
    assert data.swap_record is None
    assert data.rkey == PROFILE_RKEY
    assert data.record.description == "ביו חדש"
    assert data.collection == PROFILE_COLLECTION


def test_other_bad_request_does_not_overwrite_profile():
    sdk = _logged_in_sdk()
    sdk.com.atproto.repo.get_record.side_effect = BadRequestError(
        _Response({"error": "InvalidRequest", "message": "Invalid swap"})
    )
    with pytest.raises(BadRequestError):
        _client(sdk).update_profile_description("ביו חדש")
    sdk.com.atproto.repo.put_record.assert_not_called()

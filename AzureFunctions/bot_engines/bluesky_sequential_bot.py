import json
import logging

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.storage.blob import BlobServiceClient

from bot_engines.bluesky_client import BlueskyClient, is_unconfigured_credential


class BlueskySequentialBot:
    """Post the next item from a JSON corpus to Bluesky and remember the position.

    State lives in its own blob under the bot-state container. A missing blob
    (ResourceNotFoundError) starts at major=0, minor=0. Any other storage or
    parse failure is logged and leaves the position where it is: nothing is
    posted and nothing is written back.
    """

    def __init__(self, config, blob_service_client=None, bluesky_client=None):
        """
        config: {
            'handle': str,
            'app_password': str,
            'handle_env': str,
            'password_env': str,
            'bot_label': str,
            'blob_connection_string': str,
            'state_blob_name': str,
            'content_file_path': str,
            'minor_list_key': str,
            'text_key': str,
            'major_label_key': str,
            'minor_label_key': str or absent,
            'template': str,
            'description_template': str,
            'custom_numbers_path': str or absent,
        }
        """
        self.config = config
        self.container_name = "bot-state"
        self.blob_name = config["state_blob_name"]
        self._blob_service_client = blob_service_client
        self.bluesky = bluesky_client or BlueskyClient(
            config.get("handle") or "",
            config.get("app_password") or "",
        )

    def _blobs(self):
        if self._blob_service_client is None:
            self._blob_service_client = BlobServiceClient.from_connection_string(
                self.config["blob_connection_string"]
            )
        return self._blob_service_client

    def load_json(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def _credentials_ready(self):
        handle = self.config.get("handle")
        password = self.config.get("app_password")
        problems = []
        if is_unconfigured_credential(handle):
            problems.append(
                "%s is missing or still a placeholder" % self.config.get("handle_env", "BSKY_HANDLE")
            )
        if is_unconfigured_credential(password):
            problems.append(
                "%s is missing or still a placeholder" % self.config.get("password_env", "BSKY_APP_PASSWORD")
            )
        if problems:
            logging.error(
                "%s: %s. Skipping post without advancing state.",
                self.config.get("bot_label", "Bluesky bot"),
                "; ".join(problems),
            )
            return False
        return True

    def get_state(self):
        """Load {major, minor} from blob storage.

        ResourceNotFoundError (no container or no blob) returns None so the
        caller can start at the beginning. Every other error propagates.
        """
        blob_client = self._blobs().get_container_client(self.container_name).get_blob_client(self.blob_name)
        try:
            data = blob_client.download_blob().readall()
        except ResourceNotFoundError:
            logging.info("State blob '%s' does not exist", self.blob_name)
            return None

        state = json.loads(data)
        if not isinstance(state, dict):
            raise ValueError("State blob '%s' is not a JSON object" % self.blob_name)
        logging.info(
            "Loaded state from blob '%s': major=%s, minor=%s",
            self.blob_name,
            state.get("major"),
            state.get("minor"),
        )
        return state

    def save_state(self, state):
        try:
            self._write_state(state)
        except Exception:
            logging.exception(
                "Failed to save state to '%s'. Position was not advanced.",
                self.blob_name,
            )
            raise
        logging.info(
            "Saved state to blob '%s': major=%s, minor=%s",
            self.blob_name,
            state["major"],
            state["minor"],
        )

    def _write_state(self, state):
        container_client = self._blobs().get_container_client(self.container_name)
        try:
            container_client.create_container()
        except ResourceExistsError:
            pass
        blob_client = container_client.get_blob_client(self.blob_name)
        blob_client.upload_blob(json.dumps(state), overwrite=True)

    def validate_state(self, state, content):
        """Return state when the indexes point at a real item.

        Out-of-range indexes are a corrupt cursor, not a missing blob, and
        fall back to the start. A missing key is left for the caller to abort
        on, so a partial document does not rewind the corpus.
        """
        major_idx = state["major"]
        minor_idx = state["minor"]
        minor_list_key = self.config["minor_list_key"]
        in_range = (
            isinstance(major_idx, int)
            and isinstance(minor_idx, int)
            and not isinstance(major_idx, bool)
            and not isinstance(minor_idx, bool)
            and 0 <= major_idx < len(content)
            and 0 <= minor_idx < len(content[major_idx][minor_list_key])
        )
        if not in_range:
            logging.warning(
                "Invalid state in '%s': major=%s, minor=%s. Resetting to 0, 0",
                self.blob_name,
                major_idx,
                minor_idx,
            )
            return {"major": 0, "minor": 0}
        return {"major": major_idx, "minor": minor_idx}

    def compose(self, content, major_idx, minor_idx):
        """Return (post_text, description or None).

        The description is only set at the first item of a major unit, which
        is when the profile bio changes.
        """
        current_major = content[major_idx]
        minor_list = current_major[self.config["minor_list_key"]]
        current_item = minor_list[minor_idx]
        text = current_item[self.config["text_key"]]
        major_label = current_major[self.config["major_label_key"]]

        if self.config.get("minor_label_key"):
            minor_label = current_item[self.config["minor_label_key"]]
        elif self.config.get("custom_numbers_path"):
            custom_numbers = self.load_json(self.config["custom_numbers_path"])
            minor_label = custom_numbers[minor_idx]
        else:
            minor_label = str(minor_idx + 1)

        post_text = self.config["template"].format(text, major_label, minor_label)
        description = None
        if minor_idx == 0 and self.config.get("description_template"):
            description = self.config["description_template"].format(major_label)
        return post_text, description

    def _advance(self, content, major_idx, minor_idx):
        minor_list = content[major_idx][self.config["minor_list_key"]]
        minor_idx += 1
        if minor_idx >= len(minor_list):
            minor_idx = 0
            major_idx = (major_idx + 1) % len(content)
        return {"major": major_idx, "minor": minor_idx}

    def run(self):
        if not self._credentials_ready():
            return False

        try:
            content = self.load_json(self.config["content_file_path"])
            state = self.get_state()
        except Exception:
            logging.exception(
                "Failed to load content or state for %s. Not posting and not advancing state.",
                self.config.get("bot_label", "bot"),
            )
            return False

        if state is None:
            logging.warning(
                "State not found in '%s'. Starting from the beginning: major=0, minor=0",
                self.blob_name,
            )
            state = {"major": 0, "minor": 0}
        else:
            try:
                state = self.validate_state(state, content)
            except Exception:
                logging.exception(
                    "State blob '%s' could not be used. Not posting and not advancing state.",
                    self.blob_name,
                )
                return False

        major_idx = state["major"]
        minor_idx = state["minor"]
        try:
            text, description = self.compose(content, major_idx, minor_idx)
        except Exception:
            logging.exception("Failed to format the next post. Not posting and not advancing state.")
            return False

        if description:
            try:
                self.bluesky.update_profile_description(description)
                logging.info("Updated Bluesky profile description: %s", description)
            except Exception:
                logging.exception("Failed to update Bluesky profile description")

        try:
            self.bluesky.post(text)
            logging.info("Posted to Bluesky: %s", text)
        except Exception:
            logging.exception("Failed to post to Bluesky. State was not advanced.")
            return False

        self.save_state(self._advance(content, major_idx, minor_idx))
        return True

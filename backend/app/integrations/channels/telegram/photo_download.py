"""Prepare a Telegram photo between database transactions."""

from dataclasses import dataclass

from app.content import media
from app.content.models import MediaAsset
from app.core.clock import Clock
from app.core.config import get_settings
from app.core.context import WorkspaceContext
from app.integrations.channels.telegram.client import TelegramClient
from app.integrations.storage.base import MediaStorage
from app.integrations.storage.registry import get_media_storage

MAX_PHOTO_BYTES = 20 * 1024 * 1024
FILENAME = "telegram_upload.jpg"


class PhotoDownloadRequired(Exception):
    def __init__(self, file_id: str, ctx: WorkspaceContext) -> None:
        self.file_id = file_id
        self.ctx = ctx


@dataclass(frozen=True)
class StoredPhoto:
    asset: MediaAsset
    storage: MediaStorage


@dataclass(frozen=True)
class InvalidPhoto:
    reason: str
    byte_size: int


PhotoData = StoredPhoto | InvalidPhoto | int | Exception


def prepare_photo(
    client: TelegramClient, clock: Clock, request: PhotoDownloadRequired
) -> PhotoData:
    info = client.get_file(request.file_id)
    size = info.get("file_size")
    if size is not None and int(size) > MAX_PHOTO_BYTES:
        return int(size)
    path = info.get("file_path")
    if not isinstance(path, str) or not path:
        raise RuntimeError("Telegram file metadata has no file path")
    raw = client.download_file(path)
    if len(raw) > MAX_PHOTO_BYTES:
        return len(raw)
    try:
        processed = media.process_image(raw)
    except media.MediaRejected as exc:
        return InvalidPhoto(exc.reason, len(raw))

    storage = get_media_storage(get_settings(), clock)
    return StoredPhoto(media.store_image(clock, storage, request.ctx, processed, FILENAME), storage)

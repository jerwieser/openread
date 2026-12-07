"""Files in Azure Blob Storage, or on disk when no connection string is set.

Media (covers, photos) uses the media container. Collected static files are
hashed on disk, then uploaded to the static container when production settings
point ``staticfiles`` storage here.
"""

import logging
import mimetypes
from functools import cached_property
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles.storage import ManifestStaticFilesStorage
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import Storage

logger = logging.getLogger(__name__)


class AzureBlobStorage(Storage):
    """One container. Names are paths like book_covers/abc.jpg or css/app.css."""

    def __init__(self, container_name=None):
        self.connection_string = settings.AZURE_STORAGE_CONNECTION_STRING
        self.container_name = container_name or settings.AZURE_STORAGE_CONTAINER

    @cached_property
    def _service(self):
        from azure.storage.blob import BlobServiceClient

        return BlobServiceClient.from_connection_string(self.connection_string)

    def _container(self):
        return self._service.get_container_client(self.container_name)

    def _open(self, name, mode="rb"):
        from azure.core.exceptions import ResourceNotFoundError
        from django.core.files.base import ContentFile

        try:
            data = self._container().download_blob(name).readall()
        except ResourceNotFoundError as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(data, name=name)

    def _save(self, name, content):
        from azure.storage.blob import ContentSettings

        if hasattr(content, "seek"):
            content.seek(0)
        data = content.read()
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._container().upload_blob(
            name,
            data,
            overwrite=True,
            content_settings=ContentSettings(
                content_type=content_type,
                cache_control="public, max-age=31536000, immutable",
            ),
        )
        return name

    def get_available_name(self, name, max_length=None):
        # upload_blob overwrites, so keep the given name instead of probing
        # the container and inventing file_a1b2c3d.ext when it already exists.
        name = str(name).replace("\\", "/")
        if max_length and len(name) > max_length:
            raise SuspiciousFileOperation(
                f"Storage can not find an available filename for {name!r}. "
                'Please make sure that the corresponding file field allows sufficient "max_length".'
            )
        return name

    def exists(self, name):
        return self._container().get_blob_client(name).exists()

    def delete(self, name):
        self._container().delete_blob(name)

    def listdir(self, path):
        prefix = path.strip("/")
        if prefix:
            prefix += "/"
        directories, files = set(), []
        for blob in self._container().list_blobs(name_starts_with=prefix):
            relative = blob.name[len(prefix) :]
            if not relative:
                continue
            directory, separator, _filename = relative.partition("/")
            if separator:
                directories.add(directory)
            else:
                files.append(directory)
        return sorted(directories), files

    def get_modified_time(self, name):
        from django.utils import timezone

        modified = self._container().get_blob_client(name).get_blob_properties().last_modified
        if timezone.is_naive(modified):
            return timezone.make_aware(modified, timezone.utc)
        return modified

    def url(self, name):
        base = self._service.url.rstrip("/")
        return f"{base}/{self.container_name}/{name}"

    def size(self, name):
        return self._container().get_blob_client(name).get_blob_properties().size


class AzureStaticStorage(ManifestStaticFilesStorage):
    """Hashed static files, served from the public static container.

    Hashing stays on local disk (the same work WhiteNoise does). ``post_process``
    then uploads ``STATIC_ROOT`` to Azure. ``{% static %}`` points at the blob
    URL, so that container has to allow anonymous read.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._remote = AzureBlobStorage(container_name=settings.AZURE_STORAGE_CONTAINER_STATIC)

    def url(self, name, force=False):
        local_url = super().url(name, force=force)
        return self._remote.url(self._blob_name(local_url))

    def post_process(self, paths, dry_run=False, **options):
        yield from super().post_process(paths, dry_run=dry_run, **options)
        if not dry_run:
            self._upload_collected()

    def _blob_name(self, local_url):
        path = local_url.split("?", 1)[0].split("#", 1)[0]
        prefix = settings.STATIC_URL
        if not prefix.endswith("/"):
            prefix += "/"
        for candidate in (prefix, "/" + prefix):
            if path.startswith(candidate):
                return path[len(candidate) :]
        return path.lstrip("/")

    def _upload_collected(self):
        from azure.storage.blob import ContentSettings

        root = Path(settings.STATIC_ROOT)
        container = self._remote._container()
        uploaded = 0
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(root).as_posix()
            content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
            with path.open("rb") as data:
                container.upload_blob(
                    name,
                    data,
                    overwrite=True,
                    content_settings=ContentSettings(
                        content_type=content_type,
                        cache_control="public, max-age=31536000, immutable",
                    ),
                )
            uploaded += 1
        logger.info("Uploaded %s static files to Azure container %s", uploaded, self._remote.container_name)

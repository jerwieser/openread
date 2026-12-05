"""Media files. Azure Blob Storage when the connection string is set, disk otherwise."""

import mimetypes
from functools import cached_property

from django.conf import settings
from django.core.files.storage import Storage


class AzureBlobStorage(Storage):
    """Pictures in one container. Names are paths like book_covers/abc.jpg."""

    def __init__(self):
        self.connection_string = settings.AZURE_STORAGE_CONNECTION_STRING
        self.container_name = settings.AZURE_STORAGE_CONTAINER

    @cached_property
    def _service(self):
        from azure.storage.blob import BlobServiceClient

        return BlobServiceClient.from_connection_string(self.connection_string)

    def _container(self):
        return self._service.get_container_client(self.container_name)

    def _save(self, name, content):
        from azure.storage.blob import ContentSettings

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

    def exists(self, name):
        return self._container().get_blob_client(name).exists()

    def delete(self, name):
        self._container().delete_blob(name)

    def url(self, name):
        base = self._service.url.rstrip("/")
        return f"{base}/{self.container_name}/{name}"

    def size(self, name):
        return self._container().get_blob_client(name).get_blob_properties().size

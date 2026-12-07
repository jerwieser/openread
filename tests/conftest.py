import pytest

from accounts.models import User
from catalogue.services import work_create


@pytest.fixture
def reader(db):
    return User.objects.create_user(
        email="ada@example.com",
        password="OpenRead-test-pass-91",
        name="Ada Lovelace",
    )


@pytest.fixture
def other(db):
    return User.objects.create_user(
        email="grace@example.com",
        password="OpenRead-test-pass-91",
        name="Grace Hopper",
    )


@pytest.fixture
def admin_reader(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        password="OpenRead-test-pass-91",
        name="Admin",
    )


@pytest.fixture
def reader_client(client, reader):
    client.force_login(reader)
    return client


@pytest.fixture
def book(db):
    return work_create(
        title="Pride and Prejudice",
        author_name="Jane Austen",
        year=1813,
        categories=["classics"],
        is_curated=True,
    )


@pytest.fixture
def another_book(db):
    return work_create(
        title="Jane Eyre",
        author_name="Charlotte Brontë",
        year=1847,
        is_curated=True,
    )

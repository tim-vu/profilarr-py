import os
from collections.abc import Iterator

import pytest

import profilarr


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: needs a running Profilarr; run through scripts/with-profilarr.sh",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("PROFILARR_URL") and os.environ.get("PROFILARR_API_KEY"):
        return

    skip = pytest.mark.skip(
        reason="PROFILARR_URL/PROFILARR_API_KEY not set (see scripts/with-profilarr.sh)"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def profilarr_host() -> str:
    return f"{os.environ['PROFILARR_URL']}/api/v1"


def make_client(host: str, api_key: str | None) -> profilarr.ApiClient:
    keys = {} if api_key is None else {"apiKey": api_key}
    return profilarr.ApiClient(profilarr.Configuration(host=host, api_key=keys))


@pytest.fixture
def api_client(profilarr_host: str) -> Iterator[profilarr.ApiClient]:
    with make_client(profilarr_host, os.environ["PROFILARR_API_KEY"]) as client:
        yield client

"""Run with: scripts/with-profilarr.sh pytest -m integration tests"""

import os
import time
from collections.abc import Iterator

import pytest

import profilarr
from conftest import make_client
from profilarr import (
    AnnouncementsApi,
    ArrApi,
    BackupSettingsUpdate,
    BackupsApi,
    DatabasesApi,
    JobResponse,
    JobsApi,
    SystemApi,
)

pytestmark = pytest.mark.integration

GZIP_MAGIC = b"\x1f\x8b"


def wait_for_job(
    api_client: profilarr.ApiClient, job_id: int, timeout: float = 60
) -> JobResponse:
    jobs = JobsApi(api_client)
    deadline = time.monotonic() + timeout
    while True:
        job = jobs.get_job(job_id)
        if job.status not in ("queued", "running"):
            return job
        if time.monotonic() > deadline:
            pytest.fail(f"job {job_id} still {job.status} after {timeout}s")
        time.sleep(0.5)


def backup_names(api_client: profilarr.ApiClient) -> set[str]:
    return {backup.filename for backup in BackupsApi(api_client).list_backups()}


def test_health_needs_no_api_key(profilarr_host: str) -> None:
    with make_client(profilarr_host, api_key=None) as client:
        health = SystemApi(client).get_health()

    assert health.status == "healthy"


def test_status_reports_the_pinned_version(api_client: profilarr.ApiClient) -> None:
    status = SystemApi(api_client).get_status()

    assert status.version == os.environ["PROFILARR_VERSION"]
    assert status.databases == []
    assert status.arrs == []


@pytest.mark.parametrize("api_key", [None, "wrong-key"])
def test_requests_without_a_valid_key_get_401(profilarr_host: str, api_key: str | None) -> None:
    with (
        make_client(profilarr_host, api_key) as client,
        pytest.raises(profilarr.UnauthorizedException) as raised,
    ):
        SystemApi(client).get_status()

    assert raised.value.status == 401


def test_unknown_database_is_404(api_client: profilarr.ApiClient) -> None:
    with pytest.raises(profilarr.NotFoundException) as raised:
        DatabasesApi(api_client).get_database(999_999)

    assert raised.value.status == 404


def test_fresh_instance_has_empty_collections(api_client: profilarr.ApiClient) -> None:
    assert ArrApi(api_client).list_arr_instances() == []
    assert DatabasesApi(api_client).list_databases() == []
    assert AnnouncementsApi(api_client).list_announcements() == []


@pytest.fixture
def restore_backup_settings(api_client: profilarr.ApiClient) -> Iterator[None]:
    backups = BackupsApi(api_client)
    original = backups.get_backup_settings()

    yield

    backups.update_backup_settings(
        BackupSettingsUpdate(
            schedule=original.schedule,
            retentionDays=original.retention_days,
            enabled=original.enabled,
        )
    )


@pytest.mark.usefixtures("restore_backup_settings")
def test_backup_settings_round_trip(api_client: profilarr.ApiClient) -> None:
    backups = BackupsApi(api_client)
    before = backups.get_backup_settings()
    enabled = not before.enabled
    update = BackupSettingsUpdate(schedule="weekly", retentionDays=12, enabled=enabled)

    returned = backups.update_backup_settings(update)

    expected = before.model_copy(
        update={"schedule": "weekly", "retention_days": 12, "enabled": enabled}
    )
    assert returned == expected
    assert backups.get_backup_settings() == expected


def test_backup_create_download_upload_delete(api_client: profilarr.ApiClient) -> None:
    backups = BackupsApi(api_client)
    existing = backup_names(api_client)

    job = wait_for_job(api_client, backups.create_backup().job_id)

    assert (job.job_type, job.status) == ("backup.create", "success")
    assert job.started_at is not None and job.finished_at is not None
    assert job.result is not None and job.result.status == "success"
    assert job.result.error is None
    [created] = backup_names(api_client) - existing

    archive = backups.download_backup(created)
    assert archive.startswith(GZIP_MAGIC)

    uploaded = backups.upload_backup(
        file=("backup-uploaded.tar.gz", archive),
        _headers={"Origin": os.environ["PROFILARR_URL"]},
    )
    assert uploaded.size == len(archive)
    assert backup_names(api_client) - existing == {created, uploaded.filename}

    for name in (created, uploaded.filename):
        assert backups.delete_backup(name).success is True
    assert backup_names(api_client) == existing


def test_upload_without_origin_is_rejected_as_a_cross_site_form(
    api_client: profilarr.ApiClient,
) -> None:
    with pytest.raises(profilarr.ForbiddenException) as raised:
        BackupsApi(api_client).upload_backup(file=("backup-x.tar.gz", GZIP_MAGIC))

    assert "Cross-site POST form submissions are forbidden" in (raised.value.body or "")

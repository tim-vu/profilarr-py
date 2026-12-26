"""Required nullable fields accept the nulls a fresh Profilarr 2.3.1 sends."""

import pydantic
import pytest

import profilarr

FRESH_STATUS = {
    "version": "2.3.1",
    "uptime": 0,
    "timezone": "UTC",
    "databases": [
        {
            "id": 1,
            "name": "Dictionarry",
            "enabled": True,
            "lastSyncedAt": None,
            "syncStrategy": "auto",
            "counts": {
                "customFormats": 256,
                "qualityProfiles": 11,
                "regularExpressions": 666,
                "delayProfiles": 2,
            },
        }
    ],
    "arrs": [],
    "jobs": {"active": 1, "queued": 4, "nextRunAt": "2026-12-26T09:04:28.635Z"},
    "backups": {"enabled": True, "lastBackupAt": None},
    "announcements": {"unread": 0},
}

QUEUED_JOB = {
    "id": 6,
    "jobType": "backup.create",
    "status": "queued",
    "source": "manual",
    "createdAt": "2026-12-26T08:04:28.781Z",
    "startedAt": None,
    "finishedAt": None,
    "result": None,
}


def test_status_of_a_fresh_instance_deserializes() -> None:
    status = profilarr.StatusResponse.from_dict(FRESH_STATUS)

    assert status is not None
    assert status.databases[0].last_synced_at is None
    assert status.backups.last_backup_at is None


def test_nulls_survive_a_round_trip() -> None:
    status = profilarr.StatusResponse.from_dict(FRESH_STATUS)
    job = profilarr.JobResponse.from_dict(QUEUED_JOB)

    assert status is not None and job is not None
    status_dict = status.to_dict()
    assert status_dict["databases"][0]["lastSyncedAt"] is None
    assert status_dict["backups"] == {"enabled": True, "lastBackupAt": None}
    assert profilarr.StatusResponse.from_dict(status_dict) == status
    assert job.to_dict() == QUEUED_JOB


def test_job_result_keeps_null_output_and_error() -> None:
    finished = {
        **QUEUED_JOB,
        "status": "success",
        "startedAt": "2026-12-26T08:04:28.784Z",
        "finishedAt": "2026-12-26T08:04:29.756Z",
        "result": {"status": "success", "output": None, "error": None, "durationMs": 972},
    }

    job = profilarr.JobResponse.from_dict(finished)

    assert job is not None and job.result is not None
    assert (job.result.output, job.result.error) == (None, None)
    assert job.to_dict() == finished


def test_fields_without_nullable_still_reject_null() -> None:
    with pytest.raises(pydantic.ValidationError):
        profilarr.StatusResponse.from_dict({**FRESH_STATUS, "version": None})

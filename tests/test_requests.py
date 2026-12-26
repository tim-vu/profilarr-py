"""What the generated client sends, recorded by a local HTTP server."""

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import profilarr


@dataclass
class RecordedRequest:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes


class RecordingHandler(BaseHTTPRequestHandler):
    requests: list[RecordedRequest] = []
    reply_status = 200
    reply_body: object = {}

    def handle_any(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        RecordingHandler.requests.append(
            RecordedRequest(self.command, self.path, dict(self.headers), self.rfile.read(length))
        )

        payload = json.dumps(RecordingHandler.reply_body).encode()
        self.send_response(RecordingHandler.reply_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PATCH = do_DELETE = handle_any

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server_host() -> Iterator[str]:
    RecordingHandler.requests = []
    RecordingHandler.reply_status = 200
    RecordingHandler.reply_body = {}
    server = HTTPServer(("127.0.0.1", 0), RecordingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    yield f"http://127.0.0.1:{server.server_port}/api/v1"

    server.shutdown()
    thread.join()
    server.server_close()


def backups_api(host: str) -> profilarr.BackupsApi:
    configuration = profilarr.Configuration(host=host, api_key={"apiKey": "secret"})
    return profilarr.BackupsApi(profilarr.ApiClient(configuration))


def only_request() -> RecordedRequest:
    [request] = RecordingHandler.requests
    return request


def test_api_key_is_sent_in_the_x_api_key_header(server_host: str) -> None:
    RecordingHandler.reply_body = []

    backups_api(server_host).list_backups()

    request = only_request()
    assert (request.method, request.path) == ("GET", "/api/v1/backups")
    assert request.headers["X-Api-Key"] == "secret"


def test_create_backup_sends_no_body(server_host: str) -> None:
    RecordingHandler.reply_status = 202
    RecordingHandler.reply_body = {"jobId": 7}

    created = backups_api(server_host).create_backup()

    request = only_request()
    assert created.job_id == 7
    assert (request.method, request.path, request.body) == ("POST", "/api/v1/backups", b"")
    assert "Content-Type" not in request.headers


def test_settings_update_sends_only_the_fields_that_were_set(server_host: str) -> None:
    RecordingHandler.reply_body = {
        "schedule": "weekly",
        "retentionDays": 30,
        "enabled": True,
        "includeDatabase": True,
        "compressionEnabled": True,
    }

    update = profilarr.BackupSettingsUpdate(schedule="weekly")

    backups_api(server_host).update_backup_settings(update)

    request = only_request()
    assert request.method == "PATCH"
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.body) == {"schedule": "weekly"}


def test_upload_sends_the_archive_as_a_multipart_file_field(server_host: str) -> None:
    RecordingHandler.reply_status = 201
    RecordingHandler.reply_body = {
        "filename": "backup-x.tar.gz",
        "size": 4,
        "sizeFormatted": "4 B",
    }

    backups_api(server_host).upload_backup(file=("backup-x.tar.gz", b"\x1f\x8b\x08\x00"))

    request = only_request()
    assert request.headers["Content-Type"].startswith("multipart/form-data; boundary=")
    disposition = b'Content-Disposition: form-data; name="file"; filename="backup-x.tar.gz"'
    assert disposition in request.body
    assert b"\x1f\x8b\x08\x00" in request.body

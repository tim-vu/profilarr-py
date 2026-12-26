"""scripts/check-3.0-subset.sh, run on edited copies of tests/fixtures/spec."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "scripts" / "check-3.0-subset.sh"
SPEC = ROOT / "tests" / "fixtures" / "spec"


def run_check(spec_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(CHECK), str(spec_dir)], capture_output=True, text=True)


def edited_spec(tmp_path: Path, file: str, old: str, new: str) -> Path:
    spec_dir = tmp_path / "spec"
    shutil.copytree(SPEC, spec_dir)
    path = spec_dir / file
    text = path.read_text()
    assert old in text, f"{old!r} not in {file}"
    path.write_text(text.replace(old, new, 1))
    return spec_dir


STATUS_SYNC_REF = "      $ref: '#/StatusArrSync'"
DRIFT_REF_ITEM = "        - $ref: '#/StatusArrDrift'"
DRIFT_ONEOF = "      oneOf:\n" + DRIFT_REF_ITEM + "\n        - type: 'null'"
JOB_OUTPUT = "    output:\n      type: string"
ERROR_FIELD = "    error:\n      type: string"
ERROR_DESCRIPTION = "      type: string\n      description: Error message"


def case(name: str, file: str, old: str, new: str, *message: str) -> object:
    return pytest.param(file, old, new, *message, id=name)


REJECTED = [
    case(
        "type list, flow", "schemas/jobs.yaml", JOB_OUTPUT,
        "    output:\n      type: [string, 'null']",
        "type is a list",
    ),
    case(
        "type list, block", "schemas/jobs.yaml", JOB_OUTPUT,
        "    output:\n      type:\n        - string\n        - 'null'",
        "type is a list",
    ),
    case(
        "$ref then sibling", "schemas/status.yaml", STATUS_SYNC_REF,
        STATUS_SYNC_REF + "\n      nullable: true",
        "$ref with sibling keys",
    ),
    case(
        "sibling then $ref", "schemas/status.yaml", STATUS_SYNC_REF,
        "      description: x\n" + STATUS_SYNC_REF,
        "$ref with sibling keys",
    ),
    case(
        "$ref list item with sibling", "schemas/status.yaml", DRIFT_REF_ITEM,
        DRIFT_REF_ITEM + "\n          description: x",
        "$ref with sibling keys",
    ),
    case(
        "const", "schemas/common.yaml", "  type: string\n  enum:",
        "  type: string\n  const: healthy\n  enum:",
        "const (OpenAPI 3.1)",
    ),
    case(
        "type null as a property", "schemas/common.yaml", ERROR_FIELD,
        "    error:\n      type: 'null'",
        "type null outside a oneOf/anyOf list item",
    ),
    case(
        "type null in allOf", "schemas/status.yaml", "      oneOf:",
        "      allOf:",
        "type null outside a oneOf/anyOf list item",
    ),
    case(
        "numeric exclusiveMinimum", "schemas/common.yaml", ERROR_DESCRIPTION,
        "      type: integer\n      exclusiveMinimum: 0\n      description: Error message",
        "exclusiveMinimum is a number",
    ),
    case(
        "examples list", "schemas/common.yaml", "      example: Unauthorized",
        "      examples:\n        - Unauthorized",
        "examples is a list",
    ),
    case(
        "flow mapping", "schemas/status.yaml", STATUS_SYNC_REF,
        "      { $ref: '#/StatusArrSync' }",
        "flow collection",
    ),
    case(
        "webhooks", "openapi.yaml", "servers:",
        "webhooks:\n  x:\n    post:\n      summary: x\nservers:",
        "webhooks (OpenAPI 3.1)",
    ),
    case(
        "openapi 3.2", "openapi.yaml", "openapi: 3.1.0",
        "openapi: 3.2.0",
        "does not declare openapi 3.1.x",
    ),
]

ACCEPTED = [
    case(
        "keywords inside a description", "paths/arr.yaml", "**Use cases:**",
        "const: if: $ref: x\n      type:\n      - a",
    ),
    case(
        "oneOf list not indented", "schemas/status.yaml", DRIFT_ONEOF,
        "      oneOf:\n      - $ref: '#/StatusArrDrift'\n      - type: 'null'",
    ),
    case(
        "property named type", "schemas/common.yaml", ERROR_FIELD,
        ERROR_FIELD + "\n    type:\n      type: string",
    ),
    case(
        "boolean exclusiveMinimum", "schemas/common.yaml", ERROR_DESCRIPTION,
        "      type: integer\n      minimum: 0\n      exclusiveMinimum: true\n"
        "      description: Error message",
    ),
    case(
        "flow list as a value", "schemas/common.yaml", "  type: string\n  enum:",
        "  type: string\n  x-tags: [a, b]\n  enum:",
    ),
]


def test_fixture_passes() -> None:
    result = run_check(SPEC)

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("file", "old", "new", "message"), REJECTED)
def test_rejects(tmp_path: Path, file: str, old: str, new: str, message: str) -> None:
    result = run_check(edited_spec(tmp_path, file, old, new))

    assert result.returncode != 0
    assert message in result.stderr


@pytest.mark.parametrize(("file", "old", "new"), ACCEPTED)
def test_accepts(tmp_path: Path, file: str, old: str, new: str) -> None:
    result = run_check(edited_spec(tmp_path, file, old, new))

    assert result.returncode == 0, result.stderr

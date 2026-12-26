# Maintaining profilarr-py

## What is generated

`./generate.sh` writes everything under `profilarr/` and the packaging files
(`README.md`, `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt`,
`test-requirements.txt`, `tox.ini`, `.gitignore`, `.openapi-generator*`). Never
edit these by hand. CI fails if they differ from the generator output.

Maintained by hand:

| Path | Purpose |
| --- | --- |
| `versions.env` | Generator version and the pinned Profilarr image (tag + digest). Renovate edits it. |
| `scripts/` | `fetch-spec.sh`, `check-3.0-subset.sh`, `mark-version.sh` (used by `generate.sh`), `with-profilarr.sh` (test container). |
| `tests/` | Unit and integration tests. |

## Generating

```sh
./generate.sh
```

Needs network access, a JRE (CI uses Temurin 25), curl, jq, git, tar and
sha256sum. It fetches the spec from `docs/api/v1` at tag `v<PROFILARR_VERSION>`
of [Dictionarry-Hub/profilarr](https://github.com/Dictionarry-Hub/profilarr).
It stops if that tag doesn't point at the commit the pinned image was built
from, or if the spec uses OpenAPI 3.1 features (`check-3.0-subset.sh`).

## Tests

```sh
pytest tests                                       # unit tests
scripts/with-profilarr.sh pytest -m integration tests
```

`with-profilarr.sh` needs docker or podman (`$CONTAINER_ENGINE` overrides).

## New Profilarr release

1. Renovate opens a PR that bumps `PROFILARR_VERSION` and `PROFILARR_DIGEST`,
   with the footer `Release-As: <version>`.
2. `regenerate.yml` regenerates the client on that branch, runs the tests
   against the new image and commits the result.
3. Review the regenerated client. If `generate.sh` stopped at the 3.0 check,
   the spec needs a closer look before the client can be generated.
4. Merge with **rebase** or a merge commit; a squash merge drops the
   `Release-As:` footer.

## Version policy

The package version is the Profilarr version.

- Profilarr releases ship through `Release-As` (above).
- Generator and GitHub Actions updates are `chore(deps)` and don't release.
- A client-only fix ships with the footer `Release-As: <version>.post1`.
- Merging release-please's PR tags the release, and `release.yml` publishes to
  PyPI.

## One-time setup

1. Create the GitHub repository `tim-vu/profilarr-py` and push `main`.
2. Install the Renovate GitHub App on the repository.
3. Allow GitHub Actions to create and approve pull requests (Settings →
   Actions → General → Workflow permissions).
4. Allow rebase merging (Settings → General → Pull Requests).
5. On PyPI, add a pending trusted publisher for project `profilarr-py`: owner
   `tim-vu`, repository `profilarr-py`, workflow `release.yml`, environment
   `pypi`. Then create the `pypi` environment in the GitHub repository
   settings.

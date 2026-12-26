#!/usr/bin/env bash
# Fetch docs/api/v1 from Profilarr's release tag into <dest-dir>, after checking
# that the tag points at the commit the pinned image was built from.
#
# Usage: fetch-spec.sh <dest-dir>
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <dest-dir>" >&2
  exit 2
fi
dest="$1"

here="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# shellcheck source=versions.env
source "$here/versions.env"

source_repo="https://github.com/Dictionarry-Hub/profilarr.git"
tag="v${PROFILARR_VERSION}"
registry="${PROFILARR_IMAGE%%/*}"
repository="${PROFILARR_IMAGE#*/}"

fail() {
  echo "fetch-spec: $*" >&2
  exit 1
}

token="$(curl -sSf "https://${registry}/token?scope=repository:${repository}:pull" | jq -er .token)"

# fetch_blob <manifests|blobs> <digest> <file>
fetch_blob() {
  if ! curl -sSfL -o "$3" \
    -H "Authorization: Bearer ${token}" \
    -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.docker.distribution.manifest.v2+json" \
    "https://${registry}/v2/${repository}/$1/$2"; then
    fail "could not fetch ${PROFILARR_IMAGE} $1/$2 from the registry"
  fi
  if [ "sha256:$(sha256sum "$3" | cut -d' ' -f1)" != "$2" ]; then
    fail "${PROFILARR_IMAGE}: $1/$2 does not match its digest"
  fi
}

fetch_blob manifests "$PROFILARR_DIGEST" "$tmp/index.json"
builds=()
for manifest in $(jq -r '.manifests[] | select(.platform.os == "linux") | .digest' "$tmp/index.json"); do
  fetch_blob manifests "$manifest" "$tmp/manifest.json"
  fetch_blob blobs "$(jq -er .config.digest "$tmp/manifest.json")" "$tmp/config.json"
  builds+=("$(jq -er '.config.Labels | "\(.["org.opencontainers.image.version"]) \(.["org.opencontainers.image.revision"])"' "$tmp/config.json")")
done

if [ "${#builds[@]}" -eq 0 ]; then
  fail "${PROFILARR_IMAGE}@${PROFILARR_DIGEST} has no linux images"
fi
if [ "$(printf '%s\n' "${builds[@]}" | sort -u | wc -l)" -ne 1 ]; then
  fail "the platform images of ${PROFILARR_DIGEST} disagree on their build: ${builds[*]}"
fi
read -r built_version revision <<<"${builds[0]}"

if [ "$built_version" != "$tag" ]; then
  fail "image was built as ${built_version}, expected ${tag}"
fi

git init -q --bare "$tmp/repo"
git -C "$tmp/repo" fetch -q --depth 1 "$source_repo" "refs/tags/${tag}"
tag_commit="$(git -C "$tmp/repo" rev-parse 'FETCH_HEAD^{commit}')"

if [ "$tag_commit" != "$revision" ]; then
  fail "${tag} of ${source_repo} is ${tag_commit}, but the image was built from ${revision}"
fi

git -C "$tmp/repo" archive "$tag_commit" docs/api/v1 | tar -x -C "$tmp"
mv "$tmp/docs/api/v1" "$dest"

echo "Fetched the spec of Profilarr ${tag} (${tag_commit}) from ${source_repo}" >&2

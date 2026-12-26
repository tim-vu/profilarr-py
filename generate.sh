#!/usr/bin/env bash
# Regenerate the client. Requires a JRE, curl, jq, git, tar and sha256sum.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# shellcheck source=versions.env
source "$here/versions.env"
package_version="$(jq -er '.["."]' "$here/.release-please-manifest.json")"
spec="$tmp/spec"
jar="$tmp/openapi-generator-cli.jar"

"$here/scripts/fetch-spec.sh" "$spec"
curl -sSfL -o "$jar" \
  "https://repo1.maven.org/maven2/org/openapitools/openapi-generator-cli/${GENERATOR_VERSION}/openapi-generator-cli-${GENERATOR_VERSION}.jar"

# The spec declares 3.1 but is written in 3.0 (`nullable: true`).
"$here/scripts/check-3.0-subset.sh" "$spec"
sed -i -E 's/^openapi: 3\.1\.[0-9]+$/openapi: 3.0.3/' "$spec/openapi.yaml"
if ! grep -qx 'openapi: 3.0.3' "$spec/openapi.yaml"; then
  echo "generate.sh: could not relabel the spec as OpenAPI 3.0.3" >&2
  exit 1
fi

java -jar "$jar" generate \
  -i "$spec/openapi.yaml" \
  -g python \
  -o "$tmp/out" \
  --git-user-id=tim-vu \
  --git-repo-id=profilarr-py \
  --additional-properties="packageName=profilarr,projectName=profilarr-py,packageVersion=${package_version},library=urllib3,packageUrl=https://github.com/tim-vu/profilarr-py" \
  --global-property=apiTests=false,modelTests=false,apiDocs=false,modelDocs=false

rm -rf "$tmp/out/.github" "$tmp/out/.travis.yml" "$tmp/out/.gitlab-ci.yml" "$tmp/out/git_push.sh"

"$here/scripts/mark-version.sh" "$tmp/out" "$package_version"

for generated in "$tmp"/out/* "$tmp"/out/.[!.]*; do
  rm -rf "${here:?}/$(basename "$generated")"
done
cp -a "$tmp/out/." "$here/"

echo "Regenerated Profilarr client ${package_version} (Profilarr ${PROFILARR_VERSION}) in $here"

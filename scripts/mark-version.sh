#!/usr/bin/env bash
# Set the package metadata of a generated client and add release-please markers.
#
# Usage: mark-version.sh <generated-dir> <package-version>
set -euo pipefail

dir="$1"
version="$2"
marker="x-release-please-version"
description="Unofficial Python client for the Profilarr API, generated from the OpenAPI spec Profilarr serves."
author="OpenAPI Generator community"

fail() {
  echo "mark-version: $*" >&2
  exit 1
}

# mark <file> <version-line-regex> <comment-syntax>
mark() {
  local file="$dir/$1" pattern="$2" comment="$3"

  sed -i -E "\\#${pattern}# s|\$| ${comment}|" "$file"

  if [ "$(grep -c "$marker" "$file")" -ne 1 ]; then
    fail "expected exactly one $marker marker in $1"
  fi
}

# replace_line <file> <regex matching exactly one line> <replacement>
replace_line() {
  local file="$dir/$1" pattern="$2" replacement="$3"

  if [ "$(grep -cE "$pattern" "$file")" -ne 1 ]; then
    fail "expected exactly one line matching '$pattern' in $1"
  fi
  sed -i -E "s#${pattern}#${replacement}#" "$file"
}

mark pyproject.toml "^version = \"${version}\"\$" "# ${marker}"
mark setup.py "^VERSION = \"${version}\"\$" "# ${marker}"
mark profilarr/__init__.py "^__version__ = \"${version}\"\$" "# ${marker}"
mark profilarr/api_client.py "self.user_agent = 'OpenAPI-Generator/${version}/python'\$" "# ${marker}"
mark README.md "^- Package version: ${version}\$" "<!--- ${marker} -->"

replace_line pyproject.toml '^name = "profilarr"$' 'name = "profilarr-py"'

replace_line pyproject.toml '^description = ".*"$' "description = \"${description}\""
replace_line setup.py '^    description=".*",$' "    description=\"${description}\","
sed -i "/^    long_description=\"\"\"\\\\\$/{n;s#^.*\$#    ${description}#}" "$dir/setup.py"
sed -i -e "2i ${description}" -e '2,/^$/{/^$/!d}' "$dir/README.md"

if [ "$(grep -c "^    ${description}\$" "$dir/setup.py")" -ne 1 ] \
  || [ "$(sed -n 2p "$dir/README.md")" != "${description}" ] \
  || [ -n "$(sed -n 3p "$dir/README.md")" ]; then
  fail "could not set the package description"
fi

replace_line pyproject.toml '^  \{name = "[^"]*",email = "team@openapitools.org"\},$' "  {name = \"${author}\",email = \"team@openapitools.org\"},"
replace_line setup.py '^    author="[^"]*",$' "    author=\"${author}\","

# This version line cannot carry a marker.
config="$dir/profilarr/configuration.py"
sed -i \
  -e "s|\"SDK Package Version: ${version}\"|\"SDK Package Version: {sdk_version}\"|" \
  -e 's|format(env=sys.platform, pyversion=sys.version)|format(env=sys.platform, pyversion=sys.version, sdk_version=__import__("profilarr").__version__)|' \
  "$config"

if ! grep -q "sdk_version=__import__" "$config" || grep -q "SDK Package Version: ${version}" "$config"; then
  fail "could not patch SDK version in configuration.py"
fi

#!/usr/bin/env bash
# Fail if a block-style YAML spec uses anything OpenAPI 3.0 cannot express.
#
# Usage: check-3.0-subset.sh <spec-dir>
set -euo pipefail

dir="$1"
root="$dir/openapi.yaml"

if ! grep -qE '^openapi: 3\.1\.[0-9]+$' "$root"; then
  echo "check-3.0-subset: $root does not declare openapi 3.1.x; revisit the 3.0.3 relabel" >&2
  exit 1
fi

# shellcheck disable=SC2016 # an awk program, not shell
find "$dir" -name '*.yaml' -print0 | sort -z | xargs -0 awk '
  function fail(why) {
    printf "check-3.0-subset: %s:%d: %s\n", FILENAME, FNR, why > "/dev/stderr"
    failed = 1
  }

  function close_mappings_from(col,    c) {
    for (c in keys) {
      if (c + 0 >= col) {
        if (has_ref[c] && keys[c] > 1) {
          printf "check-3.0-subset: %s:%d: $ref with sibling keys\n", FILENAME, ref_line[c] > "/dev/stderr"
          failed = 1
        }
        delete keys[c]; delete has_ref[c]; delete ref_line[c]
      }
    }
  }

  FNR == 1 { close_mappings_from(0); delete branch_list_at; scalar_indent = -1; pending = "" }

  {
    line = $0
    if (line ~ /^[ ]*(#.*)?$/) next

    match(line, /^ */); indent = RLENGTH

    if (scalar_indent >= 0) {
      if (indent > scalar_indent) next
      scalar_indent = -1
    }

    body = substr(line, indent + 1)
    item = (body ~ /^- /)
    if (item) body = substr(body, 3)
    keycol = indent + (item ? 2 : 0)

    if (pending != "" && item && indent >= pending_col) fail(pending " is a list (OpenAPI 3.1)")
    pending = ""

    close_mappings_from(indent + 1)

    if (body ~ /^[{[]/) {
      fail("flow collection (not checked by this script)")
      next
    }
    if (body !~ /^("[^"]*"|\047[^\047]*\047|[^:"\047 ][^:]*):( |$)/) {
      if (!item) fail("unrecognized line")
      next
    }
    key = body; sub(/:( .*)?$/, "", key); gsub(/^["\047]|["\047]$/, "", key)
    value = body; sub(/^("[^"]*"|\047[^\047]*\047|[^:"\047 ][^:]*):[ ]*/, "", value); sub(/[ ]+#.*$/, "", value)

    keys[keycol]++
    if (key == "$ref") { has_ref[keycol] = 1; ref_line[keycol] = FNR }

    if (value ~ /^[|>][-+]?$/) { scalar_indent = keycol; next }
    if (value ~ /^\{/) fail("flow mapping (not checked by this script)")

    if (key ~ /^(const|\$defs|\$schema|\$id|\$anchor|\$dynamicRef|\$dynamicAnchor|prefixItems|if|then|else|dependentSchemas|dependentRequired|unevaluatedProperties|unevaluatedItems|patternProperties|propertyNames|contentMediaType|contentEncoding|contentSchema|webhooks|jsonSchemaDialect|pathItems)$/)
      fail(key " (OpenAPI 3.1)")
    if ((key == "type" || key == "examples") && value ~ /^\[/) fail(key " is a list (OpenAPI 3.1)")
    if ((key == "type" || key == "examples") && value == "") { pending = key; pending_col = keycol }
    if (key ~ /^exclusive(Minimum|Maximum)$/ && value ~ /^-?[0-9]/) fail(key " is a number (OpenAPI 3.1)")
    if (key == "type" && value ~ /^["\047]?null["\047]?$/ && !(item && branch_list_at[indent]))
      fail("type null outside a oneOf/anyOf list item")

    if (value == "") branch_list_at[keycol] = branch_list_at[keycol + 2] = (key == "oneOf" || key == "anyOf")
  }

  END { close_mappings_from(0); exit failed }
'

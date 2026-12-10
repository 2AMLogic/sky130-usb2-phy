#!/usr/bin/env bash
# Resolve the base ref the evidence lints are enforced against. Backs the
# "Resolve the append-only base ref" step of the `flow-records` job in
# .github/workflows/ci.yml; the resolved value becomes FLOW_LINT_BASE_REF,
# which .github/scripts/lint.sh forwards to both lints' --base-ref.
#
# Inputs come from the workflow step's `env:` block:
#
#   EVENT    -- github.event_name: pull_request | push | merge_group
#   BEFORE   -- github.event.before                 (push)
#   MG_BASE  -- github.event.merge_group.base_sha   (merge_group)
#
# Behavior per event:
#   pull_request -- first parent of the checked-out PR merge commit. Both
#                   parents must be available in the checkout.
#   push         -- "$BEFORE", falling back to HEAD~1 when unset (the first
#                   push of a branch), as before.
#   merge_group  -- "$MG_BASE", REQUIRED and required to resolve to a commit
#                   in this checkout (`git cat-file -e`). github.base_ref and
#                   github.event.before are both empty on a merge_group run,
#                   so falling through to the push fallback would silently
#                   mis-base a multi-PR group at the group head's first
#                   parent -- an unverified pass, the exact failure mode the
#                   append-only lint exists to prevent. A missing or
#                   unavailable base therefore fails the step instead.
#
# The value is appended to $GITHUB_ENV when that is set (CI) and echoed to
# stdout either way, so local runs and the selftests
# (flow/tests/test_resolve_base_ref.py) can read it without a GITHUB_ENV.
set -uo pipefail

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

case "${EVENT:-}" in
  pull_request)
    lineage=$(git rev-list --parents -n 1 HEAD) \
      || fail "cannot read the pull_request merge commit and its parents"
    read -r _ base pr_head extra <<< "$lineage"
    [[ -n "$pr_head" && -z "$extra" ]] \
      || fail "pull_request requires a two-parent merge checkout with full history"
    for parent in "$base" "$pr_head"; do
      git cat-file -e "${parent}^{commit}" \
        || fail "pull_request merge parent $parent is not available in this checkout"
    done
    REF="$base"
    ;;
  push)
    REF="${BEFORE:-HEAD~1}"
    ;;
  merge_group)
    [ -n "${MG_BASE:-}" ] \
      || fail "merge_group event with an empty merge_group.base_sha -- the append-only base cannot be resolved; refusing to fall back to HEAD~1 or origin/main, which would mis-base the group"
    git cat-file -e "${MG_BASE}^{commit}" 2>/dev/null \
      || fail "merge_group base sha $MG_BASE is not available in this checkout (fetch full history); refusing to mis-base the append-only lint"
    REF="$MG_BASE"
    ;;
  *)
    fail "unsupported event '${EVENT:-<unset>}' -- set EVENT to pull_request, push or merge_group"
    ;;
esac

if [ -n "${GITHUB_ENV:-}" ]; then
  echo "FLOW_LINT_BASE_REF=$REF" >> "$GITHUB_ENV"
fi
echo "FLOW_LINT_BASE_REF=$REF"

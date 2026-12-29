#!/usr/bin/env bash
set -euo pipefail
[[ "$RUN" =~ ^[0-9]+$ && "$TARGET" =~ ^(linux|android)$ ]]
gh api "repos/$GITHUB_REPOSITORY/actions/runs/$RUN" | jq -e --arg repo "$GITHUB_REPOSITORY" \
  '.path==".github/workflows/network.yml" and .head_branch=="main" and .head_repository.full_name==$repo and
   (.event=="workflow_dispatch" or .event=="push") and .conclusion=="success"'
gh run download "$RUN" -n "net-$TARGET" -D net
cd net
sha256sum -c SHA256SUMS
cat sources.txt

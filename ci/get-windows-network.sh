#!/usr/bin/env bash
set -euo pipefail
[[ "$NETWORK" =~ ^[0-9]+$ ]]
gh api "repos/$GITHUB_REPOSITORY/actions/runs/$NETWORK" | jq -e --arg repo "$GITHUB_REPOSITORY" \
  '.path==".github/workflows/windows-network.yml" and .head_repository.full_name==$repo and
   .head_branch=="main" and .event=="workflow_dispatch" and .conclusion=="success"'
gh run download "$NETWORK" -n net-windows-x64 -D net
cd net
sha256sum --strict --quiet -c SHA256SUMS
cat sources.txt

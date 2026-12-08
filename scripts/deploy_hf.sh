#!/usr/bin/env bash
# Deploy the hosted demo to a Hugging Face Docker Space.
#   prerequisites: `uv run hf auth login` (write token), and the Space created as SDK=Docker.
#   usage: scripts/deploy_hf.sh <hf-user>/<space-name>
# Uploads only what the image needs; never .env, runs/, docs/ or git history.
set -euo pipefail
space="${1:?usage: scripts/deploy_hf.sh <hf-user>/<space-name>}"
cd "$(dirname "$0")/.."
test ! -e .env || grep -q "^\.env$" .dockerignore  # .env must never be shipped
test -f data/showcase/summary.json || { echo "data/showcase missing: run 'make showcase' first" >&2; exit 1; }
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
cp -R Dockerfile .dockerignore pyproject.toml uv.lock src configs scripts app data .streamlit "$stage"/
cp deploy/hf/README.md "$stage"/README.md
find "$stage" -name "__pycache__" -prune -exec rm -rf {} +
find "$stage" \( -name ".env" -o -name ".env.*" -o -name "*.pem" -o -name ".DS_Store" -o -name "secrets.toml" \) -delete
# -l: print only file names, never the matching text (which would be the secret)
if grep -rIlE "(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30}|hf_[A-Za-z0-9]{30})" "$stage"; then
  echo "refusing to deploy: something that looks like a credential is in the upload" >&2; exit 1
fi
uv run hf upload "$space" "$stage" . --repo-type=space --commit-message "Deploy Groundline $(git rev-parse --short HEAD)"
echo "https://huggingface.co/spaces/$space"

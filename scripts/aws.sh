#!/usr/bin/env bash
# Preserve profile/region selection; fix only this process's Homebrew expat path.
set -euo pipefail
export AWS_PAGER=""
aws_binary="$(command -v aws || true)"
if [[ -z "$aws_binary" ]]; then
  printf '%s\n' 'AWS CLI not found. Install AWS CLI v2, then retry.' >&2
  exit 127
fi
if [[ "$(uname -s)" == Darwin && -d /opt/homebrew/opt/expat/lib ]]; then
  export DYLD_LIBRARY_PATH="/opt/homebrew/opt/expat/lib${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
fi
exec "$aws_binary" "$@"

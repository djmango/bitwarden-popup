#!/usr/bin/env bash
# Online preparation only. Never point this directory at an existing user profile.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
root=${1:?usage: setup.sh PATH_TO_PRIVATE_TEST_CACHE}
mkdir -p "$root"
root=$(cd "$root" && pwd)
for tool in uv cc openssl xvfb-run Xvfb xauth import magick; do
  command -v "$tool" >/dev/null || { printf 'Missing: %s\n' "$tool" >&2; exit 1; }
done
export UV_CACHE_DIR="$root/uv-cache" UV_PYTHON_INSTALL_DIR="$root/python" PYTHONDONTWRITEBYTECODE=1
if [[ ! -x $root/venv/bin/python ]]; then
  uv venv --python 3.13.16 "$root/venv"
fi
uv pip install --python "$root/venv/bin/python" -r "$here/requirements.txt"
"$root/venv/bin/python" "$here/prepare.py" "$root/cache"
printf '\nReady. Run: %q %q --cache %q --out NEW_DIRECTORY [--package CANDIDATE.zip]\n' "$root/venv/bin/python" "$here/proof.py" "$root/cache"

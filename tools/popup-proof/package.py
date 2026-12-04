#!/usr/bin/env python3
"""Archive a finished Chromium build; do not include any local profiles or test fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

here = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
parser.add_argument('--compare', type=Path, required=True, help='Official upstream Chrome ZIP')
args = parser.parse_args()
build = here / 'apps/browser/build'
manifest = json.loads((build/'manifest.json').read_text())
assert manifest['name'] == 'Vault Popup (unofficial Bitwarden fork)'
assert (build/manifest['action']['default_popup']).is_file()
with zipfile.ZipFile(args.compare) as ref:
    official = json.loads(ref.read('manifest.json'))
    for key in ('permissions', 'optional_permissions', 'host_permissions', 'optional_host_permissions'):
        assert sorted(official.get(key, [])) == sorted(manifest.get(key, [])), key
    for key in ('content_security_policy', 'externally_connectable', 'content_scripts'):
        assert official.get(key) == manifest.get(key), key
assert manifest['version'] == official['version']
args.output.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(args.output, 'x') as out:
    for p in sorted(build.rglob('*')):
        if not p.is_file():
            continue
        assert not p.is_symlink() and p.resolve().is_relative_to(build)
        info = zipfile.ZipInfo(p.relative_to(build).as_posix())
        info.external_attr = 0o100644 << 16
        out.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    # The source and its notices remain available in the fork alongside this archive.
    for name in ['LICENSE.txt', 'LICENSE_GPL.txt', 'LICENSE_BITWARDEN.txt']:
        out.writestr(zipfile.ZipInfo('licenses/'+name), (here/name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(args.output) as out:
    assert out.testzip() is None
with args.output.open('rb') as f:
    print(hashlib.file_digest(f, 'sha256').hexdigest(), args.output)

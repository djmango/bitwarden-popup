#!/usr/bin/env python3
"""Download public, digest-pinned test inputs before the offline proof run."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener

OFFICIAL = '407b741949bc8ba3ba2af425c6a3ef124454c7bd72eb0a1db0679dc3c2fd7713'
ZIP = 'oss-dist-chrome-2026.11.0.zip'
REG = 'https://ghcr.io/v2/dani-garcia/vaultwarden/'
# 1.37.5-alpine, linux/amd64 manifest (not a mutable image tag).
MANIFEST = 'bda2ee084beddcb179ca433a2c24a548205fef9d3807319e3d27aed02eeed3ce'


class StripAuth(HTTPRedirectHandler):
    def redirect_request(self, *args):
        req = super().redirect_request(*args)
        if req:
            req.remove_header('Authorization')
        return req


def download(path, url, digest, headers=None):
    if not path.exists() or sha(path) != digest:
        with build_opener(StripAuth).open(Request(url, headers=headers or {}), timeout=120) as r, path.with_suffix('.part').open('wb') as f:
            shutil.copyfileobj(r, f)
        if sha(path.with_suffix('.part')) != digest:
            raise ValueError(f'Digest mismatch: {path.name}')
        path.with_suffix('.part').replace(path)
    return path


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cache', type=Path)
    cache = ap.parse_args().cache.resolve()
    cache.mkdir(mode=0o700, exist_ok=True, parents=True)
    download(cache / ZIP, f'https://github.com/bitwarden/clients/releases/download/browser-v2026.11.0/{ZIP}', OFFICIAL)
    token = json.load(urlopen('https://ghcr.io/token?scope=repository:dani-garcia/vaultwarden:pull', timeout=30))['token']
    h = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.oci.image.manifest.v1+json'}
    manifest = download(cache / 'image.json', REG + 'manifests/sha256:' + MANIFEST, MANIFEST, h)
    root = cache / 'image'
    for layer in json.loads(manifest.read_text())['layers']:
        digest = layer['digest'].split(':')[1]
        path = download(cache / digest, REG + 'blobs/' + layer['digest'], digest, h)
        with tarfile.open(path) as t:
            for m in t:
                n = m.name.removeprefix('./')
                # The alpine image's Vaultwarden binary is statically linked.
                if not m.isfile() or not (n == 'vaultwarden' or n.startswith('web-vault/')):
                    continue
                data = t.extractfile(m)
                dest = (root / n).resolve()
                if not dest.is_relative_to(root):
                    raise ValueError('Unexpected archive path')
                dest.parent.mkdir(parents=True, exist_ok=True)
                with data, dest.open('wb') as out:
                    shutil.copyfileobj(data, out)
                if n in ('vaultwarden', 'lib/ld-musl-x86_64.so.1'):
                    dest.chmod(0o755)
    print('Verified public extension ZIP and Vaultwarden image. No vault was contacted.')


if __name__ == '__main__':
    main()

# Native toolbar / inline proof

This runs the **supplied Chrome ZIP**, unmodified. It registers a synthetic account on a disposable local Vaultwarden server and imports four logins using the shipped web UI. Two match the local demo form. Nothing reads an existing browser profile, vault, credential store or inbox.

## Run

Use a disposable Linux x86-64 machine. Requirements: Linux with Landlock TCP rules (ABI 4+, generally 6.7+), corresponding Linux headers and `cc`, full Chromium with unpacked-extension support (`chrome.action.openPopup` requires Chrome 127+), Bash, `uv`, `openssl`, `Xvfb`, `xvfb-run`, `xauth`, and ImageMagick 7 with X11 `import`. No Docker daemon, root privileges, system trust-store updates or Bitwarden account required. Tested with Chromium 155.0.8059.79. Do not use this harness to test untrusted extensions.

Run from the repository root:

```sh
H=tools/popup-proof
S=$(mktemp -d "${TMPDIR:-/tmp}/popup-proof-harness.XXXXXXXX")
mkdir -m 700 "$S/tmp"
export TMPDIR="$S/tmp"
"$H/setup.sh" "$S"                  # online: fetch public test dependencies

# Offline: use the pinned official Bitwarden build for a baseline.
"$S/venv/bin/python" "$H/proof.py" --cache "$S/cache" --out "$S/baseline"

# Fresh account, db, TLS key, X display and profile on every invocation.
# Pass the actual built archive, with manifest.json at its root. Use a new output path.
"$S/venv/bin/python" "$H/proof.py" --cache "$S/cache" --package /absolute/path/to/candidate.zip --out "$S/candidate"
```

Use `--chromium /absolute/path/to/chromium` for a nonstandard binary. The setup uses an isolated venv; it fetches the official `bitwarden/clients` `browser-v2026.11.0` `oss-dist-chrome-2026.11.0.zip` (SHA-256 `407b741949bc8ba3ba2af425c6a3ef124454c7bd72eb0a1db0679dc3c2fd7713`) and the official Vaultwarden 1.37.5-alpine linux/amd64 image by manifest digest. The Python downloader checks each layer before unpacking the statically linked server and matching web vault. Run setup in a private cache, not concurrently in a shared cache.

## What passes

- **`toolbar.png`**: full private X display with the actual anchored action over the active local form. Chromium opened it through `chrome.action.openPopup()`. The harness requires exactly one native `POPUP` with `tabId: -1`, the manifest action document, the two synthetic usernames, stable on-screen bounds and the demo site still active. A background extension tab used for login can inspect that popup with `getViews`, but is never substituted for its pixels.
- **`popup.png`**: a crop of that same X display using the native view's own `screenX`, `screenY`, `innerWidth` and `innerHeight`; no UI is reconstructed.
- **`inline.png`**: the browser's actual suggestions after focusing the demo site's empty email field. The fork must show one account before interaction, reveal a second through “Other options,” and fill the selected account on a pointer click. The extension frame must have zero overlap with the form controls and labels, both collapsed and expanded. The upstream baseline uses its original two-row list. The fixture itself contains only the form.
- **`inline-field.png`**: crop of the same screen, around the prompt and the entire sign-in form for the fork.
- On Vault Popup the test also measures the two rendered panes, moves selection by keyboard, searches across the vault, opens the password generator, and fills the local login form by clicking the native inline suggestion. No password is exported.
- **`proof.json`**: archive / screenshot digests, browser and extension versions, image pin, context type, URL and measured bounds. A baseline result is not evidence for a changed package: compare its SHA-256 with `packageSha256` from the **candidate** run. A missing `proof.json` means the run did not pass; never substitute partial images.

## Boundaries and cleanup

The only vault URL is a freshly started TLS loopback listener. Chromium trusts only the generated leaf key in addition to its normal trust set; it does not globally ignore TLS errors. Public names use a dead proxy and fail DNS resolution. Linux Landlock limits browser TCP connections to the two local service ports and denies the vault server all outbound TCP. A seccomp filter also rejects Internet datagram sockets. The script checks the guards and aborts if unsupported; do not remove them to work around an unsupported kernel. Only setup (public software downloads) needs Internet access.

Passwords and the TLS key are new for every run. They are not inputs, CLI flags, or proof artifacts. The server and test profile are removed on ordinary exit, including a failed assertion. Copy the PNGs and `proof.json` to your deliverable directory, then delete **your own** `$S` when finished. If the process is forcibly killed, discard the disposable machine or its private scratch directory. Do not publish a DB, browser profile, debug trace, download cache, or crash dump.

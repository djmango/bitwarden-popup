# Vault Popup

An unofficial fork of the Bitwarden Chrome extension with a search-first toolbar inspired by the 1Password browser popup. It uses your Bitwarden account, not a 1Password account. It is not affiliated with either company.

![The running toolbar showing two matching test logins and the selected login’s details](docs/vault-popup/popup.png)

## Try it in Chrome

1. Extract the built ZIP into a permanent folder. In `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select the folder containing `manifest.json`.
2. Pin **Vault Popup** from Chrome’s extensions menu. Use a separate Chrome profile to try it without two password managers offering to fill the same field. The fork has its own extension storage; it won't copy a signed-in session from Bitwarden.
3. Click its toolbar icon. Search has focus. The list starts with logins matching the current site if any exist; typing searches your vault. Use the arrow keys to switch items, or select one with the mouse. The right pane displays fields and the native Autofill action. The key button opens the generator; `+` creates an item. At narrow widths, selecting a row opens the detail view with a Back button.

On a login form, focusing the field shows the first matching account in a small prompt at the top of the page. Select it to fill, or use its chevron to choose another account. The prompt tries a different edge if page controls are in the way. If no safe position fits, the toolbar still works.

![The running login prompt above the unobstructed email, password and submit controls](docs/vault-popup/inline-field.png)

This is a sideloaded build, not a Chrome Web Store release. It does not receive official Bitwarden extension updates. To update, replace the files in the same folder with a verified newer build and click **Reload** on its Chrome extensions card. Prefer a test vault when evaluating a fork. Native messaging, biometric unlock, SSO integrations and passkeys were not qualified for this fork’s separate extension ID.

## Build and verify

The base is [Bitwarden `browser-v2026.11.0`](https://github.com/bitwarden/clients/releases/tag/browser-v2026.11.0). From the repository root with Node 24 and npm:

```sh
npm ci
npm run build:prod:chrome -w @bitwarden/browser
```

`apps/browser/build/` is the unpacked extension. To make a ZIP and compare permissions, content-script declarations and CSP against the official OSS Chrome archive:

```sh
python3 tools/popup-proof/package.py Vault-Popup-Chrome.zip --compare /path/to/oss-dist-chrome-2026.11.0.zip
```

[Reproduce the screenshots and interaction checks](tools/popup-proof/README.md) using disposable local data. [Candidate evidence](docs/vault-popup/proof.json) · [Inline suggestions](docs/vault-popup/inline-field.png) · [Uncropped native action](docs/vault-popup/toolbar.png). The proof is tied to the SHA-256 of the tested ZIP, not just a commit or a screenshot.

[Upstream project](README.upstream.md) · [License notices](LICENSE.txt). Bitwarden is a trademark or registered trademark of Bitwarden, Inc. 1Password is a trademark of its respective owner. No 1Password artwork or authentication UI is included.

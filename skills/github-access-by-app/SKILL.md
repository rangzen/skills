---
name: github-access-by-app
description: Access GitHub repositories through a configured GitHub App. Use when a task needs authenticated reads or authorized changes to repositories available to that app installation.
---

# GitHub access by app

Use this skill when GitHub access should use a GitHub App. Prefer an already-connected GitHub integration when it is confirmed to use the intended app and account. Otherwise use the local helper in `scripts/github_app_api.py`.

## Local configuration

This skill repository is public. Keep app identifiers and credentials in the local configuration directory, outside every Git repository:

```text
~/.config/github-access-by-app/config.json
~/.config/github-access-by-app/private-key.pem
```

Get the App ID and Client ID from the app's GitHub settings under **Developer settings**, **GitHub Apps**, and **Credentials**. Get the installation account from the account where the app is installed. Add those values to the untracked local configuration file:

```json
{
  "app_id": "APP_ID_FROM_GITHUB",
  "client_id": "CLIENT_ID_FROM_GITHUB",
  "installation_account": "INSTALLATION_ACCOUNT"
}
```

Replace the placeholder values. The App ID and Client ID are identifiers, not secrets, but keep them out of this public skill repository. The helper finds the installation dynamically from `installation_account`, so no installation ID is needed.

The helper reads this file by default. Override the path with `GITHUB_ACCESS_BY_APP_CONFIG`. Restrict the config file to the current user:

```sh
chmod 600 ~/.config/github-access-by-app/config.json
```

## Obtain and store the private key

An owner or administrator of the GitHub App must generate the key:

1. Sign in to GitHub as an owner of the account that owns the app.
2. Open **Settings**, then **Developer settings**, then **GitHub Apps**.
3. Edit the intended app, then open **Credentials** and **Key pairs**.
4. Select **New key**. GitHub downloads a PEM file. Keep the downloaded file private.

Store it at `~/.config/github-access-by-app/private-key.pem`, outside every Git repository:

```sh
mkdir -p ~/.config/github-access-by-app
mv "$HOME/Downloads/NAME-OF-DOWNLOADED-FILE.pem" \
  "$HOME/.config/github-access-by-app/private-key.pem"
chmod 600 ~/.config/github-access-by-app/private-key.pem
```

Replace `NAME-OF-DOWNLOADED-FILE.pem` with the exact downloaded filename. Set `GITHUB_ACCESS_BY_APP_PRIVATE_KEY` if the key lives elsewhere. Never paste the PEM contents into chat, source code, logs, or command arguments. The helper does not print or save JWTs or installation tokens.

If local policy requires keeping credentials under a repository, use a dedicated directory such as `.secrets/` and add this to that repository's root `.gitignore`:

```gitignore
/.secrets/
```

Confirm the ignore rule with `git check-ignore -v .secrets/private-key.pem` before placing a file there. If a key was committed, revoke it in the GitHub App settings, generate a replacement, and check repository history for exposure. GitHub allows multiple app keys, which can support rotation. Validate a replacement before revoking the old key.

The helper needs Python 3, OpenSSL, and network access to `api.github.com`. It refuses to use a private key unless its mode is `600` or stricter.

## Make authenticated requests

The helper reads the local config and PEM file, signs a short-lived RS256 JWT, verifies the app IDs returned by GitHub, finds the selected installation, obtains a one-hour installation token, and makes the requested API call.

Run it from this skill directory:

```sh
python3 scripts/github_app_api.py repositories
python3 scripts/github_app_api.py api GET /repos/OWNER/REPOSITORY
```

For an API write, use the helper only when the user's request authorizes that specific change. Supply JSON with `--data`:

```sh
python3 scripts/github_app_api.py api POST /repos/OWNER/REPOSITORY/issues \
  --data '{"title":"Example","body":"Example issue body"}'
```

The app can only access repositories selected in its installation. A `404` can mean the repository is not selected or is not visible to the installation. A `403` can mean the installation lacks a required permission. Do not infer branch protection settings from a 403 response; report them as unavailable to this app.

For key-management details, see [GitHub's private key guide](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps) and [JWT guide](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app).

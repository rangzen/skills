#!/usr/bin/env python3
"""Call GitHub REST API through a configured GitHub App installation."""

import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import urllib.error
import urllib.request


API_ROOT = "https://api.github.com"
API_VERSION = "2022-11-28"
CONFIG_PATH = Path.home() / ".config/github-access-by-app/config.json"
KEY_PATH = Path.home() / ".config/github-access-by-app/private-key.pem"


def b64url(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


def read_config():
    path = Path(os.environ.get("GITHUB_ACCESS_BY_APP_CONFIG", CONFIG_PATH)).expanduser()
    if not path.is_file():
        fail(
            f"Config file not found at {path}. Create it with app_id, client_id, "
            "and installation_account."
        )
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        fail(f"Config file has mode {mode:04o}; restrict it with chmod 600.")
    try:
        config = json.loads(path.read_text())
        config["app_id"] = int(config["app_id"])
        for field in ("client_id", "installation_account"):
            if not isinstance(config[field], str) or not config[field].strip():
                raise ValueError(f"{field} must be a non-empty string")
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        fail(f"Invalid GitHub App config at {path}: {error}")
    return config


def private_key_path():
    path = Path(os.environ.get("GITHUB_ACCESS_BY_APP_PRIVATE_KEY", KEY_PATH)).expanduser()
    if not path.is_file():
        fail(
            f"Private key not found at {path}. Set GITHUB_ACCESS_BY_APP_PRIVATE_KEY "
            "to the PEM file path."
        )
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        fail(f"Private key has mode {mode:04o}; restrict it with chmod 600 before use.")
    return path


def app_jwt(config, key_path):
    now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = b64url(
        json.dumps(
            {"iat": now - 60, "exp": now + 8 * 60, "iss": config["client_id"]},
            separators=(",", ":"),
        ).encode()
    )
    unsigned = header + b"." + claims
    try:
        signature = subprocess.check_output(
            ["openssl", "dgst", "-sha256", "-sign", str(key_path)],
            input=unsigned,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        fail("OpenSSL is required to sign the GitHub App JWT.")
    except subprocess.CalledProcessError:
        fail("Could not sign the GitHub App JWT. Check that the PEM key is valid.")
    return (unsigned + b"." + b64url(signature)).decode("ascii")


def request(path, token, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        API_ROOT + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "Content-Type": "application/json",
            "User-Agent": "github-access-by-app",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            content = response.read()
            return json.loads(content) if content else None
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read()).get("message", "")
        except (json.JSONDecodeError, AttributeError):
            detail = ""
        fail(f"GitHub API returned HTTP {error.code} for {method} {path}: {detail}")
    except urllib.error.URLError as error:
        fail(f"Could not reach GitHub API: {error.reason}")


def installation_token(config, key_path):
    jwt = app_jwt(config, key_path)
    app = request("/app", jwt)
    if app.get("id") != config["app_id"] or app.get("client_id") != config["client_id"]:
        fail("Local config does not match the GitHub App authenticated by this PEM key.")

    installations = request("/app/installations?per_page=100", jwt)
    installation = next(
        (
            item
            for item in installations
            if item.get("account", {}).get("login") == config["installation_account"]
        ),
        None,
    )
    if installation is None:
        fail("No GitHub App installation found for the configured account.")

    token_data = request(
        f"/app/installations/{installation['id']}/access_tokens",
        jwt,
        method="POST",
        body={},
    )
    return token_data["token"]


def list_repositories(token):
    repositories = []
    page = 1
    while True:
        data = request(f"/installation/repositories?per_page=100&page={page}", token)
        batch = data.get("repositories", [])
        repositories.extend(batch)
        if not batch or len(repositories) >= data.get("total_count", 0):
            break
        page += 1
    repositories.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    result = [
        {
            "name": item.get("full_name"),
            "private": item.get("private"),
            "default_branch": item.get("default_branch"),
            "updated_at": item.get("updated_at"),
            "url": item.get("html_url"),
        }
        for item in repositories
    ]
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("repositories", help="list repositories visible to the app")
    api = subparsers.add_parser("api", help="make a GitHub REST API request")
    api.add_argument("method", choices=["GET", "POST", "PATCH", "PUT", "DELETE"])
    api.add_argument("path", help="API path beginning with /, for example /repos/OWNER/REPOSITORY")
    api.add_argument("--data", help="JSON request body for write methods")
    args = parser.parse_args()

    if args.command == "api" and (
        not args.path.startswith("/") or args.path.startswith("//")
    ):
        fail("API path must be a relative path beginning with one slash.")
    body = None
    if args.command == "api" and args.data is not None:
        try:
            body = json.loads(args.data)
        except json.JSONDecodeError as error:
            fail(f"--data must contain valid JSON: {error}")
    elif args.command == "api" and args.method in {"POST", "PATCH", "PUT"}:
        body = {}

    config = read_config()
    key_path = private_key_path()
    token = installation_token(config, key_path)
    if args.command == "repositories":
        list_repositories(token)
        return
    result = request(args.path, token, method=args.method, body=body)
    print(json.dumps(result, indent=2) if result is not None else "null")


if __name__ == "__main__":
    main()

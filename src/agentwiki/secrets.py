"""Credential references are separate from searchable records; values stay in the OS vault."""

import os
import re
import subprocess
from pathlib import Path, PureWindowsPath, PurePosixPath

from .core import Conflict, Missing, WikiError, SECRET_PATTERN, dumps

ALIAS = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$")
PROVIDERS = ("keyring", "env", "file", "native")


def validate_reference(ref):
    if not isinstance(ref, dict) or set(ref) != {"alias", "provider", "locator", "description"}:
        raise WikiError("Invalid credential reference fields.")
    if not isinstance(ref["alias"], str) or not ALIAS.fullmatch(ref["alias"]):
        raise WikiError(
            "Credential alias must use 1-80 letters, digits, dots, dashes or underscores."
        )
    if ref["provider"] not in PROVIDERS:
        raise WikiError("Unknown credential provider.")
    if not isinstance(ref["locator"], str) or not ref["locator"] or len(ref["locator"]) > 2000:
        raise WikiError("A credential location is required.")
    if not isinstance(ref["description"], str) or len(ref["description"]) > 2000:
        raise WikiError("Invalid credential description.")
    if ref["provider"] == "env" and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ref["locator"]):
        raise WikiError("Invalid environment variable name.")
    if ref["provider"] == "keyring" and not ref["locator"].startswith("agentwiki/"):
        raise WikiError("Keyring references must use an AgentWiki service name.")
    if SECRET_PATTERN.search(dumps(ref)):
        raise WikiError(
            "Possible credential detected in reference metadata; store only its location."
        )
    if ref["provider"] == "file" and not (
        PureWindowsPath(ref["locator"]).is_absolute() or PurePosixPath(ref["locator"]).is_absolute()
    ):
        raise WikiError("File references must be absolute paths to a single credential file.")
    return ref


def references(store):
    with store.connection() as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM secrets ORDER BY alias")]


def reference(store, alias):
    with store.connection() as connection:
        row = connection.execute("SELECT * FROM secrets WHERE alias=?", (alias,)).fetchone()
    if row is None:
        raise Missing("Credential reference not found.")
    return dict(row)


def add_reference(store, alias, provider, locator, description=""):
    ref = validate_reference(
        dict(alias=alias, provider=provider, locator=locator, description=description)
    )
    with store.connection(write=True) as connection:
        if connection.execute("SELECT 1 FROM secrets WHERE alias=?", (alias,)).fetchone():
            raise Conflict(
                "Alias already exists; use a new alias to avoid replacing a credential silently."
            )
        connection.execute(
            "INSERT INTO secrets VALUES (?,?,?,?)", (alias, provider, locator, description)
        )
    return ref


def vault():
    import keyring

    backend = keyring.get_keyring()
    # Do not silently fall back to a third-party plaintext file backend.
    allowed = {
        "keyring.backends.Windows",
        "keyring.backends.macOS",
        "keyring.backends.SecretService",
    }
    if type(backend).__module__ not in allowed:
        raise WikiError(
            "No supported OS keyring. Configure Windows Credential Manager, macOS Keychain, "
            "or Linux Secret Service; alternatively register an env/file/native reference."
        )
    return backend


def set_secret(store, alias, value, description=""):
    locator = "agentwiki/" + store.config["id"]
    ref = validate_reference(
        dict(alias=alias, provider="keyring", locator=locator, description=description)
    )
    if not value or len(value) > 100_000:
        raise WikiError("Credential must be nonempty and at most 100000 characters.")
    backend = vault()
    with store.connection(write=True) as connection:
        if connection.execute("SELECT 1 FROM secrets WHERE alias=?", (alias,)).fetchone():
            raise Conflict("Alias already exists; create a new alias when rotating credentials.")
        try:
            backend.set_password(locator, alias, value)
        except Exception as exc:
            raise WikiError("The OS keyring could not save the credential.") from exc
        try:
            connection.execute(
                "INSERT INTO secrets VALUES (?,?,?,?)", (alias, "keyring", locator, description)
            )
        except Exception:
            backend.delete_password(locator, alias)
            raise
    return ref


def resolve(store, alias):
    ref = reference(store, alias)
    if ref["provider"] == "env":
        value = os.environ.get(ref["locator"])
    elif ref["provider"] == "file":
        path = Path(ref["locator"])
        if not path.is_absolute():
            raise WikiError(
                "Credential file belongs to another platform; register its local location."
            )
        if not path.is_file() or path.stat().st_size > 100_000:
            raise WikiError("Credential file is missing or too large.")
        value = path.read_text(encoding="utf-8-sig").strip()
    elif ref["provider"] == "keyring":
        try:
            value = vault().get_password(ref["locator"], alias)
        except WikiError:
            raise
        except Exception as exc:
            raise WikiError("The OS keyring could not read the credential.") from exc
    else:
        raise WikiError(
            "Native credentials stay in their owning tool. Follow the registered usage instructions."
        )
    if not value:
        raise Missing("Credential value unavailable in this environment.")
    return value


def run(store, alias, variable, command):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable) or not command:
        raise WikiError("Provide a valid --env name and a command after --.")
    env = os.environ.copy()
    env[variable] = resolve(store, alias)
    # No shell interpolation. The user's chosen process inherits the credential.
    return subprocess.run(command, env=env, check=False).returncode

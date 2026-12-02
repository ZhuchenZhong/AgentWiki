"""The storage boundary shared by CLI, migrations and the local workspace."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

KINDS = ("profile", "preference", "rule", "service", "workflow")
STATES = ("draft", "active", "archived")
FIELDS = {"kind", "title", "body", "scope", "status", "source", "tags"}
SECRET_PATTERN = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-(?:proj-)?[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16})\b"
)


class WikiError(Exception):
    code = "invalid_request"


class Conflict(WikiError):
    code = "revision_conflict"


class Missing(WikiError):
    code = "not_found"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def write_json(path: Path, value, *, overwrite=False):
    """Never truncate an existing backup/plan by default."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(dumps(value) + "\n")
        return
    fd, temporary = tempfile.mkstemp(prefix=".agentwiki-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(dumps(value) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise WikiError("Invalid UTF-8 JSON file.") from exc


def validate(data):
    if not isinstance(data, dict) or set(data) - FIELDS:
        raise WikiError("Record must contain only kind, title, body, scope, status, source, tags.")
    result = {"scope": "global", "status": "draft", "tags": [], **data}
    for key, limit in {"title": 240, "body": 200_000, "scope": 500, "source": 2000}.items():
        value = result.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise WikiError(f"{key} must be nonempty text, at most {limit} characters.")
        result[key] = value.strip()
    if result.get("kind") not in KINDS or result["status"] not in STATES:
        raise WikiError("Unsupported record kind or status.")
    if (
        not isinstance(result["tags"], list)
        or len(result["tags"]) > 30
        or any(
            not isinstance(tag, str) or not tag.strip() or len(tag) > 80 for tag in result["tags"]
        )
    ):
        raise WikiError("tags must be a list of up to 30 short strings.")
    result["tags"] = sorted(set(tag.strip() for tag in result["tags"]))
    if SECRET_PATTERN.search(dumps(result)):
        raise WikiError(
            "Possible credential detected. Follow the instance's credential-storage rules; "
            "use secret://alias in records."
        )
    return result


def validate_actor(actor):
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
        raise WikiError("Actor must be nonempty text, at most 200 characters.")
    if SECRET_PATTERN.search(actor):
        raise WikiError("Possible credential detected in actor metadata.")


def validate_document(document):
    metadata = {"id", "revision", "created_at", "updated_at"}
    if not isinstance(document, dict) or set(document) != FIELDS | metadata:
        raise WikiError("Malformed backup record.")
    validate({key: document[key] for key in FIELDS})
    try:
        if str(uuid.UUID(document["id"])) != document["id"]:
            raise ValueError
        created = datetime.fromisoformat(document["created_at"])
        updated = datetime.fromisoformat(document["updated_at"])
        if created.tzinfo is None or updated.tzinfo is None or updated < created:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise WikiError("Backup record identity or timestamps are invalid.") from exc
    if type(document["revision"]) is not int or document["revision"] < 1:
        raise WikiError("Backup revision must be a positive integer.")


class Store:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        marker = self.root / "agentwiki.json"
        if not marker.is_file() or not (self.root / "wiki.sqlite3").is_file():
            raise Missing("Instance not initialized. Run agentwiki --instance PATH init.")
        self.config = read_json(marker)
        if self.config.get("schema") != 1:
            raise WikiError("Unsupported instance schema; use a compatible AgentWiki version.")

    @classmethod
    def initialize(cls, root, name="My Wiki"):
        root = Path(root).expanduser().resolve()
        if root.exists() and any(root.iterdir()):
            raise Conflict(
                "Initialize requires a new or empty directory; existing content is safe."
            )
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        connection = sqlite3.connect(root / "wiki.sqlite3")
        try:
            connection.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE entries (id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
                    document TEXT NOT NULL);
                CREATE TABLE history (entry_id TEXT NOT NULL REFERENCES entries(id),
                    revision INTEGER NOT NULL, document TEXT NOT NULL,
                    actor TEXT NOT NULL, at TEXT NOT NULL,
                    PRIMARY KEY(entry_id, revision));
                CREATE TABLE secrets (alias TEXT PRIMARY KEY, provider TEXT NOT NULL,
                    locator TEXT NOT NULL, description TEXT NOT NULL);
                CREATE TABLE imports (fingerprint TEXT PRIMARY KEY, imported_at TEXT NOT NULL,
                    entry_ids TEXT NOT NULL);
                PRAGMA user_version=1;
            """)
        finally:
            connection.close()
        write_json(root / "agentwiki.json", {"schema": 1, "id": str(uuid.uuid4()), "name": name})
        return cls(root)

    @contextmanager
    def connection(self, *, write=False):
        connection = sqlite3.connect(self.root / "wiki.sqlite3", timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise WikiError("Unsupported database schema.")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _insert(self, connection, data, actor, entry_id=None):
        data = validate(data)
        validate_actor(actor)
        timestamp = now()
        document = {
            **data,
            "id": entry_id or str(uuid.uuid4()),
            "revision": 1,
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        connection.execute(
            "INSERT INTO entries VALUES (?,?,?)", (document["id"], 1, dumps(document))
        )
        connection.execute(
            "INSERT INTO history VALUES (?,?,?,?,?)",
            (document["id"], 1, dumps(document), actor, timestamp),
        )
        return document

    def create(self, data, actor="user"):
        with self.connection(write=True) as connection:
            return self._insert(connection, data, actor)

    def get(self, entry_id):
        with self.connection() as connection:
            row = connection.execute(
                "SELECT document FROM entries WHERE id=?", (entry_id,)
            ).fetchone()
        if row is None:
            raise Missing("Record not found.")
        return json.loads(row[0])

    def update(self, entry_id, changes, expected_revision, actor="user"):
        validate_actor(actor)
        if type(expected_revision) is not int or expected_revision < 1:
            raise WikiError("An integer expected revision is required for every update.")
        if not isinstance(changes, dict) or not changes or set(changes) - FIELDS:
            raise WikiError("Update must contain editable fields only.")
        with self.connection(write=True) as connection:
            row = connection.execute(
                "SELECT document FROM entries WHERE id=?", (entry_id,)
            ).fetchone()
            if row is None:
                raise Missing("Record not found.")
            old = json.loads(row[0])
            if old["revision"] != expected_revision:
                raise Conflict(
                    f"Record is now revision {old['revision']}; read it again before editing."
                )
            data = validate({**{key: old[key] for key in FIELDS}, **changes})
            document = {**old, **data, "revision": expected_revision + 1, "updated_at": now()}
            connection.execute(
                "UPDATE entries SET revision=?,document=? WHERE id=?",
                (document["revision"], dumps(document), entry_id),
            )
            connection.execute(
                "INSERT INTO history VALUES (?,?,?,?,?)",
                (entry_id, document["revision"], dumps(document), actor, document["updated_at"]),
            )
            return document

    def search(self, query="", *, kind=None, scope=None, status="active", limit=100):
        if status not in (*STATES, "all") or (kind is not None and kind not in KINDS):
            raise WikiError("Invalid filter.")
        if limit is not None and (type(limit) is not int or not 1 <= limit <= 1000):
            raise WikiError("limit must be between 1 and 1000.")
        with self.connection() as connection:
            rows = connection.execute("SELECT document FROM entries ORDER BY rowid DESC").fetchall()
        terms = query.casefold().split()
        result = []
        for row in rows:
            doc = json.loads(row[0])
            if kind and doc["kind"] != kind or status != "all" and doc["status"] != status:
                continue
            if scope and doc["scope"] not in ("global", scope):
                continue
            haystack = "\n".join([doc["title"], doc["body"], *doc["tags"]]).casefold()
            if all(term in haystack for term in terms):
                result.append(doc)
        return result[:limit]

    def history(self, entry_id):
        self.get(entry_id)
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM history WHERE entry_id=? ORDER BY revision DESC", (entry_id,)
            ).fetchall()
        return [{**dict(row), "document": json.loads(row["document"])} for row in rows]

    def status(self):
        with self.connection() as connection:
            records = [
                json.loads(row[0]) for row in connection.execute("SELECT document FROM entries")
            ]
            integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
            secrets = connection.execute("SELECT count(*) FROM secrets").fetchone()[0]
        return {
            **self.config,
            "path": str(self.root),
            "integrity": integrity,
            "records": len(records),
            "states": {s: sum(x["status"] == s for x in records) for s in STATES},
            "credential_refs": secrets,
        }

    def snapshot(self):
        with self.connection() as connection:
            return {
                "format": "agentwiki-backup",
                "version": 1,
                "created_at": now(),
                "instance": self.config,
                "entries": [
                    json.loads(r[0]) for r in connection.execute("SELECT document FROM entries")
                ],
                "history": [
                    {**dict(r), "document": json.loads(r["document"])}
                    for r in connection.execute("SELECT * FROM history ORDER BY revision")
                ],
                "secrets": [dict(r) for r in connection.execute("SELECT * FROM secrets")],
                "imports": [dict(r) for r in connection.execute("SELECT * FROM imports")],
                "notice": "Private data. Credential values are NOT included. Keep this file private.",
            }

    def restore(self, snapshot):
        if (
            not isinstance(snapshot, dict)
            or snapshot.get("format") != "agentwiki-backup"
            or snapshot.get("version") != 1
        ):
            raise WikiError("Unsupported backup format.")
        # Validate the entire chain before changing any data.
        entries = snapshot.get("entries", [])
        history = snapshot.get("history", [])
        if any(
            not isinstance(snapshot.get(key), list)
            for key in ("entries", "history", "secrets", "imports")
        ):
            raise WikiError("Malformed backup.")
        for h in history:
            if not isinstance(h, dict) or set(h) != {
                "entry_id",
                "revision",
                "document",
                "actor",
                "at",
            }:
                raise WikiError("Malformed backup history.")
            validate_document(h["document"])
            validate_actor(h["actor"])
            if (
                h["entry_id"] != h["document"]["id"]
                or type(h["revision"]) is not int
                or h["revision"] != h["document"]["revision"]
                or h["at"] != h["document"]["updated_at"]
            ):
                raise WikiError("Backup revision identity mismatch.")
        ids = set()
        for entry in entries:
            validate_document(entry)
            if entry["id"] in ids:
                raise WikiError("Duplicate entry in backup.")
            ids.add(entry["id"])
            chain = sorted(
                (h for h in history if h["entry_id"] == entry["id"]), key=lambda h: h["revision"]
            )
            if (
                len(chain) != entry["revision"]
                or any(h["revision"] != index for index, h in enumerate(chain, 1))
                or chain[-1]["document"] != entry
            ):
                raise WikiError("Backup revision history is incomplete.")
            for h in chain:
                if h["document"]["created_at"] != entry["created_at"]:
                    raise WikiError("Backup creation timestamp changed across revisions.")
        if any(h["entry_id"] not in ids for h in history):
            raise WikiError("Orphaned backup revision.")
        from .secrets import validate_reference

        aliases = set()
        for ref in snapshot["secrets"]:
            validate_reference(ref)
            if ref["alias"] in aliases:
                raise WikiError("Duplicate credential alias in backup.")
            aliases.add(ref["alias"])
        for item in snapshot["imports"]:
            if not isinstance(item, dict) or set(item) != {
                "fingerprint",
                "imported_at",
                "entry_ids",
            }:
                raise WikiError("Malformed import history.")
            try:
                imported_ids = json.loads(item["entry_ids"])
                if (
                    not isinstance(imported_ids, list)
                    or any(x not in ids for x in imported_ids)
                    or not re.fullmatch(r"[a-f0-9]{64}", item["fingerprint"])
                    or datetime.fromisoformat(item["imported_at"]).tzinfo is None
                ):
                    raise ValueError
            except (ValueError, TypeError) as exc:
                raise WikiError("Malformed import history.") from exc
        with self.connection(write=True) as connection:
            if any(
                connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("entries", "secrets", "imports")
            ):
                raise Conflict(
                    "Restore requires an empty instance; it never overwrites existing records."
                )
            for entry in entries:
                connection.execute(
                    "INSERT INTO entries VALUES (?,?,?)",
                    (entry["id"], entry["revision"], dumps(entry)),
                )
            for h in history:
                connection.execute(
                    "INSERT INTO history VALUES (?,?,?,?,?)",
                    (h["entry_id"], h["revision"], dumps(h["document"]), h["actor"], h["at"]),
                )
            for ref in snapshot.get("secrets", []):
                connection.execute(
                    "INSERT INTO secrets VALUES (?,?,?,?)",
                    tuple(ref[key] for key in ("alias", "provider", "locator", "description")),
                )
            for item in snapshot.get("imports", []):
                connection.execute(
                    "INSERT INTO imports VALUES (?,?,?)",
                    (item["fingerprint"], item["imported_at"], item["entry_ids"]),
                )
        return {"restored": len(entries), "credential_values_restored": False}

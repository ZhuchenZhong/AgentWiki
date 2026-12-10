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
OPTIONAL_FIELDS = {"loading", "source_summary"}
EDITABLE_FIELDS = FIELDS | OPTIONAL_FIELDS
CONTEXT_KINDS = ("rule", "preference", "workflow")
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


class ContextBudgetExceeded(WikiError):
    code = "context_budget_exceeded"

    def __init__(self, scope, budget, required, count):
        super().__init__(
            "The complete context exceeds --budget; no records were returned. "
            "Run context without --budget. Use --output for tools with output limits."
        )
        self.details = {
            "complete": False, "scope": scope, "budget": budget,
            "required_characters": required, "record_count": count,
        }


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def write_json(path: Path, value, *, overwrite=False, private=False):
    """Never truncate an existing backup/plan by default."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if private else 0o666)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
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


def validate_loading(value):
    if not isinstance(value, dict):
        raise WikiError("loading must be an object.")
    if value == {"mode": "always"}:
        return value.copy()
    if set(value) != {"mode", "when", "summary", "topics"} or value["mode"] != "on_demand":
        raise WikiError("on_demand loading requires mode, when, summary and topics.")
    for field in ("when", "summary"):
        if not isinstance(value[field], str) or not value[field].strip() or len(value[field]) > 1000:
            raise WikiError(f"loading.{field} must be nonempty text, at most 1000 characters.")
    topics = value["topics"]
    if not isinstance(topics, list) or not 1 <= len(topics) <= 16 or any(
        not isinstance(topic, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", topic)
        for topic in topics
    ):
        raise WikiError("loading.topics needs 1-16 lowercase topic names, at most 64 characters each.")
    return {**value, "topics": sorted(set(topics))}


def validate(data):
    if not isinstance(data, dict) or set(data) - EDITABLE_FIELDS:
        raise WikiError("Unknown record field. See the record and loading reference.")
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
    for key in OPTIONAL_FIELDS:
        if result.get(key) is None:
            result.pop(key, None)
    if "loading" in result:
        if result["kind"] not in CONTEXT_KINDS:
            raise WikiError("loading applies only to rules, preferences and workflows; clear it first.")
        result["loading"] = validate_loading(result["loading"])
    if "source_summary" in result:
        value = result["source_summary"]
        if not isinstance(value, str) or not value.strip() or len(value) > 240:
            raise WikiError("source_summary must be nonempty text, at most 240 characters.")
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
    if (not isinstance(document, dict) or not (FIELDS | metadata) <= set(document)
            or set(document) - (EDITABLE_FIELDS | metadata)):
        raise WikiError("Malformed backup record.")
    if any(document[key] is None for key in OPTIONAL_FIELDS & document.keys()):
        raise WikiError("Malformed optional record metadata.")
    validate({key: document[key] for key in EDITABLE_FIELDS if key in document})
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
            if connection.execute("PRAGMA user_version").fetchone()[0] not in (1, 2):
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
        if OPTIONAL_FIELDS & data.keys():
            connection.execute("PRAGMA user_version=2")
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

    def get(self, entry_id, *, revision=None):
        if revision is not None and (type(revision) is not int or revision < 1):
            raise WikiError("Revision must be a positive integer.")
        with self.connection() as connection:
            if revision is None:
                row = connection.execute(
                    "SELECT document FROM entries WHERE id=?", (entry_id,)
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT document FROM history WHERE entry_id=? AND revision=?",
                    (entry_id, revision),
                ).fetchone()
        if row is None:
            raise Missing("Record not found.")
        return json.loads(row[0])

    def update(self, entry_id, changes, expected_revision, actor="user"):
        validate_actor(actor)
        if type(expected_revision) is not int or expected_revision < 1:
            raise WikiError("An integer expected revision is required for every update.")
        if not isinstance(changes, dict) or not changes or set(changes) - EDITABLE_FIELDS:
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
            data = validate({**{key: old[key] for key in EDITABLE_FIELDS if key in old}, **changes})
            if OPTIONAL_FIELDS & data.keys():
                connection.execute("PRAGMA user_version=2")
            document = {**old, **data, "revision": expected_revision + 1, "updated_at": now()}
            for key in OPTIONAL_FIELDS - data.keys():
                document.pop(key, None)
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

    def context(self, scope="global", *, topics=(), include=(), all_modules=False,
                expected_snapshot=None, budget=None):
        """Read a coherent rule catalog and all mandatory or explicitly selected bodies."""
        from .context import build_context

        return build_context(self, scope, topics=topics, include=include, all_modules=all_modules,
                             expected_snapshot=expected_snapshot, budget=budget)

    def status(self):
        with self.connection() as connection:
            records = [
                json.loads(row[0]) for row in connection.execute("SELECT document FROM entries")
            ]
            integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
            secrets = connection.execute("SELECT count(*) FROM secrets").fetchone()[0]
            database_schema = connection.execute("PRAGMA user_version").fetchone()[0]
        return {
            **self.config,
            "path": str(self.root),
            "integrity": integrity,
            "records": len(records),
            "states": {s: sum(x["status"] == s for x in records) for s in STATES},
            "credential_refs": secrets,
            "database_schema": database_schema,
        }

    def snapshot(self):
        with self.connection() as connection:
            return {
                "format": "agentwiki-backup",
                "version": connection.execute("PRAGMA user_version").fetchone()[0],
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
            or type(snapshot.get("version")) is not int or snapshot["version"] not in (1, 2)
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
        if snapshot["version"] == 1 and any(
            OPTIONAL_FIELDS & doc.keys() for doc in [*entries, *(h["document"] for h in history)]
        ):
            raise WikiError("Loading metadata requires backup format 2.")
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
            if snapshot["version"] == 2:
                connection.execute("PRAGMA user_version=2")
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

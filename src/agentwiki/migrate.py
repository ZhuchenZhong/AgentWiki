"""Reviewable Markdown migration. No credential-directory traversal or automatic promotion."""

import hashlib
import json
import os
import stat
from pathlib import Path

from .core import Conflict, WikiError, dumps, now, validate

EXCLUDED = {
    ".git",
    ".local",
    ".venv",
    "node_modules",
    "credentials",
    "secrets",
    "dashboard",
    "__pycache__",
}


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scan(root):
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise WikiError("Legacy Wiki directory not found.")
    items = []
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d.lower() not in EXCLUDED and not d.startswith(".") and not linked(Path(base) / d)
        )
        for name in sorted(files):
            path = Path(base) / name
            if (
                path.suffix.lower() != ".md"
                or name.startswith(".")
                or linked(path)
                or name.lower().startswith(("changelog", "license"))
            ):
                continue
            if path.stat().st_size > 1_000_000:
                continue
            raw = path.read_bytes()
            try:
                body = raw.decode("utf-8-sig")
            except UnicodeError:
                continue
            relative = path.relative_to(root).as_posix()
            first = relative.split("/")[0].lower()
            kind = {"profile": "profile", "services": "service", "workflows": "workflow"}.get(
                first, "rule"
            )
            title = next(
                (line.lstrip("# ").strip() for line in body.splitlines() if line.startswith("# ")),
                path.stem,
            )
            items.append(
                {
                    "path": relative,
                    "sha256": digest(raw),
                    "decision": "pending",
                    "records": [
                        {
                            "kind": kind,
                            "title": title[:240],
                            "body": body,
                            "scope": "global",
                            "status": "draft",
                            "tags": [],
                            "source": f"Legacy Wiki: {relative}; imported content requires review.",
                        }
                    ],
                }
            )
    return {
        "format": "agentwiki-migration",
        "version": 1,
        "root": str(root),
        "created_at": now(),
        "instructions": "Private review file. Set each decision to import or skip. Rewrite/split records; "
        "all imported records stay draft. Credentials are excluded and handled separately.",
        "items": items,
    }


def apply(store, plan, *, dry_run=True):
    if (
        not isinstance(plan, dict)
        or plan.get("format") != "agentwiki-migration"
        or plan.get("version") != 1
    ):
        raise WikiError("Unsupported migration plan.")
    root = Path(plan["root"]).resolve()
    records = []
    seen = set()
    for item in plan["items"]:
        relative = Path(item["path"])
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or any(x.lower() in EXCLUDED for x in relative.parts)
        ):
            raise WikiError("Migration contains a disallowed source path.")
        path = root / relative
        if not path.resolve().is_relative_to(root) or any(
            linked(p) for p in [path, *path.parents] if p != root and p.is_relative_to(root)
        ):
            raise WikiError("Migration sources must be ordinary files inside the source Wiki.")
        if item["path"] in seen:
            raise WikiError("Duplicate source in migration plan.")
        seen.add(item["path"])
        if item["decision"] == "pending":
            raise WikiError("Review every source: set its decision to import or skip.")
        if item["decision"] not in ("import", "skip"):
            raise WikiError("Unknown migration decision.")
        if item["decision"] == "skip":
            continue
        if not path.is_file() or digest(path.read_bytes()) != item["sha256"]:
            raise Conflict("Legacy source changed after scanning. Regenerate and review the plan.")
        if not isinstance(item["records"], list) or not item["records"]:
            raise WikiError("Each imported source needs at least one record.")
        for record in item["records"]:
            data = validate({**record, "status": "draft"})
            data["source"] = data["source"] + f"\nLegacy: {item['path']} @ sha256:{item['sha256']}"
            records.append(validate(data))
    fingerprint = digest(dumps(plan).encode("utf-8"))
    with store.connection(write=not dry_run) as connection:
        previous = connection.execute(
            "SELECT entry_ids FROM imports WHERE fingerprint=?", (fingerprint,)
        ).fetchone()
        if previous:
            return {"already_imported": True, "ids": json.loads(previous[0]), "created": 0}
        if dry_run:
            return {
                "dry_run": True,
                "sources": len(seen),
                "would_create": len(records),
                "status": "draft",
            }
        ids = [store._insert(connection, data, "migration")["id"] for data in records]
        connection.execute("INSERT INTO imports VALUES (?,?,?)", (fingerprint, now(), dumps(ids)))
    return {"created": len(ids), "ids": ids, "status": "draft"}

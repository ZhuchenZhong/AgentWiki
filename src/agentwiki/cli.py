"""JSON-first commands: explicit writes, actionable failures, no hidden daemon."""

import argparse
import getpass
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__, migrate, register, secrets, workspace
from .core import KINDS, STATES, Conflict, Store, WikiError, dumps, read_json, write_json
from .context import read_context_page, save_context


def parser():
    root = argparse.ArgumentParser(
        prog="agentwiki", description="Shared personal knowledge for agents."
    )
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument(
        "--instance",
        default=os.environ.get("AGENTWIKI_HOME", str(Path.home() / ".agentwiki")),
        help="Private instance directory (or AGENTWIKI_HOME).",
    )
    sub = root.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create an empty private instance.")
    init.add_argument("--name", default="My Wiki")
    sub.add_parser("status", help="Inspect instance and database integrity.")
    search = sub.add_parser("search", help="Find records; active only by default.")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--kind", choices=KINDS)
    search.add_argument("--scope")
    search.add_argument("--status", choices=(*STATES, "all"), default="active")
    search.add_argument("--limit", type=int, default=100)
    context = sub.add_parser("context", help="Read mandatory rules and the complete applicable catalog.")
    context.add_argument("--scope", default="global")
    context.add_argument("--topic", action="append", default=[], help="Expand a catalog topic; repeatable.")
    context.add_argument("--include", action="append", default=[], help="Expand a catalog ID; repeatable.")
    context.add_argument("--all", action="store_true", help="Expand every applicable catalog entry.")
    context.add_argument("--expect-snapshot", help="Refuse expansion if the catalog or content changed.")
    context.add_argument(
        "--budget", type=int,
        help="Optional full JSON character limit (minimum 100); fail rather than omit records.",
    )
    context.add_argument(
        "--output", type=Path,
        help="Save the complete UTF-8 JSON to a new private file; stdout reports file metadata.",
    )
    page = sub.add_parser("context-page", help="Read a verified saved context in bounded character ranges.")
    page.add_argument("file", type=Path)
    page.add_argument("--sha256", required=True, help="Fingerprint from the context file receipt.")
    page.add_argument("--offset", type=int, default=0, help="Zero-based Unicode character offset.")
    page.add_argument("--length", type=int, default=4000, help="Characters per page, 1-16000.")
    read = sub.add_parser("read")
    read.add_argument("id")
    read.add_argument("--revision", type=int, help="Read this exact historical revision.")
    history = sub.add_parser("history")
    history.add_argument("id")
    create = sub.add_parser("create")
    create.add_argument("--file", required=True, help="Private JSON record file; - reads stdin.")
    create.add_argument("--actor", default="user")
    update = sub.add_parser("update")
    update.add_argument("id")
    update.add_argument("--file", required=True)
    update.add_argument("--expect", type=int, required=True)
    update.add_argument("--actor", default="user")
    backup = sub.add_parser(
        "backup", help="Write a consistent JSON snapshot. Contains private data."
    )
    backup.add_argument("output")
    restore = sub.add_parser("restore", help="Restore records/history into an empty instance only.")
    restore.add_argument("file")
    export = sub.add_parser(
        "export", help="Export readable Markdown; use backup for full fidelity."
    )
    export.add_argument("directory")
    workspace_commands = sub.add_parser(
        "workspace", help="Open, inspect or stop the local workspace."
    ).add_subparsers(dest="workspace_command", required=True)
    opening = workspace_commands.add_parser("open")
    opening.add_argument("--no-browser", action="store_true")
    workspace_commands.add_parser("status")
    workspace_commands.add_parser("stop")
    migration = sub.add_parser("migrate").add_subparsers(dest="migration", required=True)
    scan = migration.add_parser(
        "scan", help="Extract a private review plan; never reads credential folders."
    )
    scan.add_argument("root")
    scan.add_argument("--output", required=True)
    apply = migration.add_parser("apply", help="Validate reviewed plan; preview unless --apply.")
    apply.add_argument("plan")
    apply.add_argument("--apply", action="store_true")
    reg = sub.add_parser("register").add_subparsers(dest="registration", required=True)
    for name in ("plan", "apply", "status", "rollback"):
        command = reg.add_parser(name)
        command.add_argument("client", choices=register.CLIENTS)
        command.add_argument("--agent-home", help="Override the client's user directory.")
        if name in ("plan", "apply"):
            command.add_argument(
                "--legacy-block", help="File containing the exact old instruction block to replace."
            )
            command.add_argument("--replace-skill", action="store_true")
        if name == "rollback":
            command.add_argument("id")
    secret = sub.add_parser("secret").add_subparsers(dest="secret_command", required=True)
    secret.add_parser("list", help="List references, never secret values.")
    setter = secret.add_parser("set", help="Prompt privately and save to the OS keyring.")
    setter.add_argument("alias")
    setter.add_argument("--description", default="")
    ref = secret.add_parser("ref", help="Register an existing env/file/native credential location.")
    ref.add_argument("alias")
    ref.add_argument("--provider", choices=("env", "file", "native"), required=True)
    ref.add_argument("--locator", required=True)
    ref.add_argument("--description", default="")
    check = secret.add_parser("check", help="Check one reference without printing the value.")
    check.add_argument("alias")
    run = secret.add_parser("run", help="Inject one credential into a trusted child process.")
    run.add_argument("alias")
    run.add_argument("--env", required=True)
    run.add_argument("program", nargs="+")
    serve = sub.add_parser("serve", help="Open the local-only management workspace.")
    serve.add_argument(
        "--port", type=int, help="Explicit port; otherwise try 47831 then a free port."
    )
    serve.add_argument("--no-browser", action="store_true")
    serve.add_argument("--managed", action="store_true", help=argparse.SUPPRESS)
    return root


def payload(path):
    if path != "-":
        return read_json(path)
    try:
        return json.load(sys.stdin)
    except ValueError as exc:
        raise WikiError("stdin must contain JSON.") from exc


def execute(args):
    if args.command == "context-page":
        return read_context_page(args.file, args.sha256, offset=args.offset, length=args.length)
    if args.command == "init":
        return Store.initialize(args.instance, args.name).status()
    if args.command == "migrate" and args.migration == "scan":
        plan = migrate.scan(args.root)
        write_json(Path(args.output), plan)
        return {
            "plan": str(Path(args.output).resolve()),
            "sources": len(plan["items"]),
            "notice": "Private draft plan created. Review/split/rewrite each source before applying.",
        }
    if args.command == "register" and args.registration in ("status", "rollback"):
        if args.registration == "status":
            return register.inspect(args.client, args.agent_home, args.instance)
        return register.rollback(args.client, args.id, args.agent_home)
    store = Store(args.instance)
    if args.command == "status":
        return store.status()
    if args.command == "workspace":
        if args.workspace_command == "open":
            return workspace.open_workspace(store, open_browser=not args.no_browser)
        if args.workspace_command == "stop":
            return workspace.stop(store)
        return workspace.status(store)
    if args.command == "search":
        records = store.search(
            args.query, kind=args.kind, scope=args.scope, status=args.status, limit=args.limit
        )
        return {"records": records, "count": len(records), "limit": args.limit}
    if args.command == "context":
        context = store.context(args.scope, topics=args.topic, include=args.include,
                                all_modules=args.all, expected_snapshot=args.expect_snapshot,
                                budget=args.budget)
        if args.output is not None:
            return save_context(args.output, context)
        return context
    if args.command == "read":
        return store.get(args.id, revision=args.revision)
    if args.command == "history":
        return store.history(args.id)
    if args.command == "create":
        return store.create(payload(args.file), args.actor)
    if args.command == "update":
        return store.update(args.id, payload(args.file), args.expect, args.actor)
    if args.command == "backup":
        write_json(Path(args.output), store.snapshot())
        return {"backup": str(Path(args.output).resolve()), "credential_values_included": False}
    if args.command == "restore":
        return store.restore(read_json(args.file))
    if args.command == "export":
        directory = Path(args.directory)
        directory.mkdir(parents=True, exist_ok=False)
        snapshot = store.snapshot()
        for doc in snapshot["entries"]:
            meta = {key: value for key, value in doc.items() if key != "body"}
            (directory / f"{doc['id']}.md").write_text(
                f"# {doc['title']}\n\n```json\n{dumps(meta)}\n```\n\n{doc['body']}\n",
                encoding="utf-8",
            )
        return {"exported": len(snapshot["entries"]), "directory": str(directory.resolve())}
    if args.command == "migrate":
        return migrate.apply(store, read_json(args.plan), dry_run=not args.apply)
    if args.command == "register":
        operation = register.plan if args.registration == "plan" else register.apply
        return operation(store, args.client, args.agent_home, args.legacy_block, args.replace_skill)
    if args.command == "secret":
        if args.secret_command == "list":
            return secrets.references(store)
        if args.secret_command == "set":
            if not sys.stdin.isatty():
                raise WikiError(
                    "Use an interactive terminal for secret set; values must not be passed as arguments."
                )
            value = getpass.getpass("Credential (hidden): ")
            return secrets.set_secret(store, args.alias, value, args.description)
        if args.secret_command == "ref":
            return secrets.add_reference(
                store, args.alias, args.provider, args.locator, args.description
            )
        if args.secret_command == "check":
            ref = secrets.reference(store, args.alias)
            if ref["provider"] == "native":
                return {
                    "alias": args.alias,
                    "available": None,
                    "notice": "Verify through the native tool.",
                }
            secrets.resolve(store, args.alias)
            return {"alias": args.alias, "available": True}
        return secrets.run(store, args.alias, args.env, args.program)
    if args.command == "serve":
        from .server import serve

        serve(store, args.port, not args.no_browser, managed=args.managed)
        return None
    raise WikiError("Unknown command.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", newline="\n")
    args = parser().parse_args(argv)
    try:
        result = execute(args)
        if args.command == "secret" and args.secret_command == "run":
            return result
        if result is not None:
            print(dumps({"ok": True, "data": result}))
        return 0
    except WikiError as exc:
        error = {"code": exc.code, "message": str(exc)}
        if hasattr(exc, "details"):
            error["details"] = exc.details
        print(
            dumps({"ok": False, "error": error}), file=sys.stderr
        )
        return 3 if isinstance(exc, Conflict) else 2
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        # No exception repr or traceback: malformed input may contain private values.
        print(
            dumps(
                {
                    "ok": False,
                    "error": {
                        "code": "operation_failed",
                        "message": f"Operation failed ({type(exc).__name__}). Check input, path and permissions.",
                    },
                }
            ),
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        return 130

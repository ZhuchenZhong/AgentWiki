"""Protect the operations that can lose data, overwrite client settings or expose credentials."""

import copy
import json
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection

import pytest

from agentwiki import __version__, migrate, register, secrets, server as server_module, workspace
from agentwiki.cli import main
from agentwiki.core import Conflict, Store, WikiError
from agentwiki.server import WorkspaceServer


def record(**changes):
    return {
        "kind": "preference",
        "title": "回答风格",
        "body": "先给出结论，再解释原因。",
        "scope": "global",
        "status": "active",
        "source": "Synthetic test user",
        "tags": [],
        **changes,
    }


@pytest.fixture
def store(tmp_path):
    return Store.initialize(tmp_path / "instance")


def test_empty_install_and_no_clobber(tmp_path, store):
    assert store.status()["records"] == 0
    assert store.search() == []
    with pytest.raises(Conflict):
        Store.initialize(store.root)
    assert store.status()["integrity"] == "ok"


def test_concurrent_updates_do_not_lose_data(store):
    entry = store.create(record())
    gate = threading.Barrier(2)

    def edit(text):
        gate.wait()
        try:
            return store.update(entry["id"], {"body": text}, 1)
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(edit, ["First correction", "Second correction"]))
    assert outcomes.count("conflict") == 1
    assert [h["revision"] for h in store.history(entry["id"])] == [2, 1]
    assert store.history(entry["id"])[1]["document"]["body"] == entry["body"]


def test_scope_draft_archive_and_unicode_search(store):
    global_entry = store.create(record())
    store.create(record(title="项目偏好", scope="project:demo"))
    draft = store.create(record(status="draft"))
    assert len(store.search("结论", scope="project:other")) == 1
    assert len(store.search("结论", scope="project:demo")) == 2
    assert len(store.search(status="all")) == 3
    store.update(global_entry["id"], {"status": "archived"}, 1)
    assert store.search(scope="global") == []
    assert store.get(draft["id"])["status"] == "draft"


def test_backup_restore_preserves_history_not_secret_values(tmp_path, store, monkeypatch):
    monkeypatch.setenv("WIKI_TEST_SECRET", "synthetic-private-value")
    secrets.add_reference(store, "demo", "env", "WIKI_TEST_SECRET")
    entry = store.create(record())
    store.update(entry["id"], {"body": "A corrected preference"}, 1)
    snapshot = store.snapshot()
    assert "synthetic-private-value" not in json.dumps(snapshot)
    restored = Store.initialize(tmp_path / "restored")
    restored.restore(snapshot)
    assert restored.get(entry["id"]) == store.get(entry["id"])
    assert restored.history(entry["id"]) == store.history(entry["id"])
    assert secrets.references(restored) == secrets.references(store)
    with pytest.raises(Conflict):
        restored.restore(snapshot)
    invalid = copy.deepcopy(snapshot)
    invalid["history"].pop()
    empty = Store.initialize(tmp_path / "empty")
    with pytest.raises(WikiError):
        empty.restore(invalid)
    assert empty.status()["records"] == 0


def test_credential_values_never_enter_records(store, monkeypatch):
    with pytest.raises(WikiError, match="Possible credential") as error:
        store.create(record(body="-----BEGIN PRIVATE KEY-----"))
    assert "secret set" not in str(error.value)
    secrets.add_reference(store, "example", "env", "WIKI_TEST_SECRET")
    monkeypatch.setenv("WIKI_TEST_SECRET", "synthetic-private-value")
    assert secrets.resolve(store, "example") == "synthetic-private-value"
    assert store.search("synthetic-private-value", status="all") == []
    with pytest.raises(Conflict):
        secrets.add_reference(store, "example", "env", "OTHER")


@pytest.mark.parametrize("damage", ["path", "zero", "unknown", "actor"])
def test_restore_rejects_unsafe_metadata_atomically(tmp_path, store, damage):
    store.create(record())
    snapshot = store.snapshot()
    if damage == "path":
        snapshot["entries"][0]["id"] = "../escape"
        snapshot["history"][0]["entry_id"] = "../escape"
        snapshot["history"][0]["document"]["id"] = "../escape"
    elif damage == "zero":
        snapshot["entries"][0]["revision"] = 0
        snapshot["history"] = []
    elif damage == "unknown":
        snapshot["entries"][0]["unvalidated_data"] = "hidden"
    else:
        snapshot["history"][0]["actor"] = "-----BEGIN PRIVATE KEY-----"
    empty = Store.initialize(tmp_path / "empty")
    with pytest.raises(WikiError):
        empty.restore(snapshot)
    assert empty.status()["records"] == 0


def test_reference_rejects_secret_metadata(store):
    with pytest.raises(WikiError, match="reference metadata"):
        secrets.add_reference(store, "test", "native", "-----BEGIN PRIVATE KEY-----")


def test_keyring_write_and_references_are_separate(store, monkeypatch):
    passwords = {}

    class Vault:
        def set_password(self, service, alias, value):
            passwords[(service, alias)] = value

        def get_password(self, service, alias):
            return passwords.get((service, alias))

    monkeypatch.setattr(secrets, "vault", lambda: Vault())
    secrets.set_secret(store, "test-key", "synthetic-vault-value")
    assert secrets.resolve(store, "test-key") == "synthetic-vault-value"
    assert "synthetic-vault-value" not in json.dumps(store.snapshot())


def test_migration_review_drift_idempotency_and_excluded_credentials(tmp_path, store):
    old = tmp_path / "legacy"
    (old / "profile").mkdir(parents=True)
    (old / ".local" / "credentials").mkdir(parents=True)
    (old / ".local" / "credentials" / "secret.md").write_text("NEVER_IMPORT", encoding="utf-8")
    source = old / "profile" / "README.md"
    source.write_text("# Example profile\nSynthetic data only", encoding="utf-8")
    plan = migrate.scan(old)
    assert len(plan["items"]) == 1
    assert "NEVER_IMPORT" not in json.dumps(plan)
    with pytest.raises(WikiError, match="Review every"):
        migrate.apply(store, plan, dry_run=False)
    plan["items"][0]["decision"] = "import"
    plan["items"][0]["records"] = [record(status="active")]
    assert migrate.apply(store, plan)["would_create"] == 1
    assert store.status()["records"] == 0
    source.write_text("changed", encoding="utf-8")
    with pytest.raises(Conflict):
        migrate.apply(store, plan, dry_run=False)
    assert store.status()["records"] == 0
    source.write_text("# Example profile\nSynthetic data only", encoding="utf-8")
    result = migrate.apply(store, plan, dry_run=False)
    assert store.get(result["ids"][0])["status"] == "draft"
    assert migrate.apply(store, plan, dry_run=False)["already_imported"]


def test_migration_rejects_escape(tmp_path, store):
    old = tmp_path / "legacy"
    old.mkdir()
    (old / "entry.md").write_text("Safe", encoding="utf-8")
    plan = migrate.scan(old)
    plan["items"][0].update(path="../outside.md", decision="import")
    with pytest.raises(WikiError):
        migrate.apply(store, plan, dry_run=False)


@pytest.mark.parametrize("client", ["codex", "copilot"])
def test_registration_preview_install_and_exact_rollback(tmp_path, store, client):
    home = tmp_path / client
    home.mkdir()
    instructions = home / register.CLIENTS[client][2]
    original = b"\xef\xbb\xbfKeep unrelated instructions.\r\n"
    instructions.write_bytes(original)
    preview = register.plan(store, client, home)
    assert "Keep unrelated instructions." in preview["after"]
    assert "Before starting project work" in preview["after"]
    assert "context --scope PROJECT_SCOPE" in preview["after"]
    assert "Before starting project work" in preview["files"]["SKILL.md"]
    assert "--expect-snapshot" in preview["after"]
    assert "Review every on-demand" in preview["files"]["SKILL.md"]
    assert "context-page" in preview["files"]["references/context.md"]
    assert instructions.read_bytes() == original
    assert not (home / "skills").exists()
    installed = register.apply(store, client, home)
    assert register.inspect(client, home)["managed_instructions"]
    assert register.inspect(client, home, store.root)["matches_instance"]
    assert not register.inspect(client, home, tmp_path / "other")["matches_instance"]
    assert (home / "skills" / "agentwiki" / "references" / "writeback.md").is_file()
    register.rollback(client, installed["rollback_id"], home)
    assert instructions.read_bytes() == original
    assert not (home / "skills" / "agentwiki").exists()


@pytest.mark.parametrize("client", ["codex", "copilot"])
def test_reregistration_uses_instance_rules_without_copying_private_content(tmp_path, store, client):
    home = tmp_path / client
    home.mkdir()
    instructions = home / register.CLIENTS[client][2]
    instructions.write_text("Keep unrelated instructions.\n", encoding="utf-8")
    config = home / "settings.json"
    config.write_bytes(b'{"unrelated":true}\n')
    store.create(
        record(kind="rule", title="Credential storage", body="PRIVATE_POLICY_SENTINEL: use files.")
    )
    before = store.snapshot()
    register.apply(store, client, home)
    skill = home / "skills" / "agentwiki"
    old_instructions = (
        "Keep unrelated instructions.\n\n"
        f"{register.START}\nRead the agentwiki Skill when relevant.\n{register.END}\n"
    ).encode("utf-8")
    instructions.write_bytes(old_instructions)
    old_skill = b"Legacy Skill: For a relevant task, load Wiki context.\n"
    (skill / "SKILL.md").write_bytes(old_skill)
    guide = skill / "references" / "credentials.md"
    previous = b"Legacy guidance: Backups contain references, never values.\n"
    guide.write_bytes(previous)

    preview = register.plan(store, client, home, replace_skill=True)
    assert guide.read_bytes() == previous
    assert instructions.read_bytes() == old_instructions
    assert (skill / "SKILL.md").read_bytes() == old_skill
    assert "Before starting project work" in preview["after"]
    assert "when relevant" not in preview["after"]
    assert "context --scope global" in preview["after"]
    assert "ordinary programming" in preview["files"]["SKILL.md"]
    credentials = preview["files"]["references/credentials.md"]
    assert "current credential-storage and backup rules" in credentials
    assert "do not use it when the instance requires file storage" in credentials
    assert "CLI database backups" in credentials and "complete private backup" in credentials
    assert "PRIVATE_POLICY_SENTINEL" not in json.dumps(preview)

    result = register.apply(store, client, home, replace_skill=True)
    assert guide.read_text(encoding="utf-8") == credentials
    assert instructions.read_text(encoding="utf-8") == preview["after"]
    assert (skill / "SKILL.md").read_text(encoding="utf-8") == preview["files"]["SKILL.md"]
    repeated = register.plan(store, client, home, replace_skill=True)
    assert repeated["after"] == preview["after"]
    assert repeated["files"] == preview["files"]
    assert "--expect-snapshot" in repeated["after"]
    assert "context-page" in repeated["files"]["references/context.md"]
    installed_again = register.apply(store, client, home, replace_skill=True)
    assert (skill / "references/context.md").read_text("utf-8") == repeated["files"]["references/context.md"]
    register.rollback(client, installed_again["rollback_id"], home)
    assert register.inspect(client, home, store.root)["matches_instance"]
    assert "Keep unrelated instructions." in instructions.read_text(encoding="utf-8")
    assert config.read_bytes() == b'{"unrelated":true}\n'
    after = store.snapshot()
    assert {k: v for k, v in after.items() if k != "created_at"} == {
        k: v for k, v in before.items() if k != "created_at"
    }
    backup = home / ".agentwiki-backups" / result["rollback_id"]
    assert (backup / "skill.before" / "references" / "credentials.md").read_bytes() == previous
    register.rollback(client, result["rollback_id"], home)
    assert guide.read_bytes() == previous
    assert instructions.read_bytes() == old_instructions
    assert (skill / "SKILL.md").read_bytes() == old_skill


def test_linked_legacy_skill_is_preserved(tmp_path, store):
    home = tmp_path / "client"
    target = tmp_path / "legacy-source"
    target.mkdir()
    (target / "SKILL.md").write_text("Original skill", encoding="utf-8")
    skill = home / "skills" / "agentwiki"
    skill.parent.mkdir(parents=True)
    if os.name == "nt":
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "New-Item -ItemType Junction -Path '"
                + str(skill).replace("'", "''")
                + "' -Target '"
                + str(target).replace("'", "''")
                + "' | Out-Null",
            ],
            check=True,
            capture_output=True,
        )
    else:
        skill.symlink_to(target, target_is_directory=True)
    installed = register.apply(store, "codex", home, replace_skill=True)
    assert (target / "SKILL.md").read_text() == "Original skill"
    assert not migrate.linked(skill)
    register.rollback("codex", installed["rollback_id"], home)
    assert migrate.linked(skill)
    assert (skill / "SKILL.md").read_text() == "Original skill"


def test_default_port_falls_back_but_explicit_port_does_not(store, monkeypatch):
    def unavailable_dns(_host):
        pytest.fail("Loopback startup must not depend on a DNS resolver")

    monkeypatch.setattr(server_module.socket, "getfqdn", unavailable_dns)
    occupied = WorkspaceServer(store, 0)
    monkeypatch.setattr(server_module, "DEFAULT_PORT", occupied.server_port)
    try:
        fallback = WorkspaceServer(store)
        try:
            assert fallback.server_port != occupied.server_port
            assert fallback.server_address[0] == "127.0.0.1"
            with pytest.raises(OSError):
                WorkspaceServer(store, occupied.server_port)
        finally:
            fallback.server_close()
    finally:
        occupied.server_close()


def test_workspace_open_reuse_stop_and_no_secret_output(store):
    try:
        opened = workspace.open_workspace(store, open_browser=False)
        assert opened["running"] and not opened["reused"]
        assert workspace.status(store)["url"] == opened["url"]
        second = workspace.open_workspace(store, open_browser=False)
        assert second["reused"] and second["url"] == opened["url"]
        assert "token" not in json.dumps(second)
        assert workspace.stop(store)["stopped"]
        assert not workspace.status(store)["running"]
        assert workspace.stop(store) == {"running": False, "stopped": False}
    finally:
        workspace.stop(store)


def test_legacy_registration_and_modified_file_protection(tmp_path, store):
    home = tmp_path / "codex"
    skill = home / "skills" / "agentwiki"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("legacy skill", encoding="utf-8")
    instructions = home / "AGENTS.md"
    instructions.write_text("User rule\nOld AgentWiki instructions\n", encoding="utf-8")
    block = tmp_path / "block.txt"
    block.write_text("Old AgentWiki instructions\n", encoding="utf-8")
    with pytest.raises(Conflict):
        register.apply(store, "codex", home)
    installed = register.apply(store, "codex", home, block, True)
    assert "User rule" in instructions.read_text(encoding="utf-8")
    original = instructions.read_bytes()
    instructions.write_bytes(original + b"new user change")
    with pytest.raises(Conflict):
        register.rollback("codex", installed["rollback_id"], home)
    instructions.write_bytes(original)
    register.rollback("codex", installed["rollback_id"], home)
    assert (skill / "SKILL.md").read_text(encoding="utf-8") == "legacy skill"


def test_http_origin_sessions_and_revision_conflicts(store, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("test workspace", encoding="utf-8")
    server = WorkspaceServer(store, 0)
    server.static = static
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)

    def request(method, path, body=None, **headers):
        client.request(
            method, path, body=json.dumps(body) if body is not None else None, headers=headers
        )
        response = client.getresponse()
        data = response.read()
        return response, data

    try:
        response, _ = request("GET", "/api/entries")
        assert response.status == 401
        response, _ = request("GET", "/", Origin="https://example.invalid")
        assert response.status == 403
        response, _ = request("GET", "/", Host="example.invalid")
        assert response.status == 403
        response, _ = request("GET", "/")
        cookie = response.getheader("Set-Cookie").split(";")[0]
        headers = {"Cookie": cookie, "Origin": server.origin, "Content-Type": "application/json"}
        response, data = request("GET", "/api/runtime", **headers)
        assert response.status == 200
        assert json.loads(data)["data"] == {
            "instance_id": store.config["id"], "version": __version__,
        }
        response, data = request("POST", "/api/entries", record(), **headers)
        assert response.status == 200
        entry = json.loads(data)["data"]
        response, _ = request(
            "POST",
            f"/api/entries/{entry['id']}",
            {"changes": {"body": "new"}, "expected_revision": 1},
            **headers,
        )
        assert response.status == 200
        response, _ = request(
            "POST",
            f"/api/entries/{entry['id']}",
            {"changes": {"body": "stale"}, "expected_revision": 1},
            **headers,
        )
        assert response.status == 409
        headers["Origin"] = "https://example.invalid"
        response, _ = request("POST", "/api/entries", record(), **headers)
        assert response.status == 403
    finally:
        client.close()
        server.shutdown()
        server.server_close()


def test_cli_json_roundtrip_and_actionable_conflict(tmp_path, capsys):
    instance = tmp_path / "cli-instance"
    prefix = ["--instance", str(instance)]
    assert main([*prefix, "init"]) == 0
    capsys.readouterr()
    input_file = tmp_path / "entry.json"
    input_file.write_text(json.dumps(record()), encoding="utf-8")
    assert main([*prefix, "create", "--file", str(input_file)]) == 0
    entry = json.loads(capsys.readouterr().out)["data"]
    input_file.write_text(json.dumps({"body": "corrected"}), encoding="utf-8")
    assert main([*prefix, "update", entry["id"], "--file", str(input_file), "--expect", "1"]) == 0
    capsys.readouterr()
    assert main([*prefix, "update", entry["id"], "--file", str(input_file), "--expect", "1"]) == 3
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "revision_conflict"

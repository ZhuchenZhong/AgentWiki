"""No missing constraints, stale expansions, silent truncation or lost loading policies."""

import copy
import hashlib
import json
import sqlite3

import pytest

from agentwiki.cli import main
from agentwiki.context import ContextChanged, read_context_page, save_context
from agentwiki.core import ContextBudgetExceeded, Store, WikiError, dumps


def entry(**changes):
    return {
        "kind": "rule", "title": "Synthetic rule", "body": "Keep the full constraint.",
        "source": "Synthetic user, 2026-12-10", "scope": "global", "status": "active",
        "tags": [], **changes,
    }


def demand(topic="publish"):
    return {"mode": "on_demand", "when": "Before publishing an artifact.",
            "summary": "Read the release procedure before any publication.", "topics": [topic]}


@pytest.fixture
def store(tmp_path):
    return Store.initialize(tmp_path / "instance")


def loaded(result):
    return {doc["id"] for doc in result["records"]}


def test_default_context_has_no_budget_or_record_cap_and_keeps_long_bodies(store):
    long_body = "完整约束🙂" * 35000
    first = store.create(entry(body=long_body, source="Provenance. " * 160))
    with store.connection(write=True) as connection:
        for i in range(1001):
            store._insert(connection, entry(title=f"Synthetic rule {i}"), "test")
    result = store.context()
    assert result["complete"] and result["omitted"] == 0
    assert result["record_count"] == result["catalog_count"] == 1002
    assert next(doc for doc in result["records"] if doc["id"] == first["id"])["body"] == long_body
    assert not result["deferred"]
    assert store.status()["database_schema"] == 1  # Reading never migrates a legacy instance.


def test_scope_catalog_and_explicit_module_selection(store):
    always = store.create(entry())
    project = store.create(entry(scope="project:demo"))
    conditional = store.create(entry(kind="preference", loading=demand()))
    workflow = store.create(entry(kind="workflow", loading=demand("ui")))
    for changes in ({"scope": "project:demo/sub"}, {"scope": "project:other"},
                    {"status": "archived"}, {"status": "draft"}, {"kind": "profile"},
                    {"kind": "service"}, {"kind": "workflow"}):
        store.create(entry(body="MUST_NOT_PRELOAD", **changes))
    initial = store.context("project:demo")
    assert {item["id"] for item in initial["catalog"]} == {
        always["id"], project["id"], conditional["id"], workflow["id"],
    }
    assert loaded(initial) == {always["id"], project["id"]}
    assert set(initial["deferred"]) == {conditional["id"], workflow["id"]}
    assert "MUST_NOT_PRELOAD" not in dumps(initial)
    selected = store.context("project:demo", topics=["publish", "ui"],
                             expected_snapshot=initial["snapshot"])
    assert len(loaded(selected)) == 4 and selected["deferred"] == []
    assert selected["snapshot"] == initial["snapshot"]
    assert loaded(store.context("project:demo", include=[workflow["id"]])) == {
        always["id"], project["id"], workflow["id"],
    }
    assert loaded(store.context("project:demo", all_modules=True)) == loaded(selected)
    assert project["id"] not in loaded(store.context("global"))
    with pytest.raises(WikiError, match="Unknown context topic"):
        store.context(topics=["publsh"])
    with pytest.raises(WikiError, match="current applicable"):
        store.context(include=[project["id"]])


def test_snapshot_changes_and_exact_source_revision(store, capsys):
    first = store.create(entry(source="Long provenance\n" + "source " * 200, loading=demand()))
    before = store.context()
    preview = before["catalog"][0]
    assert preview["source_shortened"] and preview["source_preview"] == first["source"][:240]
    store.update(first["id"], {"body": "Changed constraint", "source": "New source"}, 1)
    with pytest.raises(ContextChanged):
        store.context(topics=["publish"], expected_snapshot=before["snapshot"])
    assert main(["--instance", str(store.root), "read", first["id"], "--revision", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["data"] == first
    store.create(entry(title="Newly added mandatory rule"))
    with pytest.raises(ContextChanged):
        store.context(expected_snapshot=before["snapshot"])


def test_budget_counts_complete_delivery_and_never_returns_a_partial_success(store, tmp_path, capsys):
    store.create(entry(body="约束🙂" * 5000, source="source " * 200))
    packet = store.context()
    required = len(dumps({"ok": True, "data": packet}) + "\n")
    assert store.context(budget=required) == packet
    with pytest.raises(ContextBudgetExceeded) as caught:
        store.context(budget=required - 1)
    assert caught.value.details["required_characters"] == required
    output = tmp_path / "context.json"
    assert main(["--instance", str(store.root), "context", "--budget", "12000",
                 "--output", str(output)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and not output.exists()
    error = json.loads(captured.err)
    assert error["ok"] is False and error["error"]["code"] == "context_budget_exceeded"
    assert error["error"]["details"]["complete"] is False
    assert main(["--instance", str(store.root), "context"]) == 0
    assert json.loads(capsys.readouterr().out)["data"]["record_count"] == 1


def test_only_selected_bodies_use_budget_and_provenance_remains_recoverable(store):
    rule = store.create(entry(body="long body " * 19000, source="source " * 280, loading=demand()))
    compact = store.context()
    size = len(dumps({"ok": True, "data": compact}) + "\n")
    assert store.context(budget=size)["records"] == []
    assert compact["catalog"][0]["loading"]["when"] == demand()["when"]
    assert store.get(rule["id"], revision=1)["source"] == rule["source"]
    with pytest.raises(ContextBudgetExceeded):
        store.context(topics=["publish"], budget=size)
    expanded = store.context(topics=["publish"])
    assert expanded["records"][0]["body"] == rule["body"]


def test_saved_context_pages_are_lossless_and_detect_changes(store, tmp_path, capsys):
    store.create(entry(body="多行🙂\n" * 4000))
    path = tmp_path / "private" / "context.json"
    packet = store.context()
    receipt = save_context(path, packet)
    raw = path.read_bytes()
    assert receipt["sha256"] == hashlib.sha256(raw).hexdigest()
    assert receipt["bytes"] == len(raw) and b"\r\n" not in raw
    assert "complete" not in receipt
    offset, pieces = 0, []
    while True:
        page = read_context_page(path, receipt["sha256"], offset=offset, length=997)
        assert page["offset"] == offset
        assert len(page["text"]) == page["end_offset"] - offset
        pieces.append(page["text"])
        if page["eof"]:
            assert page["next_offset"] is None and page["end_offset"] == receipt["characters"]
            break
        offset = page["next_offset"]
    assert "".join(pieces) == raw.decode("utf-8")
    assert json.loads("".join(pieces)) == {"ok": True, "data": packet}
    with pytest.raises(FileExistsError):
        save_context(path, packet)
    assert path.read_bytes() == raw
    assert main(["context-page", str(path), "--sha256", receipt["sha256"], "--length", "51"]) == 0
    assert json.loads(capsys.readouterr().out)["data"]["end_offset"] == 51
    path.write_bytes(raw + b" ")
    assert main(["context-page", str(path), "--sha256", receipt["sha256"]]) == 3
    captured = capsys.readouterr()
    assert captured.out == "" and json.loads(captured.err)["error"]["code"] == "context_changed"
    path.write_bytes(raw[:len(raw) // 2])
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    assert main(["context-page", str(path), "--sha256", fingerprint]) == 2
    assert json.loads(capsys.readouterr().err)["ok"] is False


@pytest.mark.parametrize("options", [
    {"scope": ""}, {"scope": " global "}, {"budget": 0}, {"budget": True},
    {"topics": "publish"}, {"expected_snapshot": "bad-hash"},
])
def test_invalid_context_requests_fail_without_broadening_scope(store, options):
    with pytest.raises(WikiError):
        store.context(**options)


@pytest.mark.parametrize("changes", [
    {"loading": {}}, {"loading": {"mode": "on_demand"}},
    {"loading": {**demand(), "when": ""}}, {"loading": {**demand(), "summary": ""}},
    {"loading": {**demand(), "topics": []}}, {"loading": {**demand(), "topics": ["bad topic"]}},
    {"kind": "profile", "loading": demand()}, {"source_summary": ""},
])
def test_invalid_loading_cannot_hide_a_rule_or_upgrade_storage(store, changes):
    with pytest.raises(WikiError):
        store.create(entry(**changes))
    assert store.status()["records"] == 0 and store.status()["database_schema"] == 1


def test_policy_history_ordinary_edits_and_backup_restore(store, tmp_path):
    first = store.create(entry())
    assert store.snapshot()["version"] == 1
    second = store.update(first["id"], {"loading": demand(), "source_summary": "Confirmed source"}, 1)
    assert store.status()["database_schema"] == 2
    third = store.update(first["id"], {"body": "Edited in the existing UI"}, 2)
    assert third["loading"] == second["loading"]
    assert third["source_summary"] == "Confirmed source"
    fourth = store.update(first["id"], {"loading": None, "source_summary": None}, 3)
    assert "loading" not in fourth and "source_summary" not in fourth
    assert loaded(store.context()) == {first["id"]}
    assert store.get(first["id"], revision=2) == second
    backup = store.snapshot()
    assert backup["version"] == 2
    restored = Store.initialize(tmp_path / "restored")
    restored.restore(backup)
    assert restored.get(first["id"]) == fourth
    assert restored.history(first["id"]) == store.history(first["id"])
    assert restored.status()["database_schema"] == 2
    bad_backup = copy.deepcopy(backup)
    bad_backup["version"] = 1
    empty = Store.initialize(tmp_path / "empty")
    with pytest.raises(WikiError, match="format 2"):
        empty.restore(bad_backup)
    assert empty.status()["records"] == 0 and empty.status()["database_schema"] == 1


def test_format_upgrade_is_rolled_back_with_a_failed_write(store):
    first = store.create(entry())
    with pytest.raises(sqlite3.IntegrityError):
        with store.connection(write=True) as connection:
            store._insert(connection, entry(loading=demand()), "test", entry_id=first["id"])
    assert store.status()["database_schema"] == 1
    assert store.get(first["id"]) == first


def test_corrupt_rule_is_a_cli_error_not_a_complete_context(store, capsys):
    rule = store.create(entry())
    with store.connection(write=True) as connection:
        connection.execute("UPDATE entries SET document=? WHERE id=?", ("broken-json", rule["id"]))
    assert main(["--instance", str(store.root), "context"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["ok"] is False

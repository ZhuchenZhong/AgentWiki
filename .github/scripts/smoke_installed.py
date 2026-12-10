"""Run with the wheel's interpreter in isolated mode; never touch real agent homes."""

import json
import subprocess
import sys
import tempfile
import threading
from http.client import HTTPConnection
from importlib.metadata import version
from pathlib import Path

import agentwiki
from agentwiki.core import Store
from agentwiki.server import WorkspaceServer


def main():
    expected = sys.argv[1]
    assert agentwiki.__version__ == version("agentwiki") == expected
    assert subprocess.check_output(
        [sys.executable, "-I", "-m", "agentwiki", "--version"], text=True,
    ).strip() == expected
    package = Path(agentwiki.__file__).parent
    assert Path(sys.prefix) in package.parents  # Must be the installed wheel, not the checkout.
    assert (package / "static/index.html").is_file()
    assert list((package / "static/assets").glob("*.js"))
    with tempfile.TemporaryDirectory(prefix="agentwiki-smoke-") as temporary:
        root = Path(temporary)
        instance = root / "instance"

        def cli(*args):
            result = subprocess.run(
                [sys.executable, "-I", "-m", "agentwiki", "--instance", str(instance), *args],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            value = json.loads(result.stdout)
            assert value["ok"], value
            return value["data"]

        cli("init", "--name", "Synthetic package check")
        server = WorkspaceServer(Store(instance), 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            assert response.status == 200
            cookie = response.getheader("Set-Cookie").split(";")[0]
            response.read()
            connection.request("GET", "/api/runtime", headers={"Cookie": cookie})
            response = connection.getresponse()
            assert response.status == 200
            assert json.loads(response.read())["data"]["version"] == expected
        finally:
            connection.close()
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
        for client, filename in (("codex", "AGENTS.md"), ("copilot", "copilot-instructions.md")):
            home = root / client
            home.mkdir()
            instruction = home / filename
            instruction.write_text("Keep this unrelated instruction.\n", encoding="utf-8")
            common = [client, "--agent-home", str(home)]
            planned = cli("register", "plan", *common)
            assert "--expect-snapshot" in planned["after"]
            assert "context-page" in planned["files"]["references/context.md"]
            cli("register", "apply", *common)
            before = instruction.read_bytes()
            cli("register", "plan", *common, "--replace-skill")
            cli("register", "apply", *common, "--replace-skill")
            assert instruction.read_bytes() == before
            assert cli("register", "status", *common)["matches_instance"]
            binding = json.loads((home / "skills/agentwiki/instance.json").read_text("utf-8"))
            assert Path(binding["interpreter"]).resolve() == Path(sys.executable).resolve()
        status = cli("status")
        assert status["records"] == 0 and status["integrity"] == "ok"
        record_file = root / "rule.json"
        rule = {"kind": "rule", "title": "Synthetic required rule", "body": "constraint " * 1600,
                "source": "Synthetic package check", "status": "active"}
        record_file.write_text(json.dumps(rule), encoding="utf-8")
        required = cli("create", "--file", str(record_file))
        module = {**rule, "kind": "workflow", "body": "Synthetic publication procedure",
                  "loading": {"mode": "on_demand", "when": "Before publishing.",
                              "summary": "Read the publication procedure.", "topics": ["publish"]}}
        record_file.write_text(json.dumps(module), encoding="utf-8")
        optional = cli("create", "--file", str(record_file))
        initial = cli("context")
        assert initial["complete"] and initial["catalog_count"] == 2
        assert initial["record_count"] == 1 and initial["deferred"] == [optional["id"]]
        assert initial["records"][0]["body"] == required["body"]
        expanded = cli("context", "--topic", "publish", "--expect-snapshot", initial["snapshot"])
        assert expanded["record_count"] == 2 and not expanded["deferred"]
        assert cli("read", required["id"], "--revision", "1") == required
        saved = cli("context", "--all", "--output", str(root / "context.json"))
        offset, chunks = 0, []
        while True:
            page = cli("context-page", saved["output"], "--sha256", saved["sha256"],
                       "--offset", str(offset), "--length", "4000")
            chunks.append(page["text"])
            if page["eof"]:
                assert page["end_offset"] == saved["characters"]
                break
            offset = page["next_offset"]
        assert json.loads("".join(chunks))["data"]["record_count"] == 2
        assert cli("status")["database_schema"] == 2
    print("Installed CLI, context selection/pages, bundled UI and both client registrations passed")


if __name__ == "__main__":
    main()

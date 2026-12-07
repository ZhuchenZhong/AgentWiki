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
            cli("register", "plan", *common)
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
    print("Installed CLI, bundled UI and both client registrations passed")


if __name__ == "__main__":
    main()

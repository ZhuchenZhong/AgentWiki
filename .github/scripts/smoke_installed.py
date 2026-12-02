"""Run with the wheel's interpreter in isolated mode; never touch real agent homes."""

import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import agentwiki


def main():
    expected = sys.argv[1]
    assert agentwiki.__version__ == version("agentwiki") == expected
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

"""Check cloud-built packages and optionally smoke-test an isolated wheel install."""

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from email.parser import BytesParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def source_version():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    check([p["version"] for p in lock["package"] if p["name"] == "agentwiki"] == [version],
          "Python lock version mismatch")
    tree = ast.parse((ROOT / "src/agentwiki/__init__.py").read_text("utf-8"))
    runtime = [ast.literal_eval(node.value) for node in tree.body
               if isinstance(node, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets)]
    check(runtime == [version], "Runtime version mismatch")
    for name in ("package.json", "package-lock.json"):
        package = json.loads((ROOT / "web" / name).read_text("utf-8"))
        check(package["version"] == version, "Frontend version mismatch")
        if "packages" in package:
            check(package["packages"][""]["version"] == version, "Frontend lock mismatch")
    check(f":version {version}\n" in (ROOT / "CHANGELOG").read_text("utf-8"),
          "CHANGELOG version mismatch")
    return version


def smoke(wheel, version):
    with tempfile.TemporaryDirectory(prefix="agentwiki-package-") as temporary:
        root = Path(temporary)
        environment = root / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check",
                        str(wheel)], check=True, cwd=root)
        subprocess.run([str(python), "-I", str(ROOT / ".github/scripts/smoke_installed.py"),
                        version], check=True, cwd=root)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("--tag")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    version = source_version()
    if args.tag:
        check(re.fullmatch(r"v\d+\.\d+\.\d+", args.tag) and args.tag == f"v{version}",
              "Release tag must be vMAJOR.MINOR.PATCH and match every source version")
    dist = args.dist.resolve()
    wheel = dist / f"agentwiki-{version}-py3-none-any.whl"
    archive = dist / f"agentwiki-{version}.tar.gz"
    check(sorted(dist.glob("*.whl")) == [wheel], "Expected exactly one universal wheel")
    check(sorted(dist.glob("*.tar.gz")) == [archive], "Expected exactly one source archive")
    with zipfile.ZipFile(wheel) as package:
        names = package.namelist()
        check(len(names) == len(set(names)), "Duplicate wheel members")
        check("agentwiki/static/index.html" in names and any(
            n.startswith("agentwiki/static/assets/") and n.endswith(".js") for n in names),
            "Wheel is missing the dashboard")
        check(not any(set(Path(n).parts) & {".local", ".codex", ".copilot", "credentials"}
                      for n in names), "Private paths in wheel")
        metadata = BytesParser().parsebytes(package.read(f"agentwiki-{version}.dist-info/METADATA"))
        check(metadata["Version"] == version, "Wheel metadata version mismatch")
    with tarfile.open(archive) as package:
        names = package.getnames()
        check(len(names) == len(set(names)), "Duplicate source archive members")
        check(f"agentwiki-{version}/src/agentwiki/static/index.html" in names,
              "Source archive is missing the dashboard")
        check(not any(set(Path(n).parts) & {".local", ".codex", ".copilot", "credentials"}
                      for n in names), "Private paths in source archive")
        for name in ("start-dashboard.cmd", "start-dashboard.sh"):
            check(f"agentwiki-{version}/scripts/{name}" in names,
                  f"Source archive is missing {name}")
    launchers = []
    for name in ("start-dashboard.cmd", "start-dashboard.sh"):
        source = ROOT / "scripts" / name
        target = dist / name
        content = source.read_text(encoding="utf-8")
        # The Release always has CRLF for cmd and LF for sh, regardless of the runner OS.
        if name.endswith(".cmd"):
            content = content.replace("\n", "\r\n")
        expected = content.encode("utf-8")
        if target.exists():
            check(target.read_bytes() == expected, f"Cloud launcher mismatch: {name}")
        else:
            target.write_bytes(expected)
        launchers.append(target)
    if args.smoke:
        smoke(wheel, version)
    checksums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                        for p in (wheel, archive, *launchers))
    (dist / "SHA256SUMS").write_text(checksums, encoding="utf-8", newline="\n")
    if args.tag:
        changelog = (ROOT / "CHANGELOG").read_text("utf-8")
        section = re.search(rf"^    {re.escape(version)} - .+\n(.*?)(?=^    \S|\Z)",
                            changelog, re.M | re.S)
        check(section, "Missing version section in CHANGELOG")
        lines = [line.strip() for line in section[1].splitlines() if line.strip()]
        notes = "\n".join(line.removeprefix(":brief ") for line in lines)
        notes += ("\n\nBuilt by GitHub Actions after Windows, macOS and Linux checks. "
                  "Includes a universal Python wheel, source archive, start-dashboard launchers "
                  "and SHA256SUMS.\n\n"
                  "Install the wheel in your dedicated environment, then preview and apply "
                  "client registration with `--replace-skill` to refresh existing Skills. "
                  "Keep your private instance and follow its credential-storage rules.\n\n"
                  "Place start-dashboard.cmd (Windows) or start-dashboard.sh (macOS/Linux) "
                  "beside your app environment and data directory. The dashboard runs in "
                  "the foreground and stops when its terminal closes. Other layouts can set "
                  "AGENTWIKI_PYTHON and AGENTWIKI_HOME.\n")
        (dist / "release-notes.md").write_text(notes, encoding="utf-8")
    print(f"Verified AgentWiki {version} distributions" + (" and clean install" if args.smoke else ""))


if __name__ == "__main__":
    main()

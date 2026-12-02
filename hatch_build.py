"""Refuse to publish a wheel without the local workspace assets."""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        assets = Path(self.root) / "src/agentwiki/static"
        if not (assets / "index.html").is_file() or not any(assets.glob("assets/*.js")):
            raise RuntimeError(
                "Build the UI first: npm ci --prefix web && npm run build --prefix web"
            )

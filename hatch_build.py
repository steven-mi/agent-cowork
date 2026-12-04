"""Hatch build hook: ensure the React UI is embedded in the wheel.

Customers running ``uvx --from git+… uad serve`` must not need a separate
``npm`` step. Release checkouts commit ``src/unified_agent_desktop/static``;
if those assets are missing at build time, this hook builds them when
Node/npm is available, otherwise fails with a clear error.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict) -> None:
        root = Path(self.root)
        static_index = root / "src" / "unified_agent_desktop" / "static" / "index.html"
        assets_dir = static_index.parent / "assets"

        if _ui_ready(static_index, assets_dir):
            return

        package_json = root / "package.json"
        web_dir = root / "web"
        if not package_json.is_file() or not web_dir.is_dir():
            raise RuntimeError(
                "Built UI missing (src/unified_agent_desktop/static) and this "
                "source tree has no web/ frontend to build. Commit the static "
                "assets or build from a full checkout."
            )

        npm = shutil.which("npm")
        if not npm:
            raise RuntimeError(
                "Built UI missing and npm is not on PATH. Run "
                "`npm install && npm run build` (or `uv run uad serve --build`) "
                "before packaging, then retry."
            )

        self.app.display_info("Static UI missing — running npm install + npm run build…")
        subprocess.run([npm, "install"], cwd=root, check=True)
        subprocess.run([npm, "run", "build"], cwd=root, check=True)

        if not _ui_ready(static_index, assets_dir):
            raise RuntimeError(
                "npm run build finished but "
                "src/unified_agent_desktop/static/index.html (with assets/) "
                "is still missing."
            )


def _ui_ready(index: Path, assets_dir: Path) -> bool:
    if not index.is_file():
        return False
    if not assets_dir.is_dir():
        return False
    # Real builds emit hashed JS under assets/; reject the server's placeholder HTML alone.
    return any(assets_dir.glob("*.js"))

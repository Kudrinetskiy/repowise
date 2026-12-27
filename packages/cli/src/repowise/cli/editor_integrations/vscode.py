"""VS Code setup integration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from repowise.cli.agent_targets.targets import vscode as vscode_target
from repowise.cli.agent_targets.types import FileAction, FileWrite
from repowise.cli.editor_setup import EditorSetupOptions
from repowise.cli.ui.glyphs import glyph


class VSCodeSetup:
    """Project-local VS Code setup integration.

    Writes the workspace MCP server config (.vscode/mcp.json), recommends the
    repowise extension (.vscode/extensions.json) and upserts the managed block
    in .github/copilot-instructions.md. All are repo-shared files, so the MCP
    entry follows the committed ``.mcp.json``: the bare ``repowise`` command
    whenever it launches.
    """

    #: Read from the descriptor rather than restated, so the ids have one home.
    integration_id = vscode_target.ID
    project_file_id = vscode_target.PROJECT_FILE_ID

    def write_project_files(
        self,
        console_obj: Any,
        repo_path: Path,
        options: EditorSetupOptions,
    ) -> list[Path]:
        if self.project_file_id in options.disabled_project_files:
            return []
        return _write_vscode_files(console_obj, repo_path)

    def register_client(self, console_obj: Any, repo_path: Path) -> None:
        """VS Code reads the workspace .vscode/mcp.json; no user-level setup needed."""

        return None

    def refresh_project_files(
        self,
        console_obj: Any,
        repo_path: Path,
        options: EditorSetupOptions,
    ) -> None:
        if self.project_file_id in options.disabled_project_files:
            return
        # A refresh keeps each installed file current but does not restore a
        # sibling that the user chose not to install or intentionally removed.
        _write_vscode_files(console_obj, repo_path, existing_only=True)


def _record_file_write(
    console_obj: Any,
    file_write: FileWrite,
    label: str,
    written: list[Path],
) -> None:
    from repowise.cli.ui.brand import OK

    if file_write.action in (FileAction.CREATED, FileAction.UPDATED):
        console_obj.print(f"  [{OK}]{glyph('ok')}[/] {label} ({file_write.path})")
        written.append(file_write.path)


def _write_mcp(console_obj: Any, repo_path: Path, written: list[Path]) -> None:
    from repowise.cli.agent_targets.formats.server_entry import RENAME_HINT, RemoteServerEntryError
    from repowise.cli.ui.brand import WARN

    try:
        mcp = vscode_target.write_mcp_config(repo_path)
        _record_file_write(console_obj, mcp, "VS Code MCP configured", written)
    except RemoteServerEntryError:
        console_obj.print(f"  [{WARN}].vscode/mcp.json left unchanged: {RENAME_HINT}.[/]")
    except ValueError:
        console_obj.print(
            f"  [{WARN}].vscode/mcp.json left unchanged (not valid JSON; it may contain "
            'comments). Add a "repowise" server under "servers" manually.[/]'
        )


def _write_extensions(console_obj: Any, repo_path: Path, written: list[Path]) -> None:
    from repowise.cli.ui.brand import WARN

    try:
        ext = vscode_target.write_extensions_config(repo_path)
        _record_file_write(console_obj, ext, "VS Code extension recommended", written)
    except ValueError:
        console_obj.print(
            f"  [{WARN}].vscode/extensions.json left unchanged (not valid JSON; it may "
            'contain comments). Add "repowise-dev.repowise" to "recommendations" '
            "manually.[/]"
        )


def _write_instructions(console_obj: Any, repo_path: Path, written: list[Path]) -> None:
    from repowise.cli.ui.brand import WARN

    try:
        instructions = vscode_target.write_instructions(repo_path)
    except (OSError, ValueError) as exc:
        console_obj.print(f"  [{WARN}].github/copilot-instructions.md not written ({exc}).[/]")
        return

    if instructions.action is FileAction.KEPT:
        console_obj.print(
            f"  [{WARN}].github/copilot-instructions.md left unchanged: its Repowise "
            "markers are unpaired or duplicated, or it could not be read.[/]"
        )
    else:
        _record_file_write(console_obj, instructions, "Copilot instructions updated", written)


def _write_vscode_files(
    console_obj: Any, repo_path: Path, *, existing_only: bool = False
) -> list[Path]:
    """Write or merge the managed .vscode files, skipping any JSONC file safely.

    Returns the paths actually written. A file we declined to touch is not in
    the list, which is what keeps the end-of-run manifest a record of what
    happened rather than a restatement of what we intended.
    """
    written: list[Path] = []
    if not existing_only or vscode_target.mcp_config_path(repo_path).exists():
        _write_mcp(console_obj, repo_path, written)
    if not existing_only or vscode_target.extensions_config_path(repo_path).exists():
        _write_extensions(console_obj, repo_path, written)
    if not existing_only or vscode_target.instructions_path(repo_path).exists():
        _write_instructions(console_obj, repo_path, written)
    return written

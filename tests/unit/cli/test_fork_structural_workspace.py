from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from repowise.cli.helpers import config_fingerprint
from repowise.cli.main import cli

REPOWISE = str(Path(sys.executable).with_name("repowise"))
STALE_SENTINEL = "STALE STRUCTURAL PAGE SENTINEL"


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["REPOWISE_TELEMETRY_DISABLED"] = "1"
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _git(repo: Path, *args: str) -> None:
    result = _run(["git", *args], repo)
    assert result.returncode == 0, result.stdout + result.stderr


def _init_repo(base: Path, *, extra_files: dict[str, str] | None = None) -> Path:
    repo = base / "repo"
    repo.mkdir()
    (repo / "main.py").write_text(
        "def greet(name: str) -> str:\n"
        "    clean = name.strip()\n"
        "    if not clean:\n"
        "        clean = 'friend'\n"
        "    return f'Hello, {clean}'\n",
        encoding="utf-8",
    )
    for relative_path, content in (extra_files or {}).items():
        path = repo / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(
        repo,
        "-c",
        "user.name=RepoWise Test",
        "-c",
        "user.email=repowise-test@example.invalid",
        "commit",
        "-qm",
        "initial",
    )
    initialized = _run(
        [
            REPOWISE,
            "init",
            str(repo),
            "--no-prose",
            "--no-seed",
            "--embedder",
            "mock",
            "--no-editor-setup",
            "--no-claude-md",
            "--no-agents",
            "--no-codex",
            "--no-distill-hook",
            "--yes",
        ],
        repo,
    )
    assert initialized.returncode == 0, initialized.stdout + initialized.stderr
    return repo


def _mark_file_page_stale(repo: Path, target_path: str = "main.py") -> str:
    with sqlite3.connect(repo / ".repowise" / "wiki.db") as database:
        row = database.execute(
            "SELECT id FROM wiki_pages WHERE page_type = 'file_page' AND target_path = ?",
            (target_path,),
        ).fetchone()
        assert row is not None, f"missing file page for {target_path}"
        page_id = str(row[0])
        database.execute(
            "UPDATE wiki_pages SET content = ?, freshness_status = 'stale' WHERE id = ?",
            (STALE_SENTINEL, page_id),
        )
        database.execute(
            "UPDATE page_fts SET content = ? WHERE page_id = ?",
            (STALE_SENTINEL, page_id),
        )
    return page_id


def _stale_file_pages(repo: Path) -> int:
    with sqlite3.connect(repo / ".repowise" / "wiki.db") as database:
        row = database.execute(
            "SELECT COUNT(*) FROM wiki_pages "
            "WHERE page_type = 'file_page' AND freshness_status = 'stale'"
        ).fetchone()
    assert row is not None
    return int(row[0])


def _page_and_fts_content(repo: Path, page_id: str) -> tuple[str, str]:
    with sqlite3.connect(repo / ".repowise" / "wiki.db") as database:
        page = database.execute(
            "SELECT content FROM wiki_pages WHERE id = ?", (page_id,)
        ).fetchone()
        fts = database.execute(
            "SELECT content FROM page_fts WHERE page_id = ?", (page_id,)
        ).fetchone()
    assert page is not None and fts is not None
    return str(page[0]), str(fts[0])


def _set_llm_docs_mode(repo: Path) -> None:
    state_path = repo / ".repowise" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.update(
        {
            "docs_mode": "llm",
            "provider": "codex_cli",
            "model": "codex_cli/gpt-5.6-luna",
        }
    )
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _stabilize_fixture(repo: Path) -> None:
    """Remove unrelated editor artifacts and baseline the current config."""
    shutil.rmtree(repo / ".vscode", ignore_errors=True)
    state_path = repo / ".repowise" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["config_fingerprint"] = config_fingerprint(repo)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _init_two_file_repo(base: Path) -> Path:
    repo = _init_repo(
        base,
        extra_files={
            "consumer.py": (
                "from main import greet\n\n\ndef welcome() -> str:\n    return greet('World')\n"
            )
        },
    )
    _stabilize_fixture(repo)
    return repo


@pytest.mark.parametrize("route", ["single", "workspace", "selected"])
@pytest.mark.parametrize("mode_flag", ["--index-only", "--no-docs"])
def test_workspace_structural_update_refreshes_model_wiki_without_rewriting_prose(
    tmp_path: Path, monkeypatch, route: str, mode_flag: str
) -> None:
    """Workspace graph sync must not leave existing file/symbol search cards behind."""
    from repowise.core.update_lock import release_update_lock
    from repowise.core.workspace.config import RepoEntry, WorkspaceConfig

    monkeypatch.setenv("REPOWISE_SKIP_EDITOR_SETUP", "1")
    monkeypatch.setenv("REPOWISE_TELEMETRY_DISABLED", "1")
    monkeypatch.setenv("REPOWISE_EMBEDDER", "mock")
    repo = _init_two_file_repo(tmp_path)
    _set_llm_docs_mode(repo)
    state_path = repo / ".repowise/state.json"
    state = json.loads(state_path.read_text())
    base = state["last_sync_commit"]
    state["last_docs_commit"] = base
    state_path.write_text(json.dumps(state))
    database_path = repo / ".repowise/wiki.db"
    file_id = _mark_file_page_stale(repo)
    with sqlite3.connect(database_path) as database:
        database.row_factory = sqlite3.Row
        spotlight_id = database.execute(
            "SELECT id FROM wiki_pages WHERE page_type='symbol_spotlight' "
            "AND target_path LIKE 'main.py::%' LIMIT 1"
        ).fetchone()[0]
        database.execute(
            "UPDATE wiki_pages SET content=?, freshness_status='stale' WHERE id=?",
            (STALE_SENTINEL, spotlight_id),
        )
        database.execute(
            "UPDATE page_fts SET content=? WHERE page_id=?", (STALE_SENTINEL, spotlight_id)
        )
        prose_id = database.execute(
            "SELECT id FROM wiki_pages WHERE page_type='repo_overview' LIMIT 1"
        ).fetchone()[0]
        database.execute(
            "UPDATE wiki_pages SET provider_name='fixture-model', model_name='original', "
            "content='Preserve this conceptual prose.', digest='Preserve this digest.', "
            "input_tokens=123, output_tokens=45, cached_tokens=6 WHERE id=?",
            (prose_id,),
        )
        prose = dict(
            database.execute("SELECT * FROM wiki_pages WHERE id=?", (prose_id,)).fetchone()
        )

    (repo / "main.py").write_text(
        "def greet(name: str, punctuation: str = '!') -> str:\n"
        "    clean = name.strip()\n"
        "    if not clean:\n"
        "        clean = 'friend'\n"
        "    return f'Hello, {clean}{punctuation}'\n"
    )
    (repo / "job_search.py").write_text("def search_jobs(query: str):\n    return [query]\n")
    _git(repo, "add", "main.py", "job_search.py")
    _git(
        repo,
        "-c",
        "user.name=RepoWise Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "change greeting and add job search",
    )
    head = _run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    source_before = {p.name: p.read_bytes() for p in repo.glob("*.py")}
    protected = [repo / "AGENTS.md", repo / ".vscode", repo / ".claude", repo / ".codex"]
    assert all(not p.exists() for p in protected)
    ws_root = tmp_path / "workspace"
    ws_root.mkdir()
    members = [RepoEntry(alias="api", path=str(repo), last_commit_at_index=base)]
    sibling = tmp_path / "unselected"
    if route == "selected":
        sibling.mkdir()
        members.append(RepoEntry(alias="unselected", path=str(sibling)))
    WorkspaceConfig(version=1, repos=members).save(ws_root)

    def fail_provider(*_args, **_kwargs):
        raise AssertionError("structural workspace update must not resolve a model provider")

    monkeypatch.setattr(
        "repowise.cli.commands.update_cmd.command.resolve_provider_or_prompt", fail_provider
    )
    selection = ["--repo", "api"] if route == "selected" else ["--workspace"]
    target = ws_root
    if route == "single":
        target, selection = repo, ["--no-workspace"]
    try:
        result = CliRunner().invoke(
            cli, ["update", str(target), *selection, mode_flag, "--no-agents"]
        )
    finally:
        release_update_lock(repo)
    assert result.exit_code == 0, result.output
    for page_id in (file_id, spotlight_id):
        page_content, fts_content = _page_and_fts_content(repo, page_id)
        assert STALE_SENTINEL not in page_content, result.output
        assert "punctuation" in page_content
        assert STALE_SENTINEL not in fts_content
        assert "punctuation" in fts_content
    with sqlite3.connect(database_path) as database:
        database.row_factory = sqlite3.Row
        assert (
            database.execute(
                "SELECT id FROM wiki_pages WHERE id='file_page:job_search.py' "
                "AND freshness_status='fresh'"
            ).fetchone()
            is not None
        )
        after = dict(
            database.execute("SELECT * FROM wiki_pages WHERE id=?", (prose_id,)).fetchone()
        )
        for field in (
            "content",
            "summary",
            "digest",
            "metadata_json",
            "provider_name",
            "model_name",
            "created_at",
            "updated_at",
            "input_tokens",
            "output_tokens",
            "cached_tokens",
        ):
            assert after[field] == prose[field]
    updated = json.loads(state_path.read_text())
    assert updated["last_sync_commit"] == head
    assert updated["last_docs_commit"] == base
    assert updated["docs_mode"] == "llm"
    assert {p.name: p.read_bytes() for p in repo.glob("*.py")} == source_before
    assert all(not p.exists() for p in protected)
    assert not (sibling / ".repowise").exists()

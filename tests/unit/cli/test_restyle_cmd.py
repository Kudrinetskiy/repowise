"""Tests for `repowise restyle` and `repowise wiki-styles` (CLI surface).

Cover the CLI's guards and the restyle-specific contract between persisted
prose, full-text search, and the repository's vector index.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from click.testing import CliRunner

from repowise.cli.commands import restyle_cmd
from repowise.cli.main import cli
from repowise.core.generation import GenerationConfig
from repowise.core.providers.llm.mock import MockProvider


def _write_state(repo: Path, state: dict) -> None:
    d = repo / ".repowise"
    d.mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text(json.dumps(state), encoding="utf-8")


def _write_config(repo: Path, cfg: dict) -> None:
    import yaml

    d = repo / ".repowise"
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.yaml").write_text(yaml.dump(cfg), encoding="utf-8")


def test_restyle_keeps_live_prose_searchable_without_reviving_deleted_files(
    monkeypatch, tmp_path: Path
) -> None:
    from repowise.cli.helpers import get_db_url_for_repo
    from repowise.core.persistence import (
        FullTextSearch,
        create_engine,
        create_session_factory,
        get_session,
        list_pages,
        upsert_repository,
    )
    from repowise.core.persistence.models import Page
    from repowise.core.persistence.vector_store import NumpyVectorStore
    from repowise.core.persistence.vector_store.numpy_store import vectors_dir
    from repowise.core.providers.embedding.base import MockEmbedder
    from repowise.core.providers.llm.base import GeneratedResponse

    (tmp_path / "main.py").write_text(
        "def greet(name: str) -> str:\n    return f'Hello, {name}'\n", encoding="utf-8"
    )
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "main.py"], check=True)
    subprocess.run(
        [
            *git,
            "-c",
            "user.name=RepoWise Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    result = CliRunner().invoke(
        cli,
        [
            "init",
            str(tmp_path),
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
    )
    assert result.exit_code == 0, result.output

    # A deterministic semantic embedder exercises actual NumPy writes without a
    # hosted provider. The CLI's keyless default intentionally writes no vectors.
    embedder = MockEmbedder()
    monkeypatch.setattr("repowise.cli.providers.build_embedder", lambda *_args: embedder)
    marker = "RestylePersistenceSentinel"
    deleted_marker = "DeletedRestyleSearchSentinel"
    deleted_id = "file_page:deleted.py"
    provider = MockProvider(
        responses=[
            GeneratedResponse(
                f"## {marker}\n\n"
                "The greeting module formats a name into a friendly message. "
                "Call greet with a string to produce the complete greeting. "
                "The function returns its result without changing external state. "
                "Its input is a name and its output is a greeting string.\n",
                100,
                50,
            )
        ]
    )

    async def verify() -> None:
        engine = create_engine(get_db_url_for_repo(tmp_path))
        store = NumpyVectorStore(vectors_dir(tmp_path), embedder)
        try:
            sf = create_session_factory(engine)
            async with get_session(sf) as session:
                repo = await upsert_repository(
                    session, name=tmp_path.name, local_path=str(tmp_path)
                )
                repo_id = repo.id
                session.add(
                    Page(
                        id=deleted_id,
                        repository_id=repo_id,
                        page_type="file_page",
                        title="Deleted module",
                        content=f"# {deleted_marker}\n\nFormer module behavior.",
                        target_path="deleted.py",
                        source_hash="deleted-source",
                        model_name="old-model",
                        provider_name="old-provider",
                        freshness_status="tombstone",
                        created_at=datetime(2020, 1, 1, tzinfo=UTC),
                        updated_at=datetime(2020, 1, 1, tzinfo=UTC),
                    )
                )
            fts = FullTextSearch(engine)
            await fts.ensure_index()
            assert not await fts.search(deleted_marker)

            config = GenerationConfig.from_repo_config(
                restyle_cmd.load_config(tmp_path), wiki_style="caveman"
            )
            await restyle_cmd._run_restyle(tmp_path, provider, config, exclude_patterns=[])

            async with get_session(sf) as session:
                rows = await list_pages(session, repo_id)
            prose_ids = {row.id for row in rows if marker in row.content}
            assert prose_ids
            assert prose_ids <= {hit.page_id for hit in await fts.search(marker)}
            assert prose_ids <= {
                hit.page_id
                for hit in await store.search(marker, limit=100)
                if marker in hit.snippet
            }
            assert next(row for row in rows if row.id == deleted_id).freshness_status == "tombstone"
            assert not await fts.search(deleted_marker)
        finally:
            await store.close()
            await engine.dispose()

    restyle_cmd.run_async(verify())


def test_wiki_styles_lists_builtins(tmp_path):
    result = CliRunner().invoke(cli, ["wiki-styles", str(tmp_path)])
    assert result.exit_code == 0
    for name in ("comprehensive", "caveman", "reference", "tutorial"):
        assert name in result.output


def test_wiki_styles_marks_current(tmp_path):
    _write_config(tmp_path, {"wiki_style": "caveman"})
    result = CliRunner().invoke(cli, ["wiki-styles", str(tmp_path)])
    assert result.exit_code == 0
    # caveman line should be flagged current
    caveman_line = next(line for line in result.output.splitlines() if "caveman" in line)
    assert "current" in caveman_line


def test_restyle_no_style_shows_current_and_options():
    """With no STYLE arg, restyle prints the current style + catalogue (no regen)."""
    runner = CliRunner()
    with runner.isolated_filesystem() as fs:
        _write_config(Path(fs), {"wiki_style": "reference"})
        result = runner.invoke(cli, ["restyle"])
    assert result.exit_code == 0
    assert "Current wiki style" in result.output
    assert "reference" in result.output
    assert "caveman" in result.output  # catalogue shown


def test_restyle_verbose_configures_cli_logging(monkeypatch, tmp_path):
    calls: list[bool] = []
    monkeypatch.setattr(
        restyle_cmd,
        "configure_cli_logging",
        lambda *, verbose=False: calls.append(verbose),
    )

    result = CliRunner().invoke(
        cli,
        ["restyle", "caveman", str(tmp_path), "--yes", "--verbose"],
    )

    assert result.exit_code == 1
    assert "No index found" in result.output
    assert calls == [True]


def test_restyle_unknown_style_errors(tmp_path):
    result = CliRunner().invoke(cli, ["restyle", "bogus", str(tmp_path)])
    # A mistyped STYLE is a usage error (Click convention: exit code 2), not a
    # generic failure — see the telemetry usage_error classification.
    assert result.exit_code == 2
    assert "Unknown style" in result.output
    assert "comprehensive" in result.output  # lists valid choices


def test_restyle_requires_index(tmp_path):
    result = CliRunner().invoke(cli, ["restyle", "caveman", str(tmp_path), "--yes"])
    assert result.exit_code == 1
    assert "No index found" in result.output


def test_restyle_refuses_repo_with_no_pages(tmp_path):
    _write_state(tmp_path, {"docs_enabled": False, "last_sync_commit": "abc"})
    result = CliRunner().invoke(cli, ["restyle", "caveman", str(tmp_path), "--yes"])
    assert result.exit_code == 1
    assert "no wiki pages to restyle" in result.output


def test_restyle_warns_but_does_not_refuse_on_stub_wiki(tmp_path):
    # Restyling a wiki with no written prose writes the subsystem pages in the
    # chosen style, so the guard must let it through after saying what it costs.
    _write_state(tmp_path, {"docs_mode": "deterministic", "last_sync_commit": "abc"})
    result = CliRunner().invoke(cli, ["restyle", "caveman", str(tmp_path), "--yes"])
    assert "no written prose yet" in result.output
    assert "no wiki pages to restyle" not in result.output


def test_restyle_known_styles_accepted_past_validation(tmp_path):
    """All four built-ins clear name validation (they fail later on no-index)."""
    for style in ("comprehensive", "caveman", "reference", "tutorial"):
        result = CliRunner().invoke(cli, ["restyle", style, str(tmp_path), "--yes"])
        # Past the unknown-style guard → fails on the missing index instead.
        assert "Unknown style" not in result.output
        assert "No index found" in result.output

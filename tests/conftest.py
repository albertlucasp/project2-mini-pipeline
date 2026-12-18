"""Shared pytest fixtures. See pipeline_helpers.py for the Workspace class."""

from pathlib import Path

import pytest

from tests.pipeline_helpers import PIPELINE_DIR, REPO_ROOT, Workspace, make_workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """A fresh copy of the sample data. The pipeline has not run yet."""
    return make_workspace(tmp_path)


@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    """The pipeline run once on the unmodified sample data.

    Module-scoped so read-only tests can share one run instead of each
    paying for a full pipeline run.
    """
    workspace = make_workspace(tmp_path_factory.mktemp("sample_run"))
    result = workspace.run_pipeline()
    return workspace, result


def _snapshot_repo_files() -> dict[Path, int]:
    return {
        path: path.stat().st_mtime_ns
        for path in PIPELINE_DIR.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


@pytest.fixture(scope="session", autouse=True)
def repo_tree_is_left_untouched():
    """Fail the run if any test created or changed a file under learning/."""
    before = _snapshot_repo_files()
    yield
    after = _snapshot_repo_files()
    touched = sorted(
        str(path.relative_to(REPO_ROOT))
        for path, mtime in after.items()
        if before.get(path) != mtime
    )
    assert not touched, f"Tests wrote into the repo tree: {touched}"

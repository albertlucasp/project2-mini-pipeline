"""Helpers for running the pipeline in an isolated workspace.

A workspace is a private copy of the sample CSVs plus its own DuckDB file and
quality report path, all under a temporary directory. The pipeline is pointed
at them with environment variables, so tests never touch the repo tree.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = REPO_ROOT / "learning" / "customer_only"
SAMPLE_DATA_DIR = PIPELINE_DIR / "data"
RUN_PIPELINE = PIPELINE_DIR / "run_pipeline.py"

SUCCESS_MESSAGE = "Pipeline completed successfully!"


@dataclass
class Workspace:
    data_dir: Path
    db_path: Path
    quality_result_path: Path

    def run_pipeline(self) -> subprocess.CompletedProcess:
        """Run run_pipeline.py against this workspace.

        stdout and stderr are merged into ``result.stdout`` so a failing test
        can show everything the pipeline printed.
        """
        env = os.environ.copy()
        env["MINI_PIPELINE_DB_PATH"] = str(self.db_path)
        env["MINI_PIPELINE_DATA_DIR"] = str(self.data_dir)
        env["MINI_PIPELINE_QUALITY_RESULT_PATH"] = str(self.quality_result_path)

        return subprocess.run(
            [sys.executable, str(RUN_PIPELINE)],
            cwd=self.data_dir.parent,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )

    def connect(self) -> duckdb.DuckDBPyConnection:
        """Open the workspace database read-only, for assertions."""
        return duckdb.connect(str(self.db_path), read_only=True)


def make_workspace(root: Path) -> Workspace:
    """Copy the sample CSVs into ``root`` and return a workspace for it."""
    data_dir = root / "data"
    shutil.copytree(SAMPLE_DATA_DIR, data_dir)
    return Workspace(
        data_dir=data_dir,
        db_path=root / "pipeline.duckdb",
        quality_result_path=root / "data_quality_result.txt",
    )

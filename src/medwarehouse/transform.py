"""Run the dbt project that turns raw posts into the dimensional model."""

import os
import subprocess
import sys
from pathlib import Path

from medwarehouse.config import Settings


def build(settings: Settings) -> None:
    """Run seeds, models, unit tests and data tests in dependency order.

    `dbt build` skips everything downstream of a failed test, so bad data does not reach the
    marts. dbt runs in its own process because it changes global logging state.
    """
    directory = str(settings.dbt_dir)
    dbt = Path(sys.executable).with_name("dbt")
    completed = subprocess.run(
        [str(dbt), "build", "--project-dir", directory, "--profiles-dir", directory],
        env={**os.environ, **settings.dbt_environment()},
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("dbt build failed. See the log above.")

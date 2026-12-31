"""Every test session gets its own database, so tests never touch the real warehouse."""

import shutil
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest

from medwarehouse.config import Settings
from tests.conftest import PROJECT_DIR


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Settings]:

    workspace = tmp_path_factory.mktemp("project")
    shutil.copytree(
        PROJECT_DIR / "dbt", workspace / "dbt", ignore=shutil.ignore_patterns("target", "logs")
    )
    admin = Settings()
    name = f"test_{uuid4().hex[:12]}"
    with psycopg.connect(**admin.connection_args(), autocommit=True) as connection:
        connection.execute(f"create database {name}")
        try:
            yield Settings(postgres_db=name, project_dir=workspace)
        finally:
            connection.execute(f"drop database {name} with (force)")

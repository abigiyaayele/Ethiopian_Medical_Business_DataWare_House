"""Every test module gets its own database, so tests never touch the real warehouse."""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

import psycopg
import pytest
from typer.testing import CliRunner

from medwarehouse import cli
from medwarehouse.config import Settings
from tests.conftest import PROJECT_DIR


@contextmanager
def temporary_database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Settings]:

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


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Settings]:
    """An empty database."""
    with temporary_database(tmp_path_factory) as empty:
        yield empty


@pytest.fixture(scope="package")
def warehouse_settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Settings]:
    """A database filled once by running the whole pipeline on the committed snapshot."""
    with temporary_database(tmp_path_factory) as settings:
        shutil.copytree(
            PROJECT_DIR / "data",
            settings.project_dir / "data",
            ignore=shutil.ignore_patterns("photos"),
        )
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(cli, "get_settings", lambda: settings)
            result = CliRunner().invoke(cli.app, ["run"])
        assert result.exit_code == 0, result.output
        yield settings


@pytest.fixture
def warehouse(warehouse_settings: Settings) -> Iterator[psycopg.Connection]:
    with psycopg.connect(**warehouse_settings.connection_args()) as connection:
        yield connection

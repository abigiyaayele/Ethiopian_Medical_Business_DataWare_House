"""Command line entry point: `medwarehouse run` executes the whole pipeline."""

import logging
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import pandas as pd
import psycopg
import typer

from medwarehouse import detect as detection
from medwarehouse import extract as extraction
from medwarehouse import load as loading
from medwarehouse import report as reporting
from medwarehouse import transform as transformation
from medwarehouse.config import get_settings
from medwarehouse.contract import ContractError

app = typer.Typer(help=__doc__, no_args_is_help=True, pretty_exceptions_show_locals=False)
logger = logging.getLogger("medwarehouse")


@app.callback()
def _configure() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@app.command()
def extract(
    channels: Annotated[list[str], typer.Argument(help="Public channel names, without @")],
    since: Annotated[datetime | None, typer.Option(help="Only posts after this date")] = None,
    limit: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:
    """Download posts from Telegram into data/landing. Needs API credentials in .env."""
    if since is not None:
        since = since.replace(tzinfo=UTC)
    try:
        for channel in channels:
            extraction.extract_channel(get_settings(), channel, since=since, limit=limit)
    except (RuntimeError, ValueError) as error:
        logger.error("%s", error)
        raise typer.Exit(1) from error


@app.command()
def detect(
    weights: Annotated[Path, typer.Option(help="YOLO weights")] = Path("yolov8s.pt"),
) -> None:
    """Find objects in data/raw/photos. Needs the `vision` extra; the result is committed."""
    settings = get_settings()
    try:
        found = detection.detect(settings.photos_dir, weights)
    except RuntimeError as error:
        logger.error("%s", error)
        raise typer.Exit(1) from error
    found.to_csv(settings.detections_file, index=False, lineterminator="\n")
    typer.echo(f"Wrote {settings.detections_file}")


@app.command()
def load() -> None:
    """Validate the files in data/raw/posts and data/landing and load them into PostgreSQL."""
    settings = get_settings()
    folders = (settings.raw_posts_dir, settings.landing_dir)
    files = [path for folder in folders for path in sorted(folder.glob("*.csv"))]
    if not files:
        logger.error("No CSV files in %s or %s", settings.raw_posts_dir, settings.landing_dir)
        raise typer.Exit(1)
    try:
        with psycopg.connect(**settings.connection_args()) as connection:  # type: ignore[arg-type]
            results = [
                loading.load_file(connection, path, max_reject_rate=settings.max_reject_rate)
                for path in files
            ]
            loading.load_detections(connection, settings.detections_file)
    except (ContractError, psycopg.OperationalError) as error:
        logger.error("%s", error)
        raise typer.Exit(1) from error
    typer.echo(pd.DataFrame(results).to_string(index=False))


@app.command()
def transform() -> None:
    """Build and test the dimensional model with dbt."""
    try:
        transformation.build(get_settings())
    except RuntimeError as error:
        logger.error("%s", error)
        raise typer.Exit(1) from error


@app.command()
def report() -> None:
    """Write reports/findings.md and its figures from the marts."""
    typer.echo(f"Wrote {reporting.write(get_settings())}")


@app.command()
def api(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Serve the API. Interactive documentation is at /docs."""
    import uvicorn  # noqa: PLC0415  (keeps the other commands fast)

    uvicorn.run("medwarehouse.api:app", host=host, port=port)


@app.command()
def dashboard(host: str = "127.0.0.1", port: int = 8501) -> None:
    """Open the Streamlit dashboard."""
    script = Path(__file__).with_name("dashboard.py")
    options = ["--server.address", host, "--server.port", str(port), "--server.headless", "true"]
    options += ["--browser.gatherUsageStats", "false"]
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(script), *options], check=True)


@app.command()
def run() -> None:
    """Load, transform and report."""
    load()
    transform()
    report()


if __name__ == "__main__":
    app()

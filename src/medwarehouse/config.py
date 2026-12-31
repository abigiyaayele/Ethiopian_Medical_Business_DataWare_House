"""Settings, read from environment variables or a local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "medwarehouse"
    postgres_password: SecretStr = SecretStr("medwarehouse")
    postgres_db: str = "medwarehouse"

    telegram_api_id: str = ""
    telegram_api_hash: SecretStr = SecretStr("")

    project_dir: Path = Path(".")
    # A load is abandoned when more than this share of a file's rows is invalid: that points to
    # a broken extract rather than a few bad posts.
    max_reject_rate: float = 0.05

    @property
    def raw_posts_dir(self) -> Path:
        return self.project_dir / "data" / "raw" / "posts"

    @property
    def photos_dir(self) -> Path:
        return self.project_dir / "data" / "raw" / "photos"

    @property
    def detections_file(self) -> Path:
        return self.project_dir / "data" / "raw" / "photo_detections.csv"

    @property
    def photo_labels_file(self) -> Path:
        return self.project_dir / "data" / "raw" / "photo_labels.csv"

    @property
    def landing_dir(self) -> Path:
        return self.project_dir / "data" / "landing"

    @property
    def dbt_dir(self) -> Path:
        return self.project_dir / "dbt"

    @property
    def reports_dir(self) -> Path:
        return self.project_dir / "reports"

    def connection_args(self) -> dict[str, str | int]:
        return {
            "host": self.postgres_host,
            "port": self.postgres_port,
            "user": self.postgres_user,
            "password": self.postgres_password.get_secret_value(),
            "dbname": self.postgres_db,
        }

    def dbt_environment(self) -> dict[str, str]:
        """Variables that dbt/profiles.yml reads, so dbt and Python share one configuration."""
        return {
            "POSTGRES_HOST": self.postgres_host,
            "POSTGRES_PORT": str(self.postgres_port),
            "POSTGRES_USER": self.postgres_user,
            "POSTGRES_PASSWORD": self.postgres_password.get_secret_value(),
            "POSTGRES_DB": self.postgres_db,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()

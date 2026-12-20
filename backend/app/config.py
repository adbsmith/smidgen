"""Settings, read from environment variables. docs/deployment.md describes each one."""
import os
from dataclasses import dataclass, field
from pathlib import Path


def _flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on")


def _text(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_text("DATA_DIR", "./data")))
    # Where the built front end is. Not there when you run the API on its own.
    static_dir: Path = field(default_factory=lambda: Path(_text("STATIC_DIR", str(Path(__file__).parent / "static"))))

    # True when people reach the app over HTTPS, so cookies are only sent that way
    force_https: bool = field(default_factory=lambda: _flag("FORCE_HTTPS"))

    mealie_url: str = field(default_factory=lambda: _text("MEALIE_URL").rstrip("/"))
    mealie_api_token: str = field(default_factory=lambda: _text("MEALIE_API_TOKEN"))

    # Barcode lookups
    open_food_facts: bool = field(default_factory=lambda: _flag("OPEN_FOOD_FACTS", True))
    fdc_api_key: str = field(default_factory=lambda: _text("FDC_API_KEY"))
    contact_email: str = field(default_factory=lambda: _text("CONTACT_EMAIL"))

    # Load the USDA foods when the database doesn't have them yet
    load_foods: bool = field(default_factory=lambda: _flag("LOAD_FOODS", True))

    # Whether this is a release, which the Dockerfile says, or built from the code
    released: bool = field(default_factory=lambda: _flag("RELEASED"))

    @property
    def database_path(self) -> Path:
        return self.data_dir / "nutrition.db"

    @property
    def mealie_configured(self) -> bool:
        return bool(self.mealie_url and self.mealie_api_token)


settings = Settings()

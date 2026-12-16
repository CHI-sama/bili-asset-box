from .paths import BUNDLE_DIR

APP_VERSION = (BUNDLE_DIR / "VERSION").read_text(encoding="utf-8").strip()

import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PROFILE_DIR = ROOT / "profile"
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"


def load_profile():
    with open(PROFILE_DIR / "profile.yaml") as f:
        return yaml.safe_load(f)


def load_cv():
    return (PROFILE_DIR / "cv.md").read_text()


def env(key, default=None):
    return os.getenv(key, default)
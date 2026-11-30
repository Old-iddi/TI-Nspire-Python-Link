import subprocess
from pathlib import Path


VERSION_PREFIX = "0.0"


def bundle_versions():
    root = Path(__file__).resolve().parents[2]
    commit_id = subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], cwd=root, text=True
    ).strip()
    return {
        "CFBundleShortVersionString": f"{VERSION_PREFIX}.{commit_id}",
        "CFBundleVersion": commit_id,
    }

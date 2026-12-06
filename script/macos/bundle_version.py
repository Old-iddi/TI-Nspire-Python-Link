import subprocess
from pathlib import Path


# Used only when the repository has no tag yet.
VERSION_PREFIX = "0.0"


def _git(*args):
    root = Path(__file__).resolve().parents[2]
    return subprocess.check_output(
        ["git", *args], cwd=root, text=True, stderr=subprocess.DEVNULL
    ).strip()


def app_version():
    """The version comes from the Git tags.

    - On a tagged commit: the tag, without a leading "v" ("v1.2" -> "1.2").
    - After a tag: the tag, the number of commits since it and the commit
      ("1.2-3-gabc1234"), as given by git describe.
    - Without any tag: VERSION_PREFIX followed by the commit ("0.0.abc1234").
    """
    try:
        described = _git("describe", "--tags")
    except subprocess.CalledProcessError:
        return f"{VERSION_PREFIX}.{_git('rev-parse', '--short', 'HEAD')}"
    return described[1:] if described[:1] in ("v", "V") else described


def bundle_versions():
    return {
        "CFBundleShortVersionString": app_version(),
        "CFBundleVersion": _git("rev-parse", "--short", "HEAD"),
    }

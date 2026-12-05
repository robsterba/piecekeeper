from pathlib import Path

_FALLBACK = ""


def get_version(candidates: list[Path] | None = None) -> str:
    """App version per the theme spec's version pipeline.

    The single-line ``VERSION`` file at the repo root is the source of truth
    (no ``v`` prefix in the file). Returns an empty string when the file is
    missing so clients can hide the version badge rather than show a guess.
    """
    if candidates is None:
        repo_root = Path(__file__).resolve().parents[3]
        candidates = [
            repo_root / "VERSION",
            Path.cwd() / "VERSION",
            Path("/app/VERSION"),  # production image layout
        ]
    for path in candidates:
        try:
            version = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if version:
            return version
    return _FALLBACK

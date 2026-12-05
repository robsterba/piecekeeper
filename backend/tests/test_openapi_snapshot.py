"""OpenAPI contract snapshot: breaking changes must show up in review.

Regenerate with `make openapi` after intentional API changes.
"""

import json
from pathlib import Path

SNAPSHOT = Path(__file__).parents[1] / "openapi.json"


def test_openapi_matches_committed_snapshot(app):
    assert SNAPSHOT.is_file(), "backend/openapi.json missing; run `make openapi`"
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == app.openapi()

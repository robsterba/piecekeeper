"""Direct service-layer unit tests (plan §9: unit tests for the service layer)."""

import uuid

from app.core.db import get_session_factory
from app.modules.workspace import service as workspace_service


async def test_revoke_invite_unknown_id_returns_false(container_url):
    factory = get_session_factory()
    async with factory() as session:
        assert await workspace_service.revoke_invite(session, uuid.uuid4()) is False

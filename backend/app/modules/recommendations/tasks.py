"""Recommendations worker task: narrative refresh via the configured LLM."""

import logging
import uuid

from app.core.db import get_session_factory
from app.core.tasks import procrastinate_app
from app.modules.recommendations import service
from app.modules.recommendations.providers import NarrativeError, configured_provider

logger = logging.getLogger(__name__)


@procrastinate_app.task(name=service.NARRATIVE_TASK, pass_context=False)
async def refresh_narrative(user_id: str) -> None:
    provider = configured_provider()
    if provider is None:
        return  # narratives disabled: nothing to do (plan §12)
    try:
        async with get_session_factory()() as session:
            await service.refresh_narrative(session, uuid.UUID(user_id), provider)
    except NarrativeError:
        # Best-effort decoration: a flaky LLM never fails the job permanently.
        logger.exception("Narrative refresh failed for user %s", user_id)

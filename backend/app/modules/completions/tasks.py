"""Completions worker tasks: photo derivative generation (plan §8)."""

import uuid

from app.core.tasks import procrastinate_app
from app.modules.completions import service


@procrastinate_app.task(name=service.PROCESS_TASK, pass_context=False)
async def process_photo(photo_id: str) -> None:
    await service.process_photo(uuid.UUID(photo_id))

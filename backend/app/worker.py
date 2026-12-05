"""Background worker application (procrastinate, Postgres-backed task queue).

Same image as the API, different entrypoint ("one image, two roles"). The
queue app and the defer helper live in ``app.core.tasks``; this module is the
worker entrypoint: it registers the task modules and exposes ``procrastinate_app``
for the CLI (``procrastinate -a app.worker.procrastinate_app worker``).
"""

from app.core.tasks import procrastinate_app, register_tasks

__all__ = ["procrastinate_app"]  # CLI: procrastinate -a app.worker.procrastinate_app

register_tasks()

"""Helpers for RQ jobs (run by ``rq worker mcp-tasks``)."""
from rq import get_current_job

from mcp import create_app, db
from mcp.main.models import Task


def set_task_progress(progress, status=None, details=None):
    job = get_current_job()
    if job:
        job.meta["progress"] = progress
        job.save_meta()
        task = db.session.get(Task, job.get_id())
        if task is None:
            return
        task.user.add_notification("task_progress", {"task_id": job.get_id(),
                                                     "progress": progress,
                                                     "status": status,
                                                     "details": details})
        if progress >= 100:
            task.complete = True
        db.session.commit()


def run_as_task(func, *args, **kwargs):
    app = create_app()
    with app.app_context():
        app.logger.info("Running task %s", func.__name__)
        try:
            func(*args, **kwargs)
            set_task_progress(100)
            app.logger.info("Task %s completed successfully", func.__name__)
        except Exception as exc:  # report every failure to the user who started the task
            db.session.rollback()
            set_task_progress(100, "failed", str(exc) or type(exc).__name__)
            app.logger.exception("%s failed due to unhandled exception", func.__name__)

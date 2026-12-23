from unittest import mock

import redis

from mcp import db
from mcp.main import tasks
from mcp.main.models import Task
from tests.conftest import make_user


class FakeJob:
    def __init__(self, job_id):
        self.id = job_id
        self.meta = {}

    def get_id(self):
        return self.id

    def save_meta(self):
        self.saved = True


def test_launch_task_records_task(app):
    user = make_user()
    with mock.patch.object(app.task_queue, "enqueue", return_value=FakeJob("job-1")) as enqueue:
        task = user.launch_task("mcp.x.task", "Doing x", 60, user_ids=[1])
    assert enqueue.call_args.kwargs == {"job_timeout": 60, "user_ids": [1]}
    db.session.commit()
    assert user.get_task_in_progress("mcp.x.task") is task
    assert user.get_tasks_in_progress() == [task]


def test_launch_task_without_redis(app):
    user = make_user()
    with mock.patch.object(app.task_queue, "enqueue", side_effect=redis.exceptions.ConnectionError):
        assert user.launch_task("mcp.x.task", "Doing x", 60) is None


def test_set_task_progress_notifies_user(app):
    user = make_user()
    db.session.add(Task(id="job-2", name="t", description="d", user=user))
    db.session.commit()
    job = FakeJob("job-2")
    with mock.patch.object(tasks, "get_current_job", return_value=job):
        tasks.set_task_progress(100, "done")
    assert job.meta["progress"] == 100
    assert db.session.get(Task, "job-2").complete
    assert user.notifications.one().get_data()["status"] == "done"


def test_set_task_progress_outside_worker_is_noop(app):
    with mock.patch.object(tasks, "get_current_job", return_value=None):
        tasks.set_task_progress(50)


def test_run_as_task_reports_failure(app):
    def boom():
        raise ValueError("kaput")

    progress = []
    with mock.patch.object(tasks, "create_app", return_value=app), \
            mock.patch.object(tasks, "set_task_progress", side_effect=lambda *a: progress.append(a)):
        tasks.run_as_task(boom)
        tasks.run_as_task(lambda: None)
    assert progress == [(100, "failed", "kaput"), (100,)]


def test_task_progress_without_job(app):
    task = Task(id="missing", name="t", description="d")
    with mock.patch.object(Task, "get_rq_job", return_value=None):
        assert task.get_progress() == 100

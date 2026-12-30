"""Cancelable, bounded jobs for timetable and service preparation."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Event, Lock
from time import monotonic
from uuid import uuid4


class Cancelled(ValueError):
    def __init__(self):
        super().__init__('已取消演算')


@dataclass
class Job:
    kind: str
    parent: object
    token: str = field(default_factory=lambda: uuid4().hex)
    state: str = 'queued'
    percent: int = 0
    stage: str = '等待演算'
    error: str = ''
    created: float = field(default_factory=monotonic)
    stop: Event = field(default_factory=Event)
    result: object = None
    future: object = None

    def status(self):
        return dict(token=self.token, state=self.state, percent=self.percent, stage=self.stage, error=self.error)


class TimetableJobs:
    def __init__(self):
        self.lock = Lock()
        self.jobs = {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='rail-timetable')
        self.latest_service = None

    def submit(self, kind, parent, work):
        with self.lock:
            for token, job in list(self.jobs.items()):
                if job.state in ('cancelled','failed') or monotonic()-job.created > 600 and job.state=='ready':
                    del self.jobs[token]
            if len(self.jobs) >= 12 or sum(job.state in ('queued','running') for job in self.jobs.values()) >= 3:
                raise ValueError('已有多個排時作業，請稍候或取消舊作業')
            job = Job(kind, parent)
            if kind != 'schedule':
                self.latest_service = job.token
            self.jobs[job.token] = job
            job.future=self.pool.submit(self.run, job, work)
            return job.status()

    def run(self, job, work):
        def progress(percent, stage):
            if job.stop.is_set():
                raise Cancelled()
            with self.lock:
                job.percent = max(job.percent, int(percent))
                job.stage = stage
        try:
            progress(1, '準備班次與路線')
            with self.lock:
                if job.stop.is_set():
                    raise Cancelled()
                job.state = 'running'
            result = work(progress)
            with self.lock:
                if job.stop.is_set():
                    raise Cancelled()
                job.result, job.state, job.percent, job.stage = result, 'ready', 100, '演算完成'
        except Exception as exc:
            with self.lock:
                job.state = 'cancelled' if job.stop.is_set() else 'failed'
                job.error = str(exc)
                job.result = None

    def find(self, token):
        job = self.jobs.get(token)
        if not job:
            raise ValueError('找不到排時作業，請重新開始')
        return job

    def status(self, token):
        with self.lock:
            return self.find(token).status()

    def cancel(self, token):
        with self.lock:
            job = self.find(token)
            job.stop.set()
            job.future.cancel()
            job.parent=None
            job.state, job.stage, job.result = 'cancelled', '已取消', None
            return job.status()

    def take(self, token, parent):
        with self.lock:
            job = self.find(token)
            if job.state != 'ready':
                raise ValueError(job.error or '排時作業尚未完成或已取消')
            del self.jobs[token]
            if job.kind != 'schedule' and (job.parent is not parent or self.latest_service != token):
                raise ValueError('班次已變更，已捨棄過期結果')
            return job.kind, job.result

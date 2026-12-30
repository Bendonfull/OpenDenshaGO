"""Bounded, cancellable local GSI preview jobs, independent of the game lock."""
import os
import math
import secrets
import threading
import time

from engine import Route
from gsi_dem import GsiCancelled, sample_gsi
from terrain_processing import samples

JOBS = {}
LOCK = threading.RLock()
ACTIVE = ('awaiting_upload', 'uploading', 'running', 'cancelling')
TTL = 600


def _job(token):
    job = JOBS.get(token)
    if job is None:
        raise ValueError('GSI 匯入已逾時或不存在，請重新預覽')
    return job


def create(data, upload=False):
    route = Route(data['route'], editing=True)
    samples(route, data.get('spacing', 25))
    max_gap = data.get('gap_fill_max_m', 300)
    if isinstance(max_gap, bool) or not isinstance(max_gap, (int, float)) or not math.isfinite(max_gap) or not 0 <= max_gap <= 300:
        raise ValueError('GSI 短缺值補點上限必須是 0～300 公尺')
    if data.get('method', 'bilinear') not in ('nearest', 'bilinear'):
        raise ValueError('不支援的取樣方式')
    if not upload and not str(data.get('path', '')).strip():
        raise ValueError('請填入 GSI ZIP／XML 或資料夾的本機完整路徑')
    with LOCK:
        now = time.monotonic()
        for token, job in list(JOBS.items()):
            if job['state'] not in ('running', 'uploading', 'cancelling') and now-job['updated'] > TTL:
                del JOBS[token]
        if sum(j['state'] in ACTIVE for j in JOBS.values()) >= 2:
            raise ValueError('已有兩件 GSI 匯入處理中，請等待完成或取消後重試')
        finished = sorted((j['updated'], t) for t, j in JOBS.items() if j['state'] not in ACTIVE)
        for _, token in finished[:-4]:
            del JOBS[token]
        token = secrets.token_urlsafe(24)
        JOBS[token] = dict(data=data, state='awaiting_upload' if upload else 'running',
                           updated=now, cancel=threading.Event(),
                           progress=dict(stage='upload' if upload else 'scan', current=''))
    if not upload:
        _launch(token, data['path'])
    return dict(token=token)


def status(token):
    with LOCK:
        job = _job(token)
        out = dict(state=job['state'], progress=dict(job['progress']))
        if job['state'] == 'done':
            out['result'] = job['result']
        if 'error' in job:
            out['error'] = job['error']
        return out


def cancel(token):
    with LOCK:
        job = _job(token)
        if job['state'] in ACTIVE:
            job['cancel'].set()
            job['state'] = 'cancelled' if job['state'] == 'awaiting_upload' else 'cancelling'
            job['updated'] = time.monotonic()
        return dict(state=job['state'])


def claim_upload(token):
    with LOCK:
        job = _job(token)
        if job['state'] != 'awaiting_upload' or time.monotonic()-job['updated'] > TTL:
            raise ValueError('GSI ZIP 上傳已使用、取消或逾時，請重新選取 ZIP')
        job['state'] = 'uploading'
        return job['data']


def fail(token, error):
    with LOCK:
        job = _job(token)
        job['state'] = 'cancelled' if job['cancel'].is_set() else 'error'
        job['error'] = str(error)
        job['updated'] = time.monotonic()
        job.pop('data', None)


def upload_finished(token, path):
    with LOCK:
        job = _job(token)
        if job['cancel'].is_set():
            raise ValueError('已取消 GSI 匯入，原路線未變更')
        job['state'] = 'running'
    _launch(token, path, remove=True)


def _launch(token, location, remove=False):
    def work():
        with LOCK:
            job = _job(token)
            data, stopped = job['data'], job['cancel']
        def progress(**fields):
            with LOCK:
                job['progress'].update(fields)
        try:
            result = sample_gsi(location, data['route'], data.get('spacing', 25),
                                data.get('method', 'bilinear'), progress, stopped.is_set,
                                data.get('gap_fill_max_m', 300))
            if remove:
                result['route']['terrain_source']['filename'] = str(data.get('filename', 'GSI_DEM.zip'))[:200]
            with LOCK:
                if stopped.is_set():
                    raise GsiCancelled()
                job.update(state='done', result=result)
        except GsiCancelled:
            with LOCK:
                job['state'] = 'cancelled'
        except Exception as exc:
            fail(token, 'GSI 匯入失敗：' + str(exc))
        finally:
            if remove:
                try:
                    os.unlink(location)
                except OSError:
                    pass
            with LOCK:
                job['updated'] = time.monotonic()
                job.pop('data', None)
    threading.Thread(target=work, name='gsi-preview', daemon=True).start()

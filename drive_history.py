"""Local SQLite records, with optional samples stored separately from list queries."""
import csv
from datetime import datetime, timezone
import io
import json
import sqlite3
from contextlib import contextmanager

FILTERS = ('route', 'train', 'direction', 'mode', 'weather', 'mission')
LIST_COLUMNS = ('id', 'run_id', 'run_number', 'finished_at', 'route', 'train', 'direction',
                'mode', 'weather', 'mission', 'result', 'summary')


class DriveHistory:
    def __init__(self, path):
        self.path = path
        with self.connection() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript("""
                CREATE TABLE IF NOT EXISTS drives (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    run_number INTEGER NOT NULL,
                    finished_at TEXT NOT NULL,
                    route TEXT NOT NULL,
                    train TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    weather TEXT NOT NULL,
                    mission TEXT NOT NULL,
                    result TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    detail TEXT
                );
                CREATE TABLE IF NOT EXISTS drive_stations (
                    id TEXT PRIMARY KEY, compact TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS drive_date ON drives(finished_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS drive_run ON drives(run_id, run_number);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=.25)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def decode(row):
        result = dict(row)
        result['summary'] = json.loads(result['summary'])
        if 'detail' in result:
            result['detail'] = json.loads(result['detail']) if result['detail'] is not None else None
        return result

    def save(self, game):
        summary = game.result_summary()
        env = game.environment
        start, end = game.route.origin, game.route.stations[-1]
        initial_weather = env.config['weather'] if env.config['enabled'] else 'clear'
        summary.update(auto_used=game.auto_used,scored=not game.auto_used,train_name=game.base_train['name'], start=start['name'] if start else '路線起點',
                       end=end['name'], duration_seconds=round(game.t, 2), safety=game.safety.system,
                       initial_weather=initial_weather, final_weather=env.weather if env.config['enabled'] else 'clear',
                       weather_history=game.driving_results.weather_history, adhesion=env.config['adhesion'],
                       initial_passengers=game.initial_passengers, final_passengers=env.passengers,
                       initial_mass_t=game.initial_mass_t,
                       final_mass_t=game.train.get('_dynamics', {}).get('mass_t',game.base_train.get('reference_mass_t')),
                       incidents=[{k: event.get(k) for k in ('id','kind','name','status','message','random')}
                                  for event in game.incidents.records if event['notified']],
                       failure=game.failure, has_detail=game.driving_results.detail)
        offset = getattr(game, 'service_result_offset', 0)
        detail = dict(stations=game.results[offset:], samples=game.driving_results.samples,
                      truncated=game.driving_results.truncated) if game.driving_results.detail else None
        values = (game.journal.session_id, game.run_id, getattr(game, 'run_number', 1),
                  datetime.now(timezone.utc).isoformat(timespec='microseconds'),
                  game.route.name, game.train_id, game.route.direction, game.mode, initial_weather,
                  game.mission['name'] if game.mission else '', 'failed' if game.failure else 'completed',
                  json.dumps(summary, ensure_ascii=False), json.dumps(detail, ensure_ascii=False) if detail is not None else None)
        with self.connection() as db:
            db.execute("""
                INSERT INTO drives VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET finished_at=excluded.finished_at,
                    result=excluded.result, summary=excluded.summary, detail=excluded.detail
            """, values)
            # Keep station-only reads independent of the size of a long run.
            if detail is None:
                db.execute('DELETE FROM drive_stations WHERE id=?',(game.journal.session_id,))
            else:
                short={k:v for k,v in detail.items() if k!='samples'}
                db.execute('INSERT OR REPLACE INTO drive_stations VALUES (?, ?)',
                           (game.journal.session_id,json.dumps(short,ensure_ascii=False)))

    def select(self, filters, *, page=None):
        terms, values = [], []
        for key in FILTERS:
            value = filters.get(key)
            if value in (None, ''):
                continue
            if key == 'mission' and value == '__free__':
                value = ''
            terms.append(key + '=?')
            values.append(value)
        where = ' WHERE ' + ' AND '.join(terms) if terms else ''
        offset = ''
        with self.connection() as db:
            sql = 'SELECT ' + ', '.join(LIST_COLUMNS) + ' FROM drives' + where + ' ORDER BY finished_at DESC, id DESC'
            if page is None:
                return [self.decode(row) for row in db.execute(sql, values)]
            offset = ' LIMIT ? OFFSET ?'
            db.execute('BEGIN')
            rows = [self.decode(row) for row in db.execute(sql + offset, [*values, 20, 20*page])]
            total = db.execute('SELECT COUNT(*) FROM drives' + where, values).fetchone()[0]
            options = {k: [row[0] for row in db.execute(f'SELECT DISTINCT {k} FROM drives ORDER BY {k}')] for k in FILTERS}
        return dict(rows=rows, total=total, options=options, page=page)

    def get(self, key, include_samples=False):
        with self.connection() as db:
            if not include_samples:
                fields=', '.join('d.'+k for k in LIST_COLUMNS)
                row=db.execute('SELECT '+fields+', s.compact AS detail FROM drives d JOIN drive_stations s ON s.id=d.id WHERE d.id=?',(key,)).fetchone()
                if row:return self.decode(row)
            # Versions before 0.4.1 have no station-only entry.
            row = db.execute('SELECT * FROM drives WHERE id=?', (key,)).fetchone()
        if not row:
            raise ValueError('找不到指定的駕駛紀錄')
        result=self.decode(row)
        if result['detail'] and not include_samples:
            del result['detail']['samples']
        return result

    def summary_csv(self, filters):
        fields = ['班次 ID','連續運轉 ID','第幾班','完成時間 UTC','路線','車型','起站','終點','方向','模式',
                  '初始天氣','結束天氣','黏著','初始乘客','結束乘客','初始總重 t','結束總重 t','保安','任務',
                  '任務結果','班次結果','舊分數','進階分數','等級','停站準點','安全','舒適','節能',
                  '連續運轉進階平均','連續運轉舊分數','駕駛秒數','公里','淨耗能 kWh','事件','任務評級','AI 延誤秒數','AI 扣分']
        rows = []
        fields.append('駕駛紀錄')
        for row in self.select(filters):
            s = row['summary']
            a = s['advanced']
            rows.append([row['id'],row['run_id'],row['run_number'],row['finished_at'],row['route'],s['train_name'],
                         s['start'],s['end'],row['direction'],row['mode'],row['weather'],s['final_weather'],
                         s['adhesion'],s['initial_passengers'],s['final_passengers'],s['initial_mass_t'],
                         s['final_mass_t'],s['safety'],row['mission'],(s['mission'] or {}).get('status'),
                         row['result'],s['legacy'],a['score'],a['grade'],*a['subscores'].values(),
                         s['cumulative']['score'],s['cumulative']['legacy'],s['duration_seconds'],
                         a['metrics']['distance_km'],a['metrics']['net_kwh'],
                         '／'.join(e['name'] for e in s['incidents']), (s['mission'] or {}).get('grade'),
                         a['metrics'].get('traffic',{}).get('seconds',0),a['metrics'].get('traffic',{}).get('penalty',0) if not s.get('auto_used') else None,'自動駕駛・不計分' if s.get('auto_used') else '手動駕駛'])
        return csv_bytes(fields, rows)

    def detail_csv(self, key):
        detail = self.get(key, include_samples=True)['detail']
        if detail is None:
            raise ValueError('此班次未啟用詳細採樣')
        keys = ('seconds','position_m','speed_kmh','limit_kmh','notch','event','station','message')
        return csv_bytes(keys, ([sample.get(key) for key in keys] for sample in detail['samples']))


def csv_bytes(header, rows):
    out = io.StringIO(newline='')
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')) else value
                         for value in row])
    return ('\ufeff' + out.getvalue()).encode('utf-8')

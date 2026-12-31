"""Route-local offline terrain and map packs. Only fixed public tile sources are used."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import struct
import tempfile
import threading
import time
import zipfile
import zlib
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from engine import Route

FORMAT = 'OpenDenshaGO-corridor-1'
SOURCES = {
    'terrain': 'Mapzen / AWS Terrain Tiles https://registry.opendata.aws/terrain-tiles/ https://github.com/tilezen/joerd/blob/master/docs/attribution.md',
    'map': 'OpenFreeMap https://openfreemap.org/ © OpenMapTiles https://openmaptiles.org/ © OpenStreetMap contributors (ODbL) https://www.openstreetmap.org/copyright',
}
MAX_ARCHIVE = 2 * 1024**3
MAX_TILE = 16_000_000
MAX_KEYS = 30000
# OpenFreeMap offline policy applies per explicit user action, including retries.
MAP_BYTES = 50_000_000
MAP_REQUESTS = 3000
USER_AGENT = 'OpenDenshaGO/0.5.0.3 (Rail simulator; user-requested offline corridor)'
KEY = re.compile(r'(13|14)/([0-9]{1,5})/([0-9]{1,5})')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def plan_route(data):
    """Use the same signed-radius geometry and projection as the cab, both directions."""
    raw = data.get('segments')
    if not isinstance(raw, list) or not raw or any(not isinstance(s, dict) for s in raw):
        raise ValueError('請先載入含有線段的路線')
    base = {k: data[k] for k in ('name','lat','lon','projection_lat','heading') if k in data}
    base['segments'] = [{k: s[k] for k in ('length','radius','heading') if k in s} for s in raw]
    route = Route(base, editing=True)
    if route.length > 10_000_000:
        raise ValueError('請分段處理超過一萬公里的路線')
    scale = 111320 * math.cos(math.radians(route.projection_lat))
    keys = {}
    # A 450 m drive-view square, plus track shifts and half the 50 m spacing.
    pad = 550
    for seg in route.segments:
        for i in range(math.ceil(seg['length']/50)+1):
            x,y,_ = route._xy(seg, min(i*50,seg['length']))
            west,east = (route.lon+(x+d)/scale for d in (-pad,pad))
            north,south = (route.lat+(y+d)/111320 for d in (pad,-pad))
            if west < -180 or east >= 180 or north > 85.051 or south < -85.051:
                raise ValueError('沿線範圍超出地圖投影範圍，請檢查起點與線形')
            for z in (13,14):
                n = 2**z
                left,right = (math.floor((v+180)/360*n) for v in (west,east))
                top,bottom = (math.floor((1-math.asinh(math.tan(math.radians(v)))/math.pi)*n/2)
                              for v in (north,south))
                for a in range(left,right+1):
                    for b in range(top,bottom+1):
                        keys.setdefault(f'{z}/{a}/{b}', None)
        if len(keys)>MAX_KEYS:
            raise ValueError('範圍超過 30,000 張圖磚，請將路線分段')
    return route.name, round(route.length,2), tuple(keys)


def inflate(raw, limit=MAX_TILE):
    stream = zlib.decompressobj(31)
    out = stream.decompress(raw, limit+1)
    if len(out)>limit or not stream.eof or stream.unused_data:
        raise ValueError('壓縮圖磚大小或格式錯誤')
    return out


def check_png(raw):
    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('地形不是有效 PNG')
    pos=8
    while pos+12<=len(raw):
        size,kind=struct.unpack_from('>I4s',raw,pos)
        end=pos+8+size
        if end+4>len(raw) or zlib.crc32(raw[pos+4:end])!=struct.unpack_from('>I',raw,end)[0]:
            raise ValueError('地形 PNG 校驗失敗')
        if pos==8 and (kind!=b'IHDR' or size!=13 or struct.unpack_from('>II',raw,16)!=(256,256)):
            raise ValueError('地形圖磚應為 256 × 256 像素')
        if kind==b'IEND' and end+4==len(raw):
            return
        pos=end+4
    raise ValueError('地形 PNG 不完整')


def check_vector(raw):
    # Tile.layers is repeated protobuf field 3, wire type 2.
    if not raw:
        raise ValueError('地圖圖磚沒有內容')
    p=0
    while p<len(raw):
        if raw[p]!=26:
            raise ValueError('地圖圖磚格式錯誤')
        p+=1
        length=0
        for shift in range(0,35,7):
            if p>=len(raw):
                raise ValueError('地圖圖層不完整')
            byte=raw[p]
            p+=1
            length|=(byte&127)<<shift
            if byte<128:
                break
        else:
            raise ValueError('地圖圖層長度錯誤')
        if not length or p+length>len(raw):
            raise ValueError('地圖圖層大小錯誤')
        p+=length


def validate(key, raw):
    if not 0<len(raw)<=MAX_TILE:
        raise ValueError('圖磚大小錯誤')
    try:
        if key.startswith('13/'):
            check_png(raw)
        else:
            check_vector(inflate(raw) if raw.startswith(b'\x1f\x8b') else raw)
    except zlib.error as exc:
        raise ValueError('壓縮圖磚損毀') from exc


class LimitReached(Exception):
    pass


class FixedRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(('https://tiles.openfreemap.org/', 'https://s3.amazonaws.com/elevation-tiles-prod/')):
            raise ValueError('不支援的圖資重新導向')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


class Source:
    """One transfer at a time. Never automatically begin a second offline download."""
    def __init__(self):
        self.opener=build_opener(FixedRedirects)
        self.template=None
        self.left=MAP_BYTES
        self.count=0

    def read(self, url, vector, limit):
        req=Request(url,headers={'User-Agent':USER_AGENT,'Accept-Encoding':'gzip' if vector else 'identity'})
        if vector and self.left<=0:
            raise LimitReached
        with self.opener.open(req,timeout=12) as response:
            available=min(limit+1,self.left) if vector else limit+1
            size=response.headers.get('Content-Length')
            if vector and size and int(size)>self.left:
                raise LimitReached
            chunks=[]
            while available:
                block=response.read(min(65536,available))
                if not block:break
                if vector:self.left-=len(block)
                available-=len(block)
                chunks.append(block)
            raw=b''.join(chunks)
            if vector and self.left==0 and not size:
                raise LimitReached
            if len(raw)>limit or (size and len(raw)!=int(size)):
                raise ValueError('圖磚過大或傳輸不完整')
            return raw

    def fetch(self,key):
        z,x,y=key.split('/')
        if z=='13':
            return self.read('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/'+key+'.png',False,MAX_TILE)
        if self.count>=MAP_REQUESTS:
            raise LimitReached
        if not self.template:
            catalog=self.read('https://tiles.openfreemap.org/planet',True,1_000_000)
            if catalog.startswith(b'\x1f\x8b'):catalog=inflate(catalog,2_000_000)
            pattern=json.loads(catalog)['tiles'][0]
            if (not pattern.startswith('https://tiles.openfreemap.org/') or
                    not all(token in pattern for token in ('{z}','{x}','{y}'))):
                raise ValueError('OpenFreeMap 圖磚網址無效')
            self.template=pattern
        self.count+=1
        return self.read(self.template.replace('{z}',z).replace('{x}',x).replace('{y}',y),True,MAX_TILE)


def filename(key):
    return 'tiles/'+key+('.png' if key.startswith('13/') else '.pbf')


class Packs:
    def __init__(self,folder,source=Source):
        self.path=Path(folder)/'tiles.sqlite3'
        self.lock=threading.RLock()
        self.source=source
        self.plans={}
        self.busy=None
        self.ready=False
        self.stop=threading.Event()

    def connect(self):
        with self.lock:
            if not self.ready:
                self.path.parent.mkdir(exist_ok=True,parents=True)
                with closing(sqlite3.connect(self.path)) as db:
                    db.execute('PRAGMA journal_mode=WAL')
                    db.execute('CREATE TABLE IF NOT EXISTS tiles(key TEXT PRIMARY KEY, sha TEXT, size INTEGER, data BLOB)')
                self.ready=True
        return sqlite3.connect(self.path,timeout=8)

    def tile(self,key):
        if not KEY.fullmatch(key) or not self.path.exists():
            return None
        with closing(self.connect()) as db:
            row=db.execute('SELECT sha,data FROM tiles WHERE key=?',(key,)).fetchone()
        if row and digest(row[1])==row[0]:
            return row[1]
        return None

    def _get(self,token):
        plan=self.plans.get(token)
        if not plan:raise ValueError('請重新檢查全線範圍')
        return plan

    def plan(self,route):
        name,length,keys=plan_route(route)
        identity=digest('\n'.join(sorted(keys)).encode())
        token=digest((name+str(length)+identity).encode())[:24]
        with self.lock:
            if token not in self.plans:
                if len(self.plans)>=16:
                    del self.plans[next(k for k in self.plans if k!=self.busy)]
                self.plans[token]=dict(token=token,name=name,length=length,keys=keys,identity=identity,
                    state='ready',message='',errors=0,current='',received=0)
        return self.status(token)

    def _stored(self,keys):
        info={}
        with closing(self.connect()) as db:
            for i in range(0,len(keys),500):
                group=keys[i:i+500]
                sql='SELECT key,size,sha FROM tiles WHERE key IN ('+','.join('?'*len(group))+')'
                for k,n,sha in db.execute(sql,group):
                    info[k]=(n,sha)
        return info

    def status(self,token):
        with self.lock:
            plan=self._get(token).copy()
            plan['other_busy']=bool(self.busy and self.busy!=token)
        keys=plan.pop('keys')
        plan.pop('identity')
        have=self._stored(keys)
        dem=sum(k.startswith('13/') for k in keys)
        heights=sum(k.startswith('13/') for k in have)
        return dict(plan,total=len(keys),done=len(have),dem=dem,heights=heights,
                    maps=len(keys)-dem,vectors=len(have)-heights,size=sum(n for n,_ in have.values()))

    def start(self,token,layer='both'):
        if layer not in ('both','terrain','map'):raise ValueError('請選擇下載項目')
        with self.lock:
            plan=self._get(token)
            if self.busy:raise ValueError('另一項環境作業進行中')
            self.busy=token
            self.stop.clear()
            plan.update(state='running',current='',errors=0,received=0,message='')
            threading.Thread(target=self._run,args=(plan,layer),daemon=True,name='offline-corridor').start()
        return self.status(token)

    def pause(self,token):
        with self.lock:
            if self.busy==token and self._get(token)['state']=='running':
                self.stop.set()
                self._get(token)['state']='pausing'
        return self.status(token)

    def _run(self,plan,layer):
        state,message='done','所選項目已備妥'
        try:
            source=self.source()
            keys=plan['keys']
            have=self._stored(keys)
            blocked=set()
            consecutive={'terrain':0,'map':0}
            last=''
            with closing(self.connect()) as db:
                for key in keys:
                    if self.stop.is_set():break
                    kind='terrain' if key.startswith('13/') else 'map'
                    if key in have or kind in blocked or layer not in ('both',kind):continue
                    with self.lock:plan['current']=key
                    try:
                        raw=source.fetch(key)
                        validate(key,raw)
                    except LimitReached:
                        blocked.add(kind)
                        state,message='batch','本批地圖已達下載上限，請按「下載下一批」'
                        continue
                    except Exception as exc:
                        last=('地形' if kind=='terrain' else '地圖')+' '+key+' · '+str(exc)[:160]
                        if isinstance(exc,HTTPError):exc.close()
                        consecutive[kind]+=1
                        with self.lock:
                            plan['errors']+=1
                            plan['message']=last
                        if consecutive[kind]>=3 or getattr(exc,'code',0) in (401,403,429,503):
                            blocked.add(kind)
                        continue
                    consecutive[kind]=0
                    with db:
                        db.execute('INSERT OR REPLACE INTO tiles VALUES(?,?,?,?)',
                                   (key,digest(raw),len(raw),raw))
                    with self.lock:plan['received']+=len(raw)
            if self.stop.is_set():
                state,message='paused','已暫停，已完成的圖磚會保留'
            elif last:
                state,message='incomplete','仍有缺圖，請稍後續傳。'+last
        except Exception as exc:
            state,message='error','環境下載停止。'+str(exc)[:180]
        finally:
            with self.lock:
                plan.update(state=state,message=message,current='')
                self.busy=None

    def export_info(self,token):
        with self.lock:plan=self._get(token)
        have=self._stored(plan['keys'])
        if not have:raise ValueError('尚無已下載的環境資料')
        rows=[dict(key=k,bytes=have[k][0],sha256=have[k][1]) for k in plan['keys'] if k in have]
        if sum(r['bytes'] for r in rows)+len(rows)*400+4096>MAX_ARCHIVE:
            raise ValueError('環境包超過 2 GiB，請分段匯出')
        return dict(format=FORMAT,route=plan['name'],coverage=plan['identity'],sources=SOURCES,
                    exported=time.strftime('%Y-%m-%d'),expected=len(plan['keys']),tiles=rows)

    def export(self,manifest,out):
        # Forward-only ZIP so a long route never becomes one large in-memory blob.
        with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as archive,closing(self.connect()) as db:
            archive.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False).encode('utf8'))
            for row in manifest['tiles']:
                raw=db.execute('SELECT data FROM tiles WHERE key=?',(row['key'],)).fetchone()[0]
                if digest(raw)!=row['sha256']:raise ValueError('讀取時圖磚已變更，請重試')
                archive.writestr(filename(row['key']),raw)

    def _read_zip(self,plan,tmp):
        with zipfile.ZipFile(tmp) as archive:
            members=archive.infolist()
            if len(members)>len(plan['keys'])+1 or len(set(archive.namelist()))!=len(members):
                raise ValueError('環境包項目重複或過多')
            if any(m.compress_type!=zipfile.ZIP_STORED or m.flag_bits&1 for m in members):
                raise ValueError('請使用程式直接匯出的環境包')
            if archive.getinfo('manifest.json').file_size>8_000_000:
                raise ValueError('環境清單過大')
            meta=json.loads(archive.read('manifest.json'))
            if meta['format']!=FORMAT or meta['coverage']!=plan['identity']:
                raise ValueError('環境包與目前路線範圍不同，請先載入對應的路線 JSON')
            items=meta['tiles']
            if not isinstance(items,list) or not items or len(items)+1!=len(members):
                raise ValueError('環境包清單不完整')
            remaining=set(plan['keys'])
            with closing(self.connect()) as db,db:
                for row in items:
                    key=row['key']
                    if key not in remaining:raise ValueError('環境包包含重複或範圍外的圖磚')
                    remaining.remove(key)
                    file=archive.getinfo(filename(key))
                    if file.file_size!=row['bytes'] or not 0<file.file_size<=MAX_TILE:
                        raise ValueError('環境包圖磚大小錯誤')
                    raw=archive.read(file)
                    if digest(raw)!=row['sha256']:raise ValueError('環境包校驗失敗，原資料已保留')
                    validate(key,raw)
                    db.execute('INSERT OR IGNORE INTO tiles VALUES(?,?,?,?)',(key,digest(raw),len(raw),raw))

    def receive(self,token,stream,size):
        if not 0<size<=MAX_ARCHIVE:raise ValueError('環境包大小上限為 2 GiB')
        with self.lock:
            plan=self._get(token)
            if self.busy:raise ValueError('請等候目前環境作業完成')
            self.busy=token
            plan.update(state='importing',current='',message='正在驗證環境包',errors=0,received=0)
        try:
            with tempfile.TemporaryFile() as temp:
                while size:
                    chunk=stream.read(min(size,512*1024))
                    if not chunk:raise ValueError('環境包上傳中斷')
                    temp.write(chunk)
                    size-=len(chunk)
                temp.seek(0)
                self._read_zip(plan,temp)
            with self.lock:plan.update(state='done',message='已匯入本機，缺少的圖磚可另行續傳')
        except Exception as exc:
            with self.lock:plan.update(state='error',message='匯入失敗，未覆寫本機資料')
            if isinstance(exc,ValueError):raise
            raise ValueError('環境包格式錯誤或無法寫入：'+str(exc)[:140]) from exc
        finally:
            with self.lock:self.busy=None
        return self.status(token)

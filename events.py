"""Bounded per-service event journal. Sound/announcements never drive physics."""
from collections import deque
import copy
import math
import re
import uuid

ANNOUNCEMENT_KINDS = ('departed', 'approaching', 'approaching_pass', 'arrived', 'passed', 'missed', 'closed', 'completed', 'failed', 'emergency')

def audio_path(value):
    if value in (None, ''): return ''
    if not isinstance(value, str) or len(value)>240 or not re.fullmatch(r'audio/[\w ./-]+\.(?:wav|mp3|ogg)', value, re.I) or '..' in value.split('/'):
        raise ValueError('音檔請使用 audio/ 內的 WAV、MP3 或 OGG 相對路徑')
    return value

def validate_announcements(value, station=False):
    if value is None: return {}
    if not isinstance(value, dict): raise ValueError('廣播設定必須為物件')
    result={}
    if not station:
        if 'enabled' in value:
            if not isinstance(value['enabled'], bool): raise ValueError('廣播開關必須為布林值')
            result['enabled']=value['enabled']
        if 'language' in value:
            if value['language'] not in ('zh-TW','ja-JP','en-US'): raise ValueError('不支援的廣播語言')
            result['language']=value['language']
        if 'approach_distance_m' in value:
            x=value['approach_distance_m']
            if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not 50<=x<=5000:
                raise ValueError('進站廣播距離必須介於 50～5000 m')
            result['approach_distance_m']=float(x)
    messages=value.get('messages',{})
    if not isinstance(messages,dict): raise ValueError('廣播內容必須為物件')
    result['messages']={}
    for key, message in messages.items():
        if key not in ANNOUNCEMENT_KINDS: raise ValueError('不支援的廣播事件：'+str(key))
        if not isinstance(message,dict): raise ValueError('廣播項目必須為物件')
        item={}
        if 'text' in message:
            if not isinstance(message['text'],str) or len(message['text'])>500: raise ValueError('廣播文字最多 500 字')
            item['text']=message['text']
        if message.get('audio'): item['audio']=audio_path(message['audio'])
        result['messages'][key]=item
    return result

class EventJournal:
    def __init__(self, capacity=256):
        self.session_id=uuid.uuid4().hex
        self.seq=0
        self.events=deque(maxlen=capacity)
    def emit(self, kind, elapsed, position, **data):
        self.seq+=1
        event=dict(session_id=self.session_id,seq=self.seq,type=kind,elapsed=round(elapsed,3),s=round(position,3),**copy.deepcopy(data))
        self.events.append(event)
        return event
    def read(self, session_id='', after=0):
        if not isinstance(after,int) or after<0: raise ValueError('事件游標必須為非負整數')
        oldest=self.events[0]['seq'] if self.events else self.seq+1
        reset=session_id!=self.session_id or after>self.seq
        dropped=not reset and after<oldest-1
        # Reconnect/reload starts at current state; never replay old door/horn cues.
        events=[] if reset or dropped else [copy.deepcopy(e) for e in self.events if e['seq']>after]
        return dict(session_id=self.session_id,seq=self.seq,reset=reset,dropped=dropped,events=events)

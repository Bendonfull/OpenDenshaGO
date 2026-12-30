"""Live station orders. No order can authorize movement past a merge lock."""
from traffic_dispatch import HEADWAY

def target(a):
    m=a.motion
    if m.status in ('terminal','finished') or m.yard:return None
    if m.status=='dwell':return m.index-1
    return next((j for j in range(m.index,len(a.schedule)-1) if a.schedule[j][1]),None)


def info(a):
    i=target(a)
    if i is None:return
    m=a.motion
    return dict(index=i,station=a.schedule[i][-1],siding=i+a.first in a.sidetrack,
                seconds=m.order_seconds if m.order_at==i else 0,priority=m.yield_to)


def issue(world,request):
    if world.game.done:raise ValueError('本班已結束')
    key=request.get('train')
    a=next((a for w in (world,world.other) if w for a in w.services if a.name==key),None)
    if not a:raise ValueError('查無班次')
    i=target(a)
    if i is None or request.get('index')!=i:raise ValueError('待命站已變更，請重新選擇')
    n=request.get('seconds')
    if type(n)!=int or not 0<=n<=1800:raise ValueError('請輸入 0 至 1800 的整數秒')
    m=a.motion
    m.order_at=i
    m.order_seconds=n
    m.order_until=max(a.world.now,m.release)+n if n and m.status=='dwell' else 0
    if m.status=='dwell':m.control='調度延停' if n else '停站'
    a.world.dispatch_log(a.name+' · '+a.schedule[i][-1]+(f' 延停 {n} 秒' if n else ' 撤銷延停'))


def manual(a,now):
    m=a.motion
    if m.status!='dwell' or not m.order_seconds or m.order_at!=m.index-1:return False
    if not m.order_until:m.order_until=m.release+m.order_seconds
    if now<m.order_until-1e-8:
        m.control='調度延停'
        return True
    m.order_seconds=0
    m.order_until=0
    return False


def passing(w,a,occupied,speeds):
    """Commit one actual approach at a time. The rear cab must pass the
    leading cab on another rail. A stalled approach expires after 90 s."""
    m=a.motion
    if not w.overtake or m.status!='dwell' or w.now<0:return False
    i=a.first+m.index-1
    st=w.game.route.stations[i]
    if m.pass_at!=i:
        m.pass_at=i
        m.yield_to=None
        m.served=[]
        m.expired=[]
    pos=m.s-a.length/2
    if m.yield_to is not None:
        key=m.yield_to
        row=next((r for r in occupied if r[2]==key),None)
        if row and row[1]>=m.s:
            m.served.append(key)
            if key=='':w.passes+=1
            else:w.ai_passes+=1
            w.dispatch_log(st['name']+' · '+(key or '本車')+' 已追越 '+a.name)
            m.yield_to=None
        elif not row or w.now>=m.yield_until:
            m.expired.append(key)
            m.yield_to=None
        else:
            m.control='待避 '+(key or '本車')
            return True
    # Only the closest through movement can claim the next slot. A
    # same-platform follower or another stopper cannot claim a pass.
    for nose,rear,key in occupied:
        if nose>m.s+1 or rear>pos or key==a.name:continue
        if key in m.served or key in m.expired:return False
        v=speeds[key]
        if v<1 or nose<pos-min(1600,v*55):continue
        if key:
            b=w.traffic_service(key)
            if not b.first<=i<b.end or b.schedule[i-b.first][1]:continue
            if b.tracks[i]==a.tracks[i]:continue
        elif st['stop_enabled']:continue
        m.yield_to=key
        m.yield_until=max(m.release,w.now)+90
        m.control='待避 '+(key or '本車')
        w.dispatch_log(st['name']+' · '+a.name+' 讓行 '+(key or '本車'))
        return True
    return False

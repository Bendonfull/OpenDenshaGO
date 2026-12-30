"""Service path movement limits from live signals and active operational events."""
from dynamic_signals import MAIN_TYPES


class MovementAuthority:
    def __init__(self,game,config):
        self.game,self.config=game,config
        self.last_main=None
        self.captured={}
        self.crossed={o['id'] for o in game._signal_controller.main if o['s']<=game.s}

    def capture_signals(self, signals):
        self.captured={o['id']:dict(o,aspect=o.get('protection_aspect',o['aspect'])) for o in signals if o['kind']=='signal' and o['type'] in MAIN_TYPES}

    def constraints(self,signals):
        g=self.game
        targets=[]
        for e in g.route.speed_events(g.train):
            if e['s']>=g.s and not e['release']:
                targets.append(dict(id='speed:'+str(e['s']),s=e['s'],speed=e['limit'],kind='temporary_limit' if e.get('temporary') else 'speed',name='臨時限速' if e.get('temporary') else '永久／曲線限速'))
        self.capture_signals(signals)
        for o in self.captured.values():
            # Passed signals turn red for our own occupancy. They do not revoke
            # an authority which was valid at the instant of passage.
            if o['s']<g.s-1e-7 or o['id'] in self.crossed:continue
            aspect=o['aspect']
            speed=0. if aspect in ('red','off') else self.config['aspect_speeds'].get(aspect,g.train['vmax'])
            if speed<g.train['vmax']:
                targets.append(dict(id=o['id'],s=o['s'],speed=speed,kind='signal',name=o['name']+('（無有效指示）' if aspect=='off' else ''),aspect=aspect))
        traffic=getattr(g,'world',None)
        if traffic and not g.reverse and traffic.target():
            targets.append(traffic.target())
        obstruction=g.incidents.obstruction()
        if obstruction:targets.append(dict(id=obstruction['id'],s=obstruction['s'],speed=0.,kind='obstruction',name='軌道異物'))
        targets.append(dict(id='route_end',s=g.route.length,speed=0.,kind='route_end',name='路線端點止擋'))
        return sorted(targets,key=lambda t:t['s'])

    def code_limit(self):
        if self.last_main is None:return self.game.train['vmax']
        return self.config['aspect_speeds'].get(self.last_main['aspect'],self.game.train['vmax'])

    def crossed_stop(self,old,new):
        if new<old:
            self.crossed.difference_update(o['id'] for o in self.captured.values() if new<o['s']<=old)
            self.last_main=None
            return None
        violation=None
        for o in sorted(self.captured.values(),key=lambda x:x['s']):
            if old<=o['s']<=new and o['id'] not in self.crossed and new>old:
                self.crossed.add(o['id']);self.last_main=dict(o)
                if o['aspect'] in ('red','off'):violation=o
        return violation

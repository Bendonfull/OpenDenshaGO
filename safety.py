"""ATS-S / ATS-P / ATC / ATP simplified, session-scoped train protection.

Includes the interlocking stop authority. Driver commands are never used to clear a protection
brake. Reading state never advances acknowledgement timers or generates events.
"""
from bisect import bisect_left
import math
from safety_profiles import resolved_settings,validate_train,recommended
from safety_patterns import SafetyPatterns
from movement_authority import MovementAuthority


class SafetyController:
    def __init__(self,game):
        self.game=game;self.config=resolved_settings(game.route.data,game.train);self.system=self.config['system']
        self.supported=validate_train(self.config,game.train)
        self.enabled=self.system!='off'
        self.brake_level=0;self.emergency=False;self.reason='';self.status='off' if not self.enabled else 'normal'
        self.permitted=game.limit();self.target=None;self.targets=[];self.revision=0
        self.ack_target=None;self.ack_deadline=None;self.acknowledged=set()
        self.interventions=0;self.emergency_interventions=0;self.last_reason=''
        self.authority=MovementAuthority(game,self.config)
        self.patterns=SafetyPatterns(game.route,game.train,self.config) if self.enabled else None
        self.last_refresh=-1.;self.signature=None;self.signals=[]
        self.beacon_memory={};self.last_beacon=None
        if self.enabled:self.refresh(force=True)

    def refresh(self,force=False):
        g=self.game
        signature=(getattr(getattr(g,'world',None),'revision',0),g.incidents.revision,g.index,g.doors,g.reverse,g.emergency,g.release,
                   tuple(sorted(getattr(g,'signal_overrides',{}).items())),
                   tuple(sorted(getattr(g,'signal_override_until',{}).items())))
        if force or signature!=self.signature or g.t-self.last_refresh>=.1-1e-9:
            self.signals=g._signal_controller.evaluate(g,all_objects=True)
            live=self.authority.constraints(self.signals)
            if self.system=='ATS-P':
                # A virtual update beacon is generated upstream of each target,
                # far enough for this train's design braking distance. It is
                # re-read in the approach zone (simplified renewal beacons).
                vmax=g.train['vmax']/3.6
                approach=max(self.config['beacon_distance_m'],vmax*vmax/(1.5*g.train['brake'])+vmax*self.config['reaction_seconds']+50)
                active={t['id'] for t in live}
                self.beacon_memory={k:v for k,v in self.beacon_memory.items() if k in active and v['s']>=g.s}
                for t in live:
                    if 0<=t['s']-g.s<=approach:
                        if t['id'] not in self.beacon_memory:self.last_beacon=dict(id=t['id'],s=max(0,t['s']-approach),target=t['name'])
                        self.beacon_memory[t['id']]=t
                self.targets=sorted(self.beacon_memory.values(),key=lambda t:t['s'])
            else:self.targets=live
            self.acknowledged.intersection_update(t['id'] for t in self.targets if t['speed']==0)
            self.signature=signature;self.last_refresh=g.t;self.revision+=1
        current=min(g.limit(),self.authority.code_limit())
        if g.reverse:
            # R is low-speed positioning only. A forward stop cannot be erased
            # by reversing; latched emergencies retain their reset conditions.
            self.permitted=min(5.,current);self.target=None
        else:
            self.permitted,self.target=self.patterns.envelope(g.s,current,self.targets)
            if self.system=='ATC':self.permitted=math.floor(self.permitted/5)*5

    def _emergency(self,reason):
        if not self.emergency:
            self.emergency=True;self.emergency_interventions+=1
            self.game.emit('safety.emergency',system=self.system,message=reason)
        self.reason=reason;self.status='emergency';self.brake_level=8

    def step(self):
        if not self.enabled:return
        g=self.game;self.refresh()
        speed=g.v*3.6
        if self.emergency:self.status='emergency';self.brake_level=8;return
        if self.system=='ATS-S':
            if g.doors:
                self.ack_target=self.ack_deadline=None;self.brake_level=0
                self.status='normal';self.reason='車門開啟，等待發車；停止位置防護保持有效';return
            stop=next((t for t in self.targets if t['speed']==0 and 0<=t['s']-g.s<=max(self.config['beacon_distance_m'],g.v*self.config['ack_seconds']+10)),None)
            if stop and stop['id'] not in self.acknowledged:
                if self.ack_target!=stop['id']:
                    self.ack_target=stop['id'];self.ack_deadline=g.t+self.config['ack_seconds']
                    g.emit('safety.warning',system=self.system,message='ATS-S 警報，請在時限內按 K 確認')
                if g.t>=self.ack_deadline:
                    self._emergency('ATS-S 確認逾時');return
                self.status='acknowledge';self.reason='ATS-S 警報，請按 K 確認；確認不代表准許越紅燈'
            else:
                self.ack_target=self.ack_deadline=None;self.status='normal';self.reason='ATS-S 位置防護監控中'
            self.brake_level=0
            guard=next((t for t in self.targets if t['speed']==0 and 0<=t['s']-g.s<=self.config['stop_margin_m']),None)
            if guard:
                if speed>.1:self._emergency(guard['name']+'：ATS-S 停止位置防護')
                else:self.brake_level=8;self.status='hold';self.reason=guard['name']+'：停止位置保持制動'
            return
        # ATS-P receives refreshed virtual-beacon information in the approach
        # zone, then continuously supervises the held pattern. ATC/ATP use the
        # live continuous channel. This prototype creates beacons automatically.
        over=speed-self.permitted
        reason=(self.target['name'] if self.target else '目前容許速度')
        if over>=self.config['emergency_margin_kmh']:
            self._emergency(reason+'：超過緊急制動曲線');return
        if self.permitted<=.01:
            # Speed tolerances must never permit repeated full-power/B8 creep through
            # a zero-speed endpoint. Keep B8 through the complete stop.
            previous=self.status
            self.brake_level=8;self.status='hold' if speed<=.1 else 'service'
            if self.status=='service' and previous!='service':
                self.interventions+=1;g.emit('safety.service_brake',system=self.system,message=reason+'：停止位置制動')
            self.reason=reason+'：停止位置保持制動';return
        previous=self.status
        if over>=self.config['service_margin_kmh'] or self.brake_level and over>self.config['release_margin_kmh']:
            self.brake_level=8;self.status='service';self.reason=reason+'：保安常用制動 B8'
            if previous!='service':
                self.interventions+=1;g.emit('safety.service_brake',system=self.system,message=self.reason)
        else:
            self.brake_level=0
            self.status='warning' if over>=self.config['warning_margin_kmh'] else 'normal'
            self.reason=reason+('：接近／超過容許速度，請減速' if self.status=='warning' else '：監控中')
            if self.status=='warning' and previous!='warning':g.emit('safety.warning',system=self.system,message=self.reason)

    def observe_unprotected_move(self, new):
        # Check at the crossing, using aspects before our occupancy changes them.
        game = self.game
        old = game.s
        low, high = sorted((old, new))
        signals = game._signal_controller
        positions = signals.main_positions
        first = bisect_left(positions, low)
        if new == old or first == len(positions) or positions[first] > high:
            return
        self.authority.capture_signals(signals.evaluate(game, all_objects=True))
        bad = self.authority.crossed_stop(old, new)
        if bad:
            game.emit('safety.signal_violation', system=self.system, message=bad['name'])

    def after_move(self,old):
        if not self.enabled:return
        bad=self.authority.crossed_stop(old,self.game.s)
        if bad:
            self.last_reason='passed_stop'
            self.game.emit('safety.signal_violation',system=self.system,message=bad['name'])
            self._emergency(bad['name']+'：越過停止／熄燈號誌')

    def confirm(self):
        g=self.game
        if not self.enabled:return '本路線未啟用保安系統'
        self.refresh(force=True)
        if self.emergency:
            if g.v>.001:return '保安緊急制動鎖定；請先完全停車'
            if g.notch>0:return '復歸前請把駕駛手把置於 N 或制動檔'
            # A passed red/off signal is not made safe by its own occupancy or
            # the incident's pass-to-clear rule. Restart the service in this case.
            if self.last_reason=='passed_stop':return '已越過停止號誌；請重新開始班次，K 不授予越紅燈許可'
            stop=next((t for t in self.targets if t['speed']==0 and 0<=t['s']-g.s<=self.config['stop_margin_m']+.1),None)
            if stop:return '前方停止／無有效指示尚未解除，保持制動'
            self.emergency=False;self.brake_level=0;self.ack_deadline=None
            if self.ack_target:self.acknowledged.add(self.ack_target)
            self.ack_target=None;self.status='normal';self.reason='保安制動已復歸，請依容許速度行駛'
            g.emit('safety.reset',system=self.system,message=self.reason)
            return self.reason
        if self.ack_target:
            self.acknowledged.add(self.ack_target);self.ack_target=self.ack_deadline=None
            self.status='normal';self.reason='ATS 警報已確認，仍須在紅燈／異物前停車'
            g.emit('safety.acknowledged',system=self.system,message=self.reason)
            return self.reason
        return '保安監控正常；常用制動在降回解除曲線後自動解除'

    def state(self,curve=True):
        g=self.game
        target=dict(self.target,distance=self.target['s']-g.s) if self.target else None
        stops=[t for t in self.targets if t['speed']==0 and t['s']>=g.s]
        end=stops[0] if stops else None
        points=[]
        if curve and self.enabled:
            horizon=min(5000.,max(500.,(target['distance']+100) if target else 1000.))
            if end:horizon=min(horizon,max(0,end['s']-g.s))
            for i in range(41):
                s=min(g.route.length,g.s+horizon*i/40)
                limit=min(g.route.train_speed_limit(s,g.train),self.authority.code_limit())
                value,_=self.patterns.envelope(s,limit,self.targets)
                if self.system=='ATC':value=math.floor(value/5)*5
                points.append(dict(distance=s-g.s,speed=round(value,2)))
        return dict(system=self.system,enabled=self.enabled,status=self.status,reason=self.reason,
                    profile_mode=self.config['profile_mode'],aspect_speeds=self.config['aspect_speeds'],
                    operator=g.train.get('safety_preset',{}).get('operator','共用遊戲設定'),
                    permitted_kmh=round(self.permitted,2),target=target,
                    authority=None if end is None else dict(end,distance=end['s']-g.s),
                    safety_brake_level=self.brake_level,safety_emergency=self.emergency,
                    ack_remaining=None if self.ack_deadline is None else max(0,self.ack_deadline-g.t),
                    acknowledged=bool(self.acknowledged),interventions=self.interventions,
                    emergency_interventions=self.emergency_interventions,curve=points,
                    last_beacon=self.last_beacon,
                    recommended=recommended(g.train_id),supported=self.supported)

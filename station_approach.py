"""Position-based station caution plans; no driving commands or route mutations."""
import bisect
import math
from braking import resistance
from safety_patterns import SafetyPatterns
from environment import traction_acceleration, at_position


class StationApproaches:
    def __init__(self, route, train):
        self.route, self.train = route, train
        self.config = route.safety_config
        self.patterns = None
        self.cache = {}

    def for_station(self, index):
        r, t = self.route, self.train
        if not 0 <= index < len(r.stations) or not r.stations[index]['stop_enabled']:
            return None
        previous = next((i for i in range(index-1, -1, -1) if r.stations[i]['stop_enabled']), -1)
        # Stop/skip/temporary-hold events may change which station starts this leg.
        key = index, previous
        if key in self.cache:
            return self.cache[key]
        origin = r.stations[previous] if previous >= 0 else r.origin
        begin = origin['center']+t['length']/2 if origin else t['length']
        station = r.stations[index]
        stop = station['center']+t['length']/2
        if stop <= begin or stop > r.length:
            return None
        if self.patterns is None:
            self.patterns = SafetyPatterns(r, t, self.config)
        p = self.patterns
        xs,caps,grades,distances,weights=self.geometry(p,begin,stop)
        lamps = sorted(('yellow', 'double_yellow', 'yellow_green'),
                       key=lambda a: self.config['aspect_speeds'][a], reverse=True)
        platform = float(station['platform']) if station.get('platform') not in (None,'') else t['length']+2*r.door_margins['simple']
        entry = max(begin, station['center']-platform/2-max(30., t['length']*.25))
        lowest = self.config['aspect_speeds'][lamps[-1]]
        target = dict(s=stop, speed=0.)
        live=t.get('_dynamics_plan',{}).get('live')
        if live:
            # The live signal only needs to know which lamp speeds are
            # reachable. The editor and timetable still compute the exact peak.
            threshold=self.config['aspect_speeds'][lamps[0]]+.5
            peak=self._live_peak(p,xs,grades,distances,caps,entry,lowest,threshold)
        else:
            energies=[p.energy[i]+(p.energy[i+1]-p.energy[i])*fraction for i,fraction in weights]
            brakes=[at_position(t,x)['brake'] for x in xs]
            reachable = [0.]
            for i, (a, b) in enumerate(zip(xs, xs[1:])):
                v = reachable[-1]
                grade=grades[i];ds=distances[i]
                traction = traction_acceleration(at_position(t,(a+b)/2),v)
                accel = traction-resistance(v)-9.81*grade
                reachable.append(min(caps[i+1], math.sqrt(max(0., v*v+2*accel*ds))))
            braking = p.allowed_many(xs, target,energies,brakes)
            entry_target = dict(s=entry, speed=lowest)
            entry_braking=p.allowed_many(xs,entry_target,energies,brakes)
            for i,x in enumerate(xs):
                if x<entry:braking[i]=min(braking[i],entry_braking[i])
            peak = min(t['vmax'],r.global_limit,max(min(v*3.6, cap*3.6, limit) for v, cap, limit in zip(reachable, caps, braking)))
        # Skip codes above attainable speed. Equal speed codes need only one head.
        selected, used = [], set()
        for lamp in lamps:
            speed = self.config['aspect_speeds'][lamp]
            if speed < peak-.5 and speed not in used:
                selected.append(lamp);used.add(speed)
        if not selected:
            selected = [lamps[-1]]

        def crossing(speed, inner):
            end=bisect.bisect_left(xs,inner['s'])
            if live:
                # Exclude the suffix that cannot reach this lamp even with
                # the smallest reaction reserve. On a steep descent the work
                # need not be monotone, so use max brake * distance instead.
                energy=p.energy
                grid=energy.grid
                minimum=min(energy.raw,energy.cap+energy.slope)*p.design_ratio
                v=speed/3.6
                needed=(v*v-(inner['speed']/3.6)**2)/2 + v*minimum*p.config['reaction_seconds']
                if minimum+grid.min_grade_work>0:
                    limit=p.at(inner['s'])-needed
                    def possible(x):return p.at(x)<=limit+1e-7
                else:
                    limit=grid.at(grid.distance,inner['s'])-needed/(energy.brake*p.design_ratio)
                    def possible(x):return grid.at(grid.distance,x)<=limit+1e-7
                lo,hi=0,end
                while lo<hi:
                    mid=(lo+hi)//2
                    if possible(xs[mid]):lo=mid+1
                    else:hi=mid
                right=xs[lo] if lo<end else inner['s']
                value=p.allowed(right,inner)
                for i in range(lo-1,-1,-1):
                    left=xs[i]
                    prev=p.allowed(left,inner)
                    if prev>=speed and value<speed:
                        return left+(right-left)*(prev-speed)/max(1e-12,prev-value)
                    right,value=left,prev
                return begin
            points=xs[:end]+[inner['s']]
            values=p.allowed_many(points,inner,energies[:end]+[p.at(inner['s'])],brakes[:end]+[at_position(t,inner['s'])['brake']])
            for i in range(len(points)-2, -1, -1):
                if values[i]>=speed and values[i+1]<speed:
                    f=(values[i]-speed)/max(1e-12,values[i]-values[i+1])
                    return points[i]+f*(points[i+1]-points[i])
            return begin

        stages=[dict(aspect=selected[-1],speed_kmh=self.config['aspect_speeds'][selected[-1]],s=entry)]
        for lamp in reversed(selected[:-1]):
            inner=stages[-1]
            position=crossing(self.config['aspect_speeds'][lamp],dict(s=inner['s'],speed=inner['speed_kmh']))
            stages.append(dict(aspect=lamp,speed_kmh=self.config['aspect_speeds'][lamp],s=position))
        stages.reverse()
        result = dict(station=station['name'], station_index=index, previous_stop_s=begin,
                      stop_s=stop, available_m=stop-begin, peak_kmh=peak, stages=stages)
        if live:result['peak_lower_bound']=True
        self.cache[key] = result
        return result

    def _live_peak(self,p,xs,grades,distances,caps,entry,lowest,threshold):
        # Prove that all lamps are needed even for a fully loaded train
        # in the worst adhesion. Cache that proof, never a stale aspect.
        from environment import effective_dynamics
        views=self.train['_dynamics_plan']['trains']
        grid=p.energy.grid
        key=(xs[0],xs[-1],entry,lowest,threshold)
        if key not in grid.peak_bounds:
            model=views.model
            weakest=effective_dynamics(views.base,views.config,model['max_passengers'],
                                       'heavy_rain',views.train_id,_model=model)
            braking=weakest['brake']*p.design_ratio
            reaction=model['braking_force_kn']/model['empty_mass_t']*p.design_ratio*p.config['reaction_seconds']
            def lower_energy(x):
                return braking*grid.at(grid.distance,x)+grid.at(grid.gravity,x)
            stop_energy=lower_energy(max(xs[0],xs[-1]-p.config['stop_margin_m']))
            entry_energy=lower_energy(entry)+(lowest/3.6)**2/2
            speed=peak=0.
            for i,ds in enumerate(distances):
                accel=traction_acceleration(weakest,speed)-resistance(speed)-9.81*grades[i]
                speed=min(caps[i+1],math.sqrt(max(0.,speed*speed+2*accel*ds)))
                if speed*3.6<=threshold:continue
                x=xs[i+1]
                if x>=xs[-1]-p.config['stop_margin_m']:break
                end=min(stop_energy,entry_energy) if x<entry else stop_energy
                work=end-lower_energy(x)
                if work>0:
                    peak=min(speed,math.sqrt(reaction**2+2*work)-reaction)*3.6
                    if peak>threshold+1e-6:break
            grid.peak_bounds[key]=peak
        if grid.peak_bounds[key]>threshold+1e-6:
            return grid.peak_bounds[key]
        # Short legs or binding line limits need the actual weather and load.
        stop_target=dict(s=xs[-1],speed=0.)
        entry_target=dict(s=entry,speed=lowest)
        speed=peak=0.
        for i,ds in enumerate(distances):
            x=xs[i+1]
            train=at_position(self.train,(xs[i]+x)/2)
            accel=traction_acceleration(train,speed)-resistance(speed)-9.81*grades[i]
            speed=min(caps[i+1],math.sqrt(max(0.,speed*speed+2*accel*ds)))
            if speed*3.6<=peak:continue
            v=min(speed*3.6,p.allowed(x,stop_target))
            if x<entry:v=min(v,p.allowed(x,entry_target))
            peak=max(peak,v)
            if peak>threshold:break
        return peak

    def geometry(self,patterns,begin,stop):
        """Retain fixed leg sampling, grades, caps and integral projections."""
        r,t=self.route,self.train
        cache=getattr(r,'_approach_geometry_cache',None)
        if cache is None:r._approach_geometry_cache={};cache=r._approach_geometry_cache
        group=(id(patterns.xs),t['length'],t['vmax'],tuple(r.effective_limits(t)))
        if group not in cache:
            cache[group]=(patterns.xs,{})
            if len(cache)>4:cache.pop(next(iter(cache)),None)
        legs=cache[group][1];key=(begin,stop)
        if key not in legs:
            lo,hi=bisect.bisect_right(patterns.xs,begin),bisect.bisect_left(patterns.xs,stop)
            xs={begin,stop,*patterns.xs[lo:hi]}
            first=bisect.bisect_right(r.ends,begin-t['length']);last=bisect.bisect_left(r.ends,stop)
            for boundary in r.ends[first:last]:
                xs.update(x for x in (boundary,boundary+t['length']) if begin<x<stop)
            xs=sorted(xs)
            if hasattr(r,'sampled_limits'):
                caps=[v/3.6 for v in r.sampled_limits(xs,t)]
                grades=[dz/(xs[i+1]-xs[i]) for i,dz in enumerate(r.height_steps(xs))]
            else:
                caps=[r.permanent_train_speed_limit(x,t)/3.6 for x in xs]
                grades=[r.grade_between(a,b) for a,b in zip(xs,xs[1:])]
            distances=[(b-a)*math.sqrt(1+grade*grade) for a,b,grade in zip(xs,xs[1:],grades)]
            weights=[]
            for x in xs:
                i=max(0,min(len(patterns.xs)-2,bisect.bisect_right(patterns.xs,x)-1))
                weights.append((i,(x-patterns.xs[i])/(patterns.xs[i+1]-patterns.xs[i])))
            legs[key]=(xs,caps,grades,distances,weights)
        return legs[key]

    def aspect(self, index, position):
        plan = self.for_station(index)
        if not plan or not plan['previous_stop_s'] <= position < plan['stop_s']:
            return 'green', plan
        aspect = 'green'
        for stage in plan['stages']:
            if position+1e-6 >= stage['s']:
                aspect = stage['aspect']
        return aspect, plan

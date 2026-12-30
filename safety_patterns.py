"""Conservative grade-aware speed patterns, separate from the read-only advisor.

Uphill assistance and rolling resistance are deliberately not credited. Downhill
potential is integrated at geometry/terrain corners with <=10 m sampling. The
75% service-brake design leaves margin before B8 intervention.
"""
import bisect
import math
from environment import at_position


class SafetyPatterns:
    def __init__(self,route,train,config,design_ratio=.75):
        self.route,self.train,self.config=route,train,config
        self.design_ratio=design_ratio
        plan=train.get('_dynamics_plan',{})
        if plan.get('live'):
            from live_dynamics import LiveGrid, LiveEnergy
            views=plan['trains']
            grid=getattr(route,'_live_grid',None)
            if grid is None or grid.positions is not views.positions or grid.direction != route.direction:
                grid=LiveGrid(self._geometry(route,views.positions),views)
                grid.positions=views.positions
                grid.direction=route.direction
                route._live_grid=grid
            self.xs=grid.xs
            self.energy=LiveEnergy(grid,views,design_ratio)
            self.target_work={}
            return
        positions=tuple(plan.get('positions',()))
        key=(route.direction,positions)
        cache=getattr(route,'_safety_geometry_cache',None)
        if cache is None:route._safety_geometry_cache={};cache=route._safety_geometry_cache
        if key not in cache:
            cache[key]=self._geometry(route,positions)
            if len(cache)>4:cache.pop(next(iter(cache)),None)
        self.xs,midpoints,distances,gravity=cache[key]
        self.energy=[0.];self.accels=[]
        for midpoint,ds,downhill in zip(midpoints,distances,gravity):
            a=at_position(train,midpoint)['brake']*self.design_ratio+downhill
            self.accels.append(a)
            self.energy.append(self.energy[-1]+a*ds)

    @staticmethod
    def _geometry(route,positions):
        count=min(200000,max(1,math.ceil(route.length/10)))
        xs={route.length*i/count for i in range(count+1)}
        source=getattr(route,'source',route)
        corners=set(source.ground_s)
        for seg in source.segments:
            corners.update((seg['s'],seg['end']))
            corners.update(seg['s']+t*seg['length'] for t,z in seg.get('height_points',[]))
        if route.direction=='backward':corners={route.length-x for x in corners}
        xs.update(x for x in corners if 0<=x<=route.length)
        if route.station_grades:
            xs.update(x for x in route.station_grades.corners if 0<=x<=route.length)
        xs.update(x for x in positions if 0<=x<=route.length)
        xs=sorted(xs);midpoints=[];distances=[];gravity=[]
        steps=route.height_steps(xs) if hasattr(route,'height_steps') else (route.height_change(a,b) for a,b in zip(xs,xs[1:]))
        for i,dz in enumerate(steps):
            a,b=xs[i],xs[i+1]
            dx=b-a
            midpoints.append((a+b)/2);distances.append(math.hypot(dx,dz));gravity.append(min(0,9.81*dz/dx))
        return xs,midpoints,distances,gravity

    def at(self,s):
        s=max(0,min(self.route.length,s))
        i=max(0,min(len(self.xs)-2,bisect.bisect_right(self.xs,s)-1))
        f=(s-self.xs[i])/(self.xs[i+1]-self.xs[i])
        return self.energy[i]+(self.energy[i+1]-self.energy[i])*f

    def allowed(self,s,target):
        d=target['s']-s
        if d<=0:return target['speed']
        end=target['s']-min(self.config['stop_margin_m'],d) if target['speed']==0 else target['s']
        work=self.at(end)-self.at(s)
        # Reaction reserve uses design deceleration; it only reduces the curve.
        a=at_position(self.train,s)['brake']*self.design_ratio
        r=self.config['reaction_seconds']
        v=max(0,math.sqrt(max(0,(a*r)**2+(target['speed']/3.6)**2+2*work))-a*r)
        return max(target['speed'],v*3.6)

    def allowed_many(self,positions,target,energies=None,brakes=None):
        """One target integral per curve, preserving the scalar stop margin."""
        speed=target['speed'];end=target['s']-(self.config['stop_margin_m'] if speed==0 else 0)
        energy=self.at(end);reaction=self.config['reaction_seconds'];out=[]
        for i,s in enumerate(positions):
            if s>=target['s'] or speed==0 and s>=end:
                out.append(speed);continue
            a=(brakes[i] if brakes is not None else at_position(self.train,s)['brake'])*self.design_ratio
            here=energies[i] if energies is not None else self.at(s)
            v=max(0,math.sqrt(max(0,(a*reaction)**2+(speed/3.6)**2+2*(energy-here)))-a*reaction)
            out.append(max(speed,v*3.6))
        return out

    def envelope(self,s,current,targets):
        if hasattr(self,'target_work') and targets:
            return self._live_envelope(s,current,targets)
        permitted=current; controlling=None
        for target in targets:
            if target['s']<s-1e-7:continue
            value=self.allowed(s,target)
            if value<permitted+1e-7:
                permitted=value;controlling=target
        return permitted,controlling

    def _live_envelope(self,s,current,targets):
        """Share the query and target integrals across the 41 display samples.

        Only the brake/grade integral is cached, never the controlling target.
        Every change of physics creates fresh patterns and an empty cache.
        """
        permitted,controlling=current,None
        here=self.at(s)
        reaction=at_position(self.train,s)['brake']*self.design_ratio*self.config['reaction_seconds']
        margin=self.config['stop_margin_m']
        cache=self.target_work
        if len(cache)>8192:cache.clear()
        for target in targets:
            x,speed=target['s'],target['speed']
            if x<s-1e-7:continue
            if x<=s or speed==0 and x-s<=margin:
                value=speed
            else:
                end=x-margin if speed==0 else x
                if end not in cache:cache[end]=self.at(end)
                work=cache[end]-here
                v=math.sqrt(max(0.,reaction**2+(speed/3.6)**2+2*work))-reaction
                value=max(speed,v*3.6)
            if value<permitted+1e-7:
                permitted,controlling=value,target
        return permitted,controlling

"""Shared shelter geometry and portal moisture, in service-oriented chainage."""
import bisect
import math

PORTAL_METERS = 60.
PORTAL_EXPOSURE = .2


class ExposureProfile:
    def __init__(self, length, intervals):
        self.length=length;self.intervals=[]
        for a,b in sorted(intervals):
            if b-a<1e-7:continue
            if self.intervals and a<=self.intervals[-1][1]+1e-6:
                self.intervals[-1]=(self.intervals[-1][0],max(b,self.intervals[-1][1]))
            else:self.intervals.append((a,b))
        self.starts=[a for a,b in self.intervals]
        self._positions={}
        self._exposures={}

    def inside(self,s):
        i=bisect.bisect_right(self.starts,s)-1
        return self.intervals[i] if i>=0 and s<self.intervals[i][1] else None

    def _indoor(self,s,a,b):
        entry=max(0,1-(s-a)/PORTAL_METERS) if a>1e-6 else 0
        exit=max(0,1-(b-s)/PORTAL_METERS) if b<self.length-1e-6 else 0
        return PORTAL_EXPOSURE*max(entry,exit)

    def factor(self,s):
        span=self.inside(max(0,min(self.length-1e-8,s)))
        return self._indoor(s,*span) if span else 1.

    def average(self,s,length):
        lo,hi=max(0,s-length),min(self.length,s)
        if hi<=lo:return self.factor(s)
        integral=hi-lo
        first=max(0,bisect.bisect_right(self.starts,lo)-1)
        for a,b in self.intervals[first:]:
            if a>=hi:break
            left,right=max(a,lo),min(b,hi)
            if right<=left:continue
            cuts=sorted({left,right,*[x for x in (a+PORTAL_METERS,b-PORTAL_METERS,(a+b)/2) if left<x<right]})
            wet=sum((y-x)*(self._indoor(x,a,b)+self._indoor(y,a,b))/2 for x,y in zip(cuts,cuts[1:]))
            integral-=right-left-wet
        return max(0,min(1,integral/(hi-lo)))

    def positions(self,length):
        if length not in self._positions:
            xs={0.,self.length}
            for a,b in self.intervals:
                for boundary in (a,b):
                    lo=max(0,boundary-PORTAL_METERS);hi=min(self.length,boundary+length+PORTAL_METERS)
                    count=max(1,math.ceil((hi-lo)/2))
                    xs.update(lo+(hi-lo)*i/count for i in range(count+1))
                    xs.update(x for x in (boundary,boundary+length) if 0<=x<=self.length)
            self._positions[length]=sorted(xs)
        return self._positions[length]

    def samples(self,length):
        """Immutable portal geometry is reused across weather/load changes."""
        if length not in self._exposures:
            self._exposures[length]={s:self.average(s,length) for s in self.positions(length)}
        return self._exposures[length]


def exposure_profile(route):
    source=getattr(route,'source',route)
    if not hasattr(source,'_exposure_profiles'):
        spans=[]
        for seg in source.segments:
            a,b=seg['s'],seg['end']
            if seg['mode']=='underground':spans.append((a,b));continue
            if seg['mode'] in ('ground','elevated') and not seg.get('height_points'):continue
            cuts={a,b}
            cuts.update(source.ground_s[bisect.bisect_right(source.ground_s,a):bisect.bisect_left(source.ground_s,b)])
            cuts.update(a+t*seg['length'] for t,z in seg.get('height_points',[]))
            # Smooth rail profiles are cubic over each linear terrain interval.
            # Include derivative roots so even narrow buried humps are detected.
            if seg['mode']=='smooth' and not seg.get('height_points'):
                L=seg['length'];aa=2*(seg['z0']-seg['z1'])+L*(seg['grade_start']+seg['grade_end'])
                bb=3*(seg['z1']-seg['z0'])-L*(2*seg['grade_start']+seg['grade_end'])
                for lo,hi in zip(sorted(cuts),sorted(cuts)[1:]):
                    cc=L*(seg['grade_start']-(source.terrain(hi)-source.terrain(lo))/(hi-lo))
                    roots=[]
                    if abs(aa)<1e-12:
                        if abs(bb)>1e-12:roots=[-cc/(2*bb)]
                    else:
                        disc=(2*bb)**2-12*aa*cc
                        if disc>=0:roots=[(-2*bb+sign*math.sqrt(disc))/(6*aa) for sign in (-1,1)]
                    cuts.update(a+t*L for t in roots if lo<a+t*L<hi)
            def depth(s):return source._height(seg,s-a)-source.terrain(s)+2
            xs=sorted(cuts)
            for lo,hi in zip(xs,xs[1:]):
                left,right=depth(lo),depth(hi)
                if left<0 and right<0:spans.append((lo,hi))
                elif (left<0)!=(right<0):
                    l,r=lo,hi
                    for _ in range(40):
                        mid=(l+r)/2
                        if (depth(mid)<0)==(left<0):l=mid
                        else:r=mid
                    cross=(l+r)/2
                    spans.append((lo,cross) if left<0 else (cross,hi))
        forward=ExposureProfile(source.length,spans)
        source._exposure_profiles={'forward':forward,'backward':ExposureProfile(source.length,[(source.length-b,source.length-a) for a,b in forward.intervals])}
    return source._exposure_profiles[route.direction]

"""Long-service physics. Reuse the exact tunnel and grade samples across loads."""
from bisect import bisect_left, bisect_right
from itertools import accumulate

from environment import ADHESION, WEATHER, effective_dynamics


class LiveViews:
    """Resolve the train for a sampled exposure only when it is actually used."""
    def __init__(self, env):
        self.base = env.game.base_train
        self.train_id = env.game.train_id
        self.config = env.config
        self.model = env.model
        self.count = env.passengers
        self.weather = env.weather
        self.positions = env.live_positions
        self.samples = env.live_samples
        self.views = {}
        self.cap = WEATHER['clear']['mu'] * ADHESION[self.config['adhesion']] * 9.81
        self.slope = (WEATHER[self.weather]['mu'] - WEATHER['clear']['mu']) * ADHESION[self.config['adhesion']] * 9.81

    def __getitem__(self, i):
        exposure = self.samples[self.positions[i]]
        if exposure not in self.views:
            self.views[exposure] = effective_dynamics(self.base, self.config, self.count,
                self.weather, self.train_id, exposure, _model=self.model)
        return self.views[exposure]

    def train(self):
        result = dict(self[0])
        result['_dynamics_plan'] = dict(positions=self.positions, trains=self, live=True)
        return result


class LiveGrid:
    """Block sums for grade work and min(raw brake, adhesion cap) * distance.

    The cap is affine in exposure. Sorting each block by exposure lets one
    bisection split it into the force-limited and adhesion-limited subsets.
    """
    size = 128

    def __init__(self, geometry, views):
        self.xs, mids, self.distances, gravity = geometry
        self.min_grade_work = min(gravity)
        self.gravity = list(accumulate((a*d for a,d in zip(gravity,self.distances)), initial=0.))
        self.distance = list(accumulate(self.distances, initial=0.))
        points = views.positions
        self.exposure = [views.samples[points[bisect_right(points,x)-1]] for x in mids]
        self.blocks = []
        for i in range(0,len(mids),self.size):
            pairs = sorted(zip(self.exposure[i:i+self.size], self.distances[i:i+self.size]))
            levels = [x for x,_ in pairs]
            lengths = list(accumulate((ds for _,ds in pairs), initial=0.))
            weighted = list(accumulate((x*ds for x,ds in pairs), initial=0.))
            self.blocks.append((levels,lengths,weighted))
        self.peak_bounds = {}

    def at(self, values, x):
        i = max(0, min(len(self.xs)-2, bisect_right(self.xs,x)-1))
        f = (x-self.xs[i])/(self.xs[i+1]-self.xs[i])
        return values[i]+(values[i+1]-values[i])*f


class LiveEnergy:
    def __init__(self, grid, views, ratio):
        self.grid = grid
        self.ratio = ratio
        self.raw = views[0]['_dynamics']['brake_raw']
        self.cap, self.slope = views.cap, views.slope
        self.constant = self.slope == 0 or self.raw <= self.cap + self.slope
        self.brake = min(self.raw,self.cap)
        if self.constant:
            return
        self.partial = {}
        self.prefix = [0.]
        threshold = (self.raw-self.cap)/self.slope
        for levels, lengths, weighted in grid.blocks:
            j = bisect_left(levels,threshold)
            work = self.raw*lengths[j] + self.cap*(lengths[-1]-lengths[j]) + self.slope*(weighted[-1]-weighted[j])
            self.prefix.append(self.prefix[-1]+work)

    def __getitem__(self, i):
        g = self.grid
        if self.constant:
            return g.gravity[i] + self.ratio*self.brake*g.distance[i]
        block, offset = divmod(i,g.size)
        if not offset:
            return g.gravity[i]+self.ratio*self.prefix[block]
        if block not in self.partial:
            start = block*g.size
            self.partial[block] = list(accumulate(
                (min(self.raw,self.cap+self.slope*x)*ds for x,ds in
                 zip(g.exposure[start:start+g.size],g.distances[start:start+g.size])),
                initial=self.prefix[block]))
        return g.gravity[i] + self.ratio*self.partial[block][offset]

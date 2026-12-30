const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
require('../static/station_layout.js');
require('../static/track_network.js');
const Scene=require('../static/scenery.js');
const fixtures=JSON.parse(execFileSync('python',['-c',`
import json,glob,copy
from engine import create_game
d=json.load(open(glob.glob('routes/example/車站與月台/雙層島式*')[0],encoding='utf8'))
st=d['stations'][0]; c=st['station_scene']; c['mainline_connections'].update(start_transition_m=860,end_transition_m=510)
c['platforms'][0]['center_shift_m']=15
cases=[]
for direction in ['forward','backward']:
 for rail in ('T0','T2'):
  c['mainline_connections']['end_transition_m']=3400 if rail=='T0' else 510
  c['stopping_tracks'][direction]=[rail]; c['active_tracks'][direction]=rail
  if direction=='forward' and rail=='T2':
   c['mainline_connections']['crossover_overrides']={'start:L1:L2':dict(disabled=False,s=2280,length_m=220,from_track='L1',to_track='L2',double=True)}
  else:c['mainline_connections'].pop('crossover_overrides',None)
  g=create_game(d,'metro','classic',direction)
  center=g.route.stations[0]['center'];p=g.route.station_grades
  xs=list(range(int(center)-1150,int(center)+1150,7)); h=g.train['length']
  cases.append(dict(direction=direction,data=copy.deepcopy(d),profile=g.route.profile(15),stations=g.state()['service_stations'],
    length=h,points=[[s,p.level(s),p.mean_level(s),g.route.grade_between(s-.5,s+.5)-g.route.base_height_change(s-.5,s+.5)] for s in xs]))
print(json.dumps(cases))
`],{cwd:__dirname+'/..',maxBuffer:8e6}));
let sampled=0;
for(const c of fixtures){
 const scene=Scene.create(c.profile,c.stations,{route:c.data,direction:c.direction});
 const level=s=>scene.drivingPosition(s).level;
 const near=(a,b,eps,s)=>assert.ok(Math.abs(a-b)<eps,`${c.direction} s=${s}: ${a} != ${b}`);
 for(const [s,physical,mean,grade] of c.points){
  near(level(s),physical,1e-8,s);
  const cuts=[s-c.length,...scene.autoCrossovers.flatMap(c=>[c.start,c.end]).filter(x=>x>s-c.length&&x<s),s].sort((a,b)=>a-b);
  let integral=0;
  for(let j=1;j<cuts.length;j++){
   const a=cuts[j-1],width=(cuts[j]-a)/100;
   for(let i=0;i<100;i++)integral+=width*level(a+(i+.5)*width);
  }
  near(integral/c.length,mean,.0004,s);
  near((level(s)-level(s-c.length))/c.length,grade,.000003,s);
  sampled++;
 }
}
console.log('PASS station rail height, whole-consist gravity, asymmetric ramps, both tracks/directions at '+sampled+' positions');

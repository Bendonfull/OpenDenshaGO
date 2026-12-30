const assert=require('node:assert/strict'),S=require('../static/scenery.js');
const {execFileSync}=require('node:child_process');
const fixtures=JSON.parse(execFileSync('python',['-c',`import json,sys
sys.path.insert(0,'tests')
from test_v031 import route
from test_v0312a import visibility
from route_objects import migrate
from engine import create_game
result=[]
for direction in ('forward','backward'):
 r=route();point=lambda s:s if direction=='forward' else 8000-s
 r['objects']=[dict(id='sig',kind='signal',type='block',name='遠方號誌',s=point(1600),direction='both',control='manual',aspect='green'),dict(id='near',kind='sign',type='speed_limit',name='近標',value=45,s=point(1150),direction='both'),dict(id='far',kind='sign',type='speed_limit',name='遠標',value=65,s=point(1430),direction='both')]
 g=create_game(migrate(r),direction=direction);g.s=1000;states=[]
 for weather in ('clear','light_rain','heavy_rain','fog','clear'):
  g.environment.set_weather(weather);states.append(g.state())
 g.environment.set_weather('fog');g.environment.set_visibility(visibility())
 for t in (0,2.5,7.5):g.t=t;states.append(g.state())
 result.append(dict(profile=g.route.profile(),states=states))
print(json.dumps(result))`],{cwd:require('node:path').join(__dirname,'..'),encoding:'utf8',maxBuffer:8*1024*1024}));
function canvas(){const colors=[],texts=[];return {colors,texts,createLinearGradient:()=>({addColorStop(){}}),fillRect(){},beginPath(){},moveTo(){},lineTo(){},closePath(){},fill(){colors.push(this.fillStyle)},stroke(){},fillText(t){texts.push(t)},save(){},restore(){},rect(){},clip(){},transform(){}};}
for(const f of fixtures){const scene=S.create(f.profile);for(const quality of ['performance','balanced','high'])for(const state of f.states){
 const c=canvas();S.draw(c,960,540,scene,state,{quality});
 assert.ok(c.texts.includes('遠方號誌'),`${state.service_direction} ${quality} ${state.environment.weather}: signal label vanished`);
 assert.ok(c.texts.includes('45 限速'),`${state.service_direction} ${quality}: near sign text vanished`);
 assert.ok(c.colors.some(color=>/^#[0-9a-f]{6}$/i.test(color)&&parseInt(color.slice(3,5),16)>parseInt(color.slice(1,3),16)+40&&parseInt(color.slice(3,5),16)>parseInt(color.slice(5,7),16)+40),'green lamp must retain its indicated color');
 const without=canvas();S.draw(without,960,540,scene,{...state,wayside:[]},{quality});
 assert.ok(c.colors.length>=without.colors.length+11,'signal shell, lamps and both sign boards must be painted');
 assert.equal(state.wayside.length,3);
}}
console.log('PASS real weather switches and visibility cycles keep signals and signs painted in both directions and all quality settings');

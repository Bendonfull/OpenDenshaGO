/* Original synthesized sounds; optional local samples. No dependency on physics. */
'use strict';
(function(global){
const DEFAULTS={metro:{base:90,harmonic:2.02},emu:{base:65,harmonic:2.98},highspeed:{base:115,harmonic:1.51}};
const limit=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
const driveDefaults={wheel_m:.86,gear_ratio:6.4,pinion_teeth:16,carrier_mix:.55,
 power_stages:[[0,800,0],[18,0,21],[40,0,9]],brake_stages:[[0,720,0],[15,0,21],[36,0,9]],
 motor_order:6,motor_mix:.38,motor_slip_hz:2.2,gear_mix:.15,coast_gear_mix:0,
 brake_hz:1800,rolling_hz:630,contact_hz:130,tyre:false};

// PWM bands switch from a fixed asynchronous carrier to speed-locked pulse orders.
// The sidebands follow electrical frequency while the gear mesh follows axle speed.
function driveSpectrum(p,speed,notch,emergency,powerNotches=5){
 const braking=emergency||notch<0;
 const load=emergency?1:limit(Math.abs(notch)/(braking?8:powerNotches),0,1);
 const shaft=speed/(3.6*Math.PI*p.wheel_m)*p.gear_ratio;
 const electric=Math.max(2,shaft*2+(braking?-1:1)*load*p.motor_slip_hz);
 const stages=braking?p.brake_stages:p.power_stages;
 let band=stages[0];
 for(const candidate of stages){if(speed<candidate[0])break;band=candidate;}
 const carrier=band[1]?band[1]+(speed-band[0])*(band[3]??0):electric*band[2];
 const electricBrake=braking?limit((speed-2)/11,0,1)*(emergency?.38:1):0;
 return {load,carrier,electric,gear:Math.max(28,shaft*p.pinion_teeth),
  motor:Math.max(28,electric*p.motor_order),regen:electricBrake,
  friction:braking?(1-electricBrake*.78)*(emergency?1:.38+.62*load):0};
}
class RailAudio {
 constructor(){this.enabled=false;this.unlocked=false;this.levels={master:.5,effects:.65,ambient:.35,announcement:.8,music:.62};this.profiles=DEFAULTS;this.buffers=new Map();this.overrides=new Map();this.loops={};this.shots=new Set();this.generation=0;this.shotGeneration=0;this.ducked=false;this.diagnostic='點「啟用聲音」開始';}
 async enable(){try{const C=global.AudioContext||global.webkitAudioContext;if(!C)throw Error('瀏覽器不支援 Web Audio');if(!this.ctx)this.build(new C());await this.ctx.resume();this.unlocked=this.ctx.state==='running';this.enabled=this.unlocked;this.diagnostic=this.unlocked?'聲音已啟用':'請再次點選啟用聲音';this.apply();return this.enabled}catch(e){this.diagnostic='聲音未啟用：'+e.message;return false}}
 build(ctx){this.ctx=ctx;this.master=ctx.createGain();this.master.connect(ctx.destination);this.buses={};for(const key of ['effects','ambient','announcement','music']){const g=ctx.createGain();g.connect(this.master);this.buses[key]=g;}
  this.traction=ctx.createGain();this.traction.gain.value=0;this.traction.connect(this.buses.effects);
  this.regen=ctx.createGain();this.regen.gain.value=0;this.regen.connect(this.buses.effects);
  this.driveBus=ctx.createGain();this.driveBus.connect(this.traction);this.driveBus.connect(this.regen);
  this.motorVoice=this.voice('triangle',.38,this.driveBus);
  this.gearVoice=this.voice('sine',.15,this.driveBus);
  this.coastGear=this.ctx.createGain();this.coastGear.gain.value=0;
  this.gearVoice.gain.connect(this.coastGear).connect(this.buses.ambient);
  this.carrierVoice=this.voice('sine',0,this.driveBus);
  this.brakeChopper=this.voice('triangle',0,this.regen);
  this.sideband=this.voice('sine',0,this.carrierVoice.osc.frequency);
  this.motors=[this.motorVoice.osc,this.gearVoice.osc];
  const buffer=ctx.createBuffer(1,ctx.sampleRate*2,ctx.sampleRate),a=buffer.getChannelData(0);for(let i=0;i<a.length;i++)a[i]=(Math.random()*2-1)*.5;
  this.rolling=this.noise(buffer,'lowpass',500,this.buses.ambient);this.braking=this.noise(buffer,'bandpass',1300,this.buses.effects);
  this.air=this.noise(buffer,'highpass',2200,this.buses.effects);
  this.frictionVoice=this.voice('sine',0,this.buses.effects);
  this.apply();
 }
 voice(type,level,bus){
  const osc=this.ctx.createOscillator(),gain=this.ctx.createGain();
  osc.type=type;gain.gain.value=level;osc.connect(gain).connect(bus);osc.start();return {osc,gain};
 }
 noise(buffer,type,frequency,bus){const s=this.ctx.createBufferSource(),f=this.ctx.createBiquadFilter(),g=this.ctx.createGain();s.buffer=buffer;s.loop=true;f.type=type;f.frequency.value=frequency;g.gain.value=0;s.connect(f).connect(g).connect(bus);s.start();return {source:s,filter:f,gain:g};}
 ramp(param,value){if(!this.ctx)return;param.setTargetAtTime(Math.max(0,value),this.ctx.currentTime,.045)}
 apply(){if(!this.ctx)return;this.ramp(this.master.gain,this.enabled&&this.unlocked?this.levels.master:0);for(const [k,g] of Object.entries(this.buses))this.ramp(g.gain,this.levels[k]*(this.ducked&&k!=='announcement'&&k!=='music'?.32:1));}
 setLevel(key,value){if(Object.hasOwn(this.levels,key))this.levels[key]=Math.max(0,Math.min(1,Number(value)||0));this.apply();}
 mute(value){this.enabled=!value&&this.unlocked;if(value)this.stopShots();this.apply();}
 duck(value){this.ducked=value;this.apply();}
 async loadProfiles(){try{const r=await fetch('audio/profiles.json');if(r.ok){const j=await r.json();this.profiles={...DEFAULTS,...j}}}catch(e){/* Built-in synthesis remains available. */}}
 profile(id){
  const p=this.profiles[id]||this.profiles.metro;
  return {...driveDefaults,...this.profiles[p.family],...p,legacyTones:!p.power_stages};
 }
 safePath(path){return typeof path==='string'&&/^audio\/[\p{L}\p{N}_ ./-]+\.(wav|mp3|ogg)$/iu.test(path)&&!path.split('/').includes('..');}
 async sample(path){if(!this.ctx||(!this.safePath(path)&&!/^\/api\/soundpacks\/[\w-]+\/(?:[\w-]+\/)*[\w-]+\.(wav|ogg|mp3)$/i.test(path)))return null;if(this.buffers.has(path))return this.buffers.get(path);const promise=(async()=>{try{const r=await fetch(path,{signal:AbortSignal.timeout(6000)});if(!r.ok)return null;const b=await r.arrayBuffer();if(b.byteLength>20*1024*1024)return null;return await this.ctx.decodeAudioData(b)}catch(e){return null}})();this.buffers.set(path,promise);
  if(this.buffers.size>48)this.buffers.delete(this.buffers.keys().next().value);
  return promise;}
 async importSample(slot,file){if(!this.ctx)throw Error('請先啟用聲音');if(file.size>20*1024*1024)throw Error('單一音檔上限 20 MiB');const buffer=await this.ctx.decodeAudioData(await file.arrayBuffer());this.overrides.set(slot,buffer);this.resetLoops();}
 resetLoops(){for(const l of Object.values(this.loops))l.source.stop();this.loops={};this.generation++;}
 reset(){this.safetyBeepAt=null;this.resetLoops();this.stopShots();this.duck(false);}
 async ensureLoop(slot,path){if(this.loops[slot]||!this.ctx)return;const generation=this.generation;this.loops[slot]={pending:true,source:{stop(){}}};const buffer=this.overrides.get(slot)||this.bank?.get(slot)?.buffer||await this.sample(path);if(generation!==this.generation)return;if(!buffer){this.loops[slot]={missing:true,source:{stop(){}}};return}const s=this.ctx.createBufferSource(),g=this.ctx.createGain();s.buffer=buffer;s.loop=true;g.gain.value=0;s.connect(g).connect(this.buses[slot==='rolling'?'ambient':'effects']);s.start();this.loops[slot]={source:s,gain:g};}
 update(state){this.state=state;if(!this.ctx)return;if((state.paused&&!state.done&&!this.allowPreview)||!this.enabled||global.document?.hidden)this.stopShots();const id=state.train?.sound_profile||'metro';if(id!==this.profileId){this.profileId=id;this.resetLoops()}
  const p=this.profile(id),active=this.enabled&&this.unlocked&&!state.paused&&!state.done&&!global.document?.hidden;
  if(active&&state.safety?.status==='acknowledge'&&(this.safetyBeepAt==null||state.elapsed-this.safetyBeepAt>=1)){this.tone([880,1320],.35,'triangle','effects',.04);this.safetyBeepAt=state.elapsed}if(state.safety?.status!=='acknowledge')this.safetyBeepAt=null;
  const output=state.effective_notch??state.notch??0,eb=state.effective_emergency??state.emergency;
  const speed=Math.max(0,state.speed||0),moving=speed>.1;
  const spec=driveSpectrum(p,speed,output,eb,state.train?.power_notch_limits_kmh?.length);
  const traction=active&&!eb&&!state.doors&&output>0&&!state.traction?.power_at_limit
   ?(.04+.092*spec.load)*(state.traction?.efficiency??1):0;
  const brake=active&&moving&&(output<0||eb)?.038+.088*spec.load:0;
  const rolling=active?Math.min(.23,speed*(p.tyre?.00145:.0019)):0;
  for(const slot of ['traction','brake','rolling'])if(!this.loops[slot]&&(p[slot]||this.overrides.has(slot)||this.bank?.get(slot)))this.ensureLoop(slot,p[slot]);
  const synthBrake=this.loops.brake?.gain?0:brake;
  const motor=p.legacyTones?(Number(p.base)||90)+speed*7:spec.motor;
  const gear=p.legacyTones?motor*(Number(p.harmonic)||2):spec.gear;
  this.ramp(this.motorVoice.osc.frequency,Math.min(3700,motor));
  this.ramp(this.motorVoice.gain.gain,p.motor_mix);
  this.ramp(this.gearVoice.osc.frequency,Math.min(4300,gear));
  this.ramp(this.gearVoice.gain.gain,p.gear_mix);
  this.ramp(this.coastGear.gain,active&&!eb&&output===0&&!this.loops.rolling?.gain
   ?p.coast_gear_mix*limit((speed-4)/45,0,1):0);
  this.ramp(this.carrierVoice.osc.frequency,limit(spec.carrier,35,4600));
  this.ramp(this.sideband.osc.frequency,Math.min(720,spec.electric*2));
  this.ramp(this.sideband.gain.gain,spec.electric*(1+spec.load*2.5)*p.carrier_mix);
  this.ramp(this.carrierVoice.gain.gain,p.carrier_mix*(.45+.55*spec.load)/(1+speed/95));
  this.ramp(this.traction.gain,this.loops.traction?.gain?0:traction);
  this.ramp(this.regen.gain,synthBrake*spec.regen);
  // E353's rheostatic brake chopper is layered over the electric brake sound.
  this.ramp(this.brakeChopper.osc.frequency,p.brake_chopper_hz??850);
  this.ramp(this.brakeChopper.gain.gain,(p.brake_chopper_mix??0)*limit((speed-8)/24,0,1));
  this.ramp(this.braking.gain.gain,synthBrake*spec.friction*1.8);
  this.ramp(this.braking.filter.frequency,p.brake_hz*(.7+.3*Math.min(1,speed/35)));
  this.ramp(this.air.gain.gain,synthBrake*spec.friction*(eb?.95:.35));
  this.ramp(this.frictionVoice.osc.frequency,p.brake_hz*.64+speed*2.8);
  this.ramp(this.frictionVoice.gain.gain,p.tyre?0:synthBrake*spec.friction*.17*limit(speed/3,0,1)/(1+speed/24));
  this.ramp(this.rolling.gain.gain,this.loops.rolling?.gain?0:rolling);
  this.ramp(this.rolling.filter.frequency,state.point?.tunnel?1200:p.rolling_hz+speed*(p.tyre?1.1:3.5));
  for(const [slot,amount] of Object.entries({traction,brake,rolling})){const l=this.loops[slot];if(l?.gain){this.ramp(l.gain.gain,amount*3);l.source.playbackRate.setTargetAtTime(Math.max(.5,Math.min(2.5,.6+speed/100)),this.ctx.currentTime,.1)}}
 }
 tone(frequencies,duration=.3,type='sine',bus='effects',amplitude=.05,delay=0){if(!this.ctx||!this.enabled||!this.unlocked)return;for(const f of frequencies){const o=this.ctx.createOscillator(),g=this.ctx.createGain(),t=this.ctx.currentTime+delay;o.type=type;o.frequency.value=f;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(amplitude,t+.025);g.gain.exponentialRampToValueAtTime(.0001,t+duration);o.connect(g).connect(this.buses[bus]);this.shots.add(o);o.onended=()=>{this.shots.delete(o);o.disconnect();g.disconnect()};o.start(t);o.stop(t+duration+.01)}}
 stopShots(){this.shotGeneration++;for(const s of this.shots){try{s.stop()}catch(e){}}this.shots.clear();}
 playBuffer(buffer,bus='effects'){if(!buffer||!this.enabled||!this.unlocked)return null;const s=this.ctx.createBufferSource();s.buffer=buffer;s.connect(this.buses[bus]);this.shots.add(s);s.onended=()=>{this.shots.delete(s);s.disconnect()};s.start();return s;}
 async event(e){const slot={'safety.warning':'safety_warning','safety.service_brake':'safety_warning','safety.emergency':'emergency','safety.acknowledged':'notch','safety.reset':'notch','train.horn':'horn','train.notch_changed':'notch','train.emergency_brake':'emergency','doors.opened':'doors_open','doors.closed':'doors_close','service.failed':'emergency'}[e.type];if(!slot||!this.enabled||!this.unlocked||global.document?.hidden)return;if(this.state?.paused&&!this.state?.done&&e.type!=='service.failed')return;
  const generation=this.generation,shotGeneration=this.shotGeneration,p=this.profile(this.profileId),buffer=this.overrides.get(slot)||this.bank?.get(slot,e)?.buffer||await this.sample(p[slot]);if(generation!==this.generation||shotGeneration!==this.shotGeneration||this.state?.elapsed-e.elapsed>5||(!['service.failed'].includes(e.type)&&this.state?.paused&&!this.state?.done))return;
  if(buffer){this.playBuffer(buffer);return}if(e.musicUntil&&slot.startsWith('doors_'))return;if(slot==='safety_warning')this.tone([880,1320],.6,'triangle','effects',.04);else if(slot==='horn')this.tone([370,466],.7,'sawtooth','effects',.035);else if(slot==='emergency')this.tone([240,480],.8,'triangle');else if(slot==='doors_open'){this.tone([660],.23);this.tone([880],.25,'sine','effects',.05,.25)}else if(slot==='doors_close'){[0,.24,.48].forEach(t=>this.tone([880],.16,'sine','effects',.04,t))}else if(e.type==='train.notch_changed'){
   const f=p.contact_hz*(e.notch<0?.82:1)*(1+.045*Math.abs(e.notch||0));
   this.tone([f,f*2.74],.055,'triangle','effects',.029);
  }else this.tone([stateNotch(e)],.06,'triangle','effects',.022);
 }
 chime(){this.tone([660],.19,'sine','announcement',.05);this.tone([880],.25,'sine','announcement',.05,.2)}
}
function stateNotch(e){return e.notch<0?280:420}
global.RailAudio=RailAudio;
})(globalThis);

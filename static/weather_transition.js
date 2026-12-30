/* Visual-only five-second weather interpolation; physics stays authoritative. */
'use strict';
(function(){
const duration=5000,rain={clear:0,cloudy:0,light_rain:.35,heavy_rain:1,fog:0};
let session=null,targetWeather=null,from=null,started=0,last=null;
const clamp=n=>Math.max(0,Math.min(1,n)),mix=(a,b,t)=>a+(b-a)*t;
function target(e){return {visibility:Math.max(1,e.outdoor_visibility_m??e.visibility_m??5000),rain:rain[e.weather]??e.rain??0,sky:e.weather==='clear'?0:1,fog:e.weather==='fog'?1:0};}
function interpolate(to,now){const x=clamp((now-started)/duration),t=x*x*(3-2*x);return {visibility:1/mix(1/from.visibility,1/to.visibility,t),rain:mix(from.rain,to.rain,t),sky:mix(from.sky,to.sky,t),fog:mix(from.fog,to.fog,t),active:x<1};}
function sample(state,now=performance.now()){
 const e=state.environment;if(e?.dense_fog){targetWeather=null;return {...e,sky_overcast:1,fog_strength:1};}if(!e?.enabled){session=null;targetWeather=null;from=last=null;return e;}
 const id=state.session_id??'local',to=target(e);
 if(id!==session||!from){session=id;targetWeather=e.weather;from=to;started=now-duration;last=to;}
 else if(e.weather!==targetWeather){from=last||to;started=now;targetWeather=e.weather;}
 const value=interpolate(to,now);last=value;
 const exposure=e.visual_exposure??(e.sheltered?0:1),visibility=1/(1/5000+(1/value.visibility-1/5000)*exposure);
 return {...e,visibility_m:visibility,outdoor_visibility_m:value.visibility,rain:e.sheltered?0:value.rain,sky_overcast:value.sky,fog_strength:value.fog,visual_transition:value.active};
}
window.RailWeatherVisual={sample,duration,reset(){session=null;targetWeather=null;from=last=null;}};
})();

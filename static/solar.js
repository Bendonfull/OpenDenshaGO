/* Solar elevation in route-local civil time. NOAA fractional-year approximation.
   https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF */
(function(root){
'use strict';
const DAY=86400000,rad=Math.PI/180;
const ramp=(v,a,b)=>{const t=Math.max(0,Math.min(1,(v-a)/(b-a)));return t*t*(3-2*t)};
function zoneFor(lat,lon){
 if(lat>=20&&lat<=26.6&&lon>=118&&lon<=123)return 8;
 if(lat>=24&&lat<=46&&lon>=128&&lon<=146)return 9;
 return Math.max(-12,Math.min(14,Math.round(lon/15)));
}
function position(ms,lat,lon,zone){
 const date=new Date(ms),year=date.getUTCFullYear(),jan=Date.UTC(year,0,1);
 const gamma=2*Math.PI*(ms-jan-DAY/2)/(Date.UTC(year+1,0,1)-jan);
 const c=Math.cos,s=Math.sin;
 const eq=229.18*(.000075+.001868*c(gamma)-.032077*s(gamma)-.014615*c(2*gamma)-.040849*s(2*gamma));
 const dec=.006918-.399912*c(gamma)+.070257*s(gamma)-.006758*c(2*gamma)+.000907*s(2*gamma)-.002697*c(3*gamma)+.00148*s(3*gamma);
 const hours=((ms%DAY+DAY)%DAY)/3600000;
 const ha=((hours-zone-12)*15+lon+eq/4)*rad,phi=lat*rad;
 const z=s(phi)*s(dec)+c(phi)*c(dec)*c(ha);
 const altitude=Math.asin(Math.max(-1,Math.min(1,z)))/rad;
 const day=ramp(altitude,-10,10),night=1-day;
 const warm=ramp(altitude,-9,-1)*(1-ramp(altitude,0,12));
 const x=-c(dec)*s(ha),y=c(phi)*s(dec)-s(phi)*c(dec)*c(ha);
 const phase=altitude<=-10?'夜間':altitude>=12?'白晝':x>=0?'黎明':'黃昏';
 return {altitude,day,night,warm,x,y,z:Math.max(0,z),phase,ms,zone};
}
function sample(state,route,mode='game',date='',zone='',now=Date.now()){
 const lat=state.point?.lat??route.lat??25,lon=state.point?.lon??route.lon??121;
 const offset=zone!==''&&Number.isFinite(+zone)&&+zone>=-12&&+zone<=14?+zone:zoneFor(route.lat??lat,route.lon??lon);
 const shift=offset*3600000,epoch=(state.sky_epoch??now/1000)*1000;
 const today=Math.floor((epoch+shift)/DAY)*DAY;
 const selected=mode==='date'&&date?Date.parse(date+'T00:00:00Z'):NaN;
 const ms=mode==='real'?now+shift:(Number.isFinite(selected)?selected:today)+(state.clock??43200)*1000;
 return position(ms,lat,lon,offset);
}
let last='',cached;
function frame(state,route){
 const el=id=>document.getElementById(id),mode=el('sunClock').value,date=el('sunDate'),zone=el('sunZone').value;
 const now=Date.now(),key=[state.session_id,mode,date.value,zone,mode==='real'?Math.floor(now/1000):Math.floor(state.clock),state.sky_epoch].join('/');
 if(last===key)return cached;
 last=key;
 cached=sample(state,route,mode,date.value,zone,now);
 date.disabled=mode!=='date';
 const stamp=new Date(cached.ms).toISOString().slice(0,16).replace('T',' ');
 el('sunStatus').textContent=stamp+'　UTC'+(cached.zone>=0?'+':'')+cached.zone+' · '+cached.phase+' · 太陽高度 '+cached.altitude.toFixed(1)+'°';
 return cached;
}
const api={zoneFor,position,sample,frame};
if(typeof module!=='undefined')module.exports=api;
root.RailSolar=api;
})(globalThis);

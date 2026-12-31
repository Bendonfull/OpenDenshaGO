'use strict';
const assert=require('node:assert/strict');
const {sample,zoneFor}=require('../static/solar.js');
const taipei={lat:25.05,lon:121.5}, tokyo={lat:35.68,lon:139.76};
const at=(h,point=taipei,date='2027-03-15')=>sample({clock:h*3600,point},point,'date',date);
assert.equal(zoneFor(25,121),8);
assert.equal(at(12,tokyo).zone,9);
assert.equal(at(0).phase,'夜間');
assert.equal(at(12).phase,'白晝');
assert.equal(at(6).phase,'黎明');
assert.equal(at(18).phase,'黃昏');
assert(at(6).warm>.5);
for(let t=0;t<120;t++){
 const dawn=at(5+t/60).day, dusk=at(17+t/60).day;
 const inc=at(5+(t+1)/60).day-dawn, dec=dusk-at(17+(t+1)/60).day;
 assert(inc>=0&&inc<.03&&dec>=0&&dec<.03);
}
assert(at(5,tokyo,'2027-06-21').day>at(5,tokyo,'2027-12-21').day);
assert(at(12,taipei).altitude>at(12,tokyo).altitude);
assert.equal(at(24.5).ms,Date.UTC(2027,2,16,0,30));
const now=Date.UTC(2026,11,31,16,1);
assert.equal(sample({clock:4500},taipei,'real','','',now).ms,Date.UTC(2027,0,1,0,1));
assert.equal(sample({sky_epoch:now/1000,clock:0},taipei).ms,Date.UTC(2027,0,1));
assert.equal(sample({clock:0},tokyo,'real','','5.5',now).zone,5.5);
console.log('PASS 0.5.0.3 solar elevation, twilight, timezone and midnight');

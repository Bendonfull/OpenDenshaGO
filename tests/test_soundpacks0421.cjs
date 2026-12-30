'use strict';
const assert=require('node:assert/strict');
require('../static/sound_packs.js');
const ctx={station:'東京',route:'山手線',direction:'forward',mission:'peak',train:'e235',operator:'JR'};
const clips=url=>({music_arrival:url});
const rule=(when,url)=>({when,clips:clips(url)});
const p={common:clips('common'),trains:{e235:clips('train')},rules:[
 rule({operator:'JR'},'operator'),rule({route:'山手線'},'line'),
 rule({station:'東京'},'station'),rule({mission:'peak',route:'山手線'},'peak'),
 rule({station:'東京',direction:'backward'},'reverse'),
 rule({station:'東京',route:'山手線',direction:'forward'},'forward')]};
function paths(c){return SoundPacks.sources(p,c,'music_arrival').map(r=>r.url)}
assert.deepEqual(paths(ctx),['forward','station','peak','line','train','operator','common']);
assert.equal(paths({...ctx,direction:'backward'})[0],'reverse');
assert.deepEqual(paths({...ctx,station:'',mission:'',route:''}),['train','operator','common']);
const bank=Object.create(SoundPacks.prototype);
Object.assign(bank,{pack:p,slots:new Set(["music_arrival"]),context:()=>ctx,cache:new Map([['station',null],['operator',1],['line',2]])});
assert.equal(bank.get('music_arrival').buffer,2);
assert.equal(bank.get('music_open'),null);
console.log('PASS direction / station / service / line / train / operator / missing clip');

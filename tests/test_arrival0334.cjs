// Exercise the real media/announcer pair with a controllable speech engine.
'use strict';
const assert = require('node:assert/strict');
let cancels = 0, speech;
globalThis.speechSynthesis = {
  cancel() { cancels++; },
  getVoices() { return [{lang:'zh-TW'}]; },
  speak(item) { speech = item; },
};
globalThis.SpeechSynthesisUtterance = class {constructor(text) { this.text = text; }};
globalThis.RailSubtitle = class {show() {} clear() {}};
globalThis.RailAudio = class {
  enabled = true; unlocked = true;
  levels = {master:1, effects:1, announcement:1, ambient:1};
  update() {} reset() {} loadProfiles() {} duck() {} chime() {}
};
globalThis.document = {
  hidden:false, addEventListener() {},
  getElementById() {return {replaceChildren() {}, setAttribute() {}};},
};
globalThis.addEventListener = () => {};
require('../static/announcer.js');
require('../static/media.js');
const media = globalThis.railMedia;
const state = {session_id:'1', elapsed:50, doors:true, paused:false, announcements:{}};
media.accept(state);
const before = cancels;
const event = {type:'station.arrived', station:'品川', seq:1, elapsed:50};
media.announcer.receive(event);
assert.match(speech.text, /品川/);
media.announcer.receive({type:'weather.changed', elapsed:51, seq:2});
media.update({...state, elapsed:51, prediction_lightweight:true});
media.update({...state, elapsed:67});
assert.equal(cancels, before);
assert.equal(media.announcer.active.kind, 'arrived');
speech.onend();
assert.equal(media.announcer.active, null);
media.announcer.receive({...event, elapsed:68, seq:3});
media.update({...state, elapsed:69, paused:true});
assert.equal(media.announcer.active, null);
assert.equal(cancels, before+1);
console.log('Arrival announcement, weather and explicit pause OK');

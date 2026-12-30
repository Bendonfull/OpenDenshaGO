/* Timed, immediate-on subtitles. New messages invalidate both older timers. */
(function(global){
'use strict';
class RailSubtitle{
 constructor(element){this.element=element;this.holdSeconds=15;this.fadeSeconds=1;this.generation=0;this.text='';}
 configure(hold,fade){if(!Number.isFinite(hold)||hold<0||hold>600||!Number.isFinite(fade)||fade<0||fade>60)throw Error('字幕顯示時間需為 0～600 秒，淡出需為 0～60 秒');this.holdSeconds=hold;this.fadeSeconds=fade;if(this.text)this.show(this.text);}
 show(text){clearTimeout(this.holdTimer);clearTimeout(this.fadeTimer);const token=++this.generation,el=this.element;this.text=String(text||'');el.textContent=this.text;el.hidden=!this.text;el.style.transition='none';el.style.opacity='1';if(!this.text)return;
  // Flush the immediate opacity reset, including replacement during a fade.
  void el.offsetWidth;
  this.holdTimer=setTimeout(()=>{if(token!==this.generation)return;el.style.transition=`opacity ${this.fadeSeconds}s linear`;el.style.opacity='0';this.fadeTimer=setTimeout(()=>{if(token!==this.generation)return;el.hidden=true;el.textContent='';this.text='';},this.fadeSeconds*1000)},this.holdSeconds*1000);
 }
 clear(){this.show('')}
}
global.RailSubtitle=RailSubtitle;
})(globalThis);

'use strict';
self.onmessage=e=>{try{self.postMessage({ok:true,value:JSON.parse(e.data)});}catch(error){self.postMessage({ok:false,error:'JSON 解析失敗：'+error.message});}};

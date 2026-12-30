const fs=require('node:fs'),path=require('node:path'),dir=path.join(__dirname,'../trains');
module.exports=()=>Object.fromEntries(fs.readdirSync(dir).filter(n=>n.endsWith('.json')).map(n=>[n.slice(0,-5),JSON.parse(fs.readFileSync(path.join(dir,n),'utf8'))]));

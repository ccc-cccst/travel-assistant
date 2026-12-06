const base=process.env.SHORTTRIP_BASE_URL||'http://127.0.0.1:8795';
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path');
const out=path.resolve('runtime/output/playwright');
(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true});
 const result={rounds:[],scope:'Local script bootstrap stress only; no model calls or native map assertions'};
 try{
  for(let round=1;round<=4;round++){
   const rows=await Promise.all([0,1,2].map(async tab=>{
    const c=await b.newContext();const p=await c.newPage();
    const row={round,tab,errors:[],requestsFailed:[],badResponses:[],editorRequests:[]};
    p.on('pageerror',e=>row.errors.push(e.message));
    p.on('requestfailed',r=>{if(r.url().startsWith(base))row.requestsFailed.push({url:r.url(),error:r.failure()?.errorText});});
    p.on('response',r=>{if(r.url().includes('itinerary-edit.js'))row.editorRequests.push({url:r.url(),status:r.status()});if(r.url().startsWith(base)&&r.status()>=400)row.badResponses.push({url:r.url(),status:r.status()});});
    try{await p.goto(base+'/atlas.html?new=1',{waitUntil:'domcontentloaded',timeout:45000});row.modules=await p.evaluate(()=>({editor:typeof window.createItineraryEditor,api:typeof window.API}));}
    catch(e){row.error=e.message;}
    finally{await c.close();}
    return row;
   }));result.rounds.push(...rows);
   fs.writeFileSync(path.join(out,'BOOTSTRAP_DIAGNOSTIC.json'),JSON.stringify(result,null,2));
  }
 }finally{await b.close();}
 console.log(JSON.stringify(result));
})().catch(e=>{console.error(e);process.exitCode=1;});

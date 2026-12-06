const base=process.env.SHORTTRIP_BASE_URL||'http://127.0.0.1:8795';
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'runtime/output/playwright');
const allRows=JSON.parse(fs.readFileSync(path.join(root,'app/shorttrip-webui/shorttrip-webui/webui/data/archive-library.json'),'utf8'));
const rows=process.argv[2]?allRows.filter(x=>x.job===process.argv[2]):allRows;
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:960},reducedMotion:'reduce'});
 const report={expected:18,cases:[],pageErrors:[],routeRequests:0};
 page.on('pageerror',e=>report.pageErrors.push(e.message));
 page.on('request',r=>{if(new URL(r.url()).pathname==='/api/route')report.routeRequests++;});
 const save=()=>fs.writeFileSync(path.join(out,process.argv[2]?'CURATED_RETRY.json':'CURATED_CHECK.json'),JSON.stringify(report,null,2));
 try{
  await page.goto(base+'/archive-library.html');
  assert.equal(await page.locator('.card').count(),18);
  await page.screenshot({path:path.join(out,'curated-library.png'),fullPage:true});
  for(const row of rows){
   const record={job:row.job,label:row.label,days:[]};report.cases.push(record);
   try{
    await page.goto(base+'/'+row.link);
    const days=page.getByRole('combobox',{name:'选择地图上的行程日期'});
    await days.waitFor({timeout:45000});
    const options=await days.locator('option').evaluateAll(es=>es.map(e=>e.value).filter(v=>v!=='0'));
    for(const value of options){
     await days.selectOption(value);
     await page.waitForFunction(()=>document.querySelector('#routeMapLoading').hidden,{timeout:60000});
     const state=await page.evaluate(()=>({day:document.querySelector('[aria-label="选择地图上的行程日期"]').value,
      roads:document.querySelectorAll('#map .road-reference-line').length,missing:document.querySelectorAll('#map .unverified-route-line').length,
      text:document.querySelector('#routeMapDrawn').textContent}));
     record.days.push(state);
    }
    record.opened=true;
    if(row===rows[0])await page.screenshot({path:path.join(out,'curated-main-case.png')});
   }catch(e){record.error=e.message;}
   save();console.log(JSON.stringify(record));
  }
  const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,reducedMotion:'reduce'});
  await mobile.goto(base+'/'+rows[0].link);
  await mobile.getByRole('button',{name:'路线详情',exact:true}).first().waitFor({timeout:45000});
  report.mobileHorizontalOverflow=await mobile.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
  await mobile.screenshot({path:path.join(out,'curated-mobile.png')});
  assert.equal(report.mobileHorizontalOverflow,false);
  assert.ok(report.cases.every(x=>x.opened));assert.deepEqual(report.pageErrors,[]);
 }finally{save();await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

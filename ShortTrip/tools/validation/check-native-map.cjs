const base=process.env.SHORTTRIP_BASE_URL||'http://127.0.0.1:8795';
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'runtime/output/playwright/native-20261206');
const url=base+'/atlas.html?request=ab605cc6f46e49b99cbc4e7f84108657&job=07ca86c5efea4b5b9e443f1691a010fd&candidate=3215f5db3f0488d284c78666&day=1';
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 // AMap currently redirects HeadlessChrome to its legacy home page.
 const browser=await chromium.launch({channel:'chrome',headless:false});
 const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 const report={modes:[],checks:[],localPageErrors:[]};
 page.on('pageerror',e=>{if(e.stack?.includes('127.0.0.1'))report.localPageErrors.push(e.message);});
 async function ready(){await page.waitForFunction(()=>!document.querySelector('#rmRetry').disabled,{timeout:30000});}
 try{
  await page.goto(url);await page.getByRole('button',{name:'路线详情',exact:true}).nth(2).click({timeout:45000});
  for(const mode of ['car','walk','transit','subway']){
   await page.getByLabel('出行方式',{exact:true}).selectOption(mode);await ready();
   const frameEl=page.locator('#routeMapSlot iframe');
   await frameEl.waitFor();
   const src=await frameEl.getAttribute('src'),u=new URL(src),type=mode==='subway'||mode==='transit'?'bus':mode;
   assert.equal(u.hostname,'www.amap.com');assert.equal(u.pathname,'/ssr/embed/dir');assert.equal(u.searchParams.get('type'),type);
   assert.ok(u.searchParams.get('from').endsWith('咸安坊'));assert.match(u.searchParams.get('to'),/象牙国际/);
   const frame=await (await frameEl.elementHandle()).contentFrame();
   await frame.waitForURL(x=>x.pathname==='/ssr/embed/dir'&&x.searchParams.get('type')===type,{timeout:25000});
   await frame.getByText('更多选项',{exact:true}).waitFor({timeout:30000});
   const text=await frame.locator('body').innerText();
   assert.ok(text.includes('咸安坊')&&text.includes('象牙国际'));assert.ok(!text.includes('扫码登录'));
   assert.equal(await page.locator('#routeMapSlot .leaflet-container, #routeMapSlot svg').count(),0);
   report.modes.push({mode,nativeType:type,frameUrl:frame.url(),text:text.slice(0,600),summary:await page.locator('#rmNote').innerText()});
   // AMap owns the tiles, paths and traffic: wait for its map canvas, not a local drawing.
   await frame.locator('canvas').first().waitFor({state:'attached',timeout:25000});
   // Canvas existence is only the initial shell. Capture after native routes/tiles settle,
   // then inspect the screenshots rather than claiming canvas creation proves routing.
   await page.waitForTimeout(8000);
   await page.screenshot({path:path.join(out,'mode-'+mode+'.png')});
   if(mode==='car'){
    await frame.locator('canvas').first().screenshot({path:path.join(out,'native-driving-map.png')});
    await page.screenshot({path:path.join(out,'native-driving.png')});
   }
  }
  report.checks.push('四种外部选择传入正确原生地图类型和起终点','真实高德页面含路线卡、更多选项和地图canvas','路线弹窗没有本地Leaflet绘图');
  await page.getByLabel('出行方式',{exact:true}).selectOption('car');await ready();
  await page.setViewportSize({width:390,height:844});
  const el=page.locator('#routeMapSlot iframe');
  await el.scrollIntoViewIfNeeded();
  report.mobile=await page.locator('#routeDialog').evaluate(e=>({width:e.clientWidth,scrollWidth:e.scrollWidth}));
  assert.ok(report.mobile.scrollWidth<=report.mobile.width+2);
  const mobileFrame=await (await el.elementHandle()).contentFrame();
  await mobileFrame.getByText('更多选项',{exact:true}).waitFor({timeout:30000});
  await page.waitForTimeout(8000);
  await page.screenshot({path:path.join(out,'native-mobile.png')});
  report.checks.push('390px手机弹窗无横向溢出且保留高德原生地图');
  await page.getByRole('button',{name:'关闭路线详情'}).click();assert.equal(await page.locator('#routeMapSlot iframe').count(),0);
  report.checks.push('关闭弹窗清理iframe');assert.deepEqual(report.localPageErrors,[]);
 }catch(e){report.failure=e.message;await page.screenshot({path:path.join(out,'failure.png')});throw e;}
 finally{fs.writeFileSync(path.join(out,'CHECK.json'),JSON.stringify(report,null,2));await browser.close();}
 console.log(JSON.stringify({checks:report.checks,modes:report.modes.map(x=>({mode:x.mode,nativeType:x.nativeType})),mobile:report.mobile}));
})().catch(e=>{console.error(e);process.exitCode=1;});

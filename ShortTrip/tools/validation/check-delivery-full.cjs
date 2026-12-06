const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const out=path.resolve(__dirname,'../../runtime/output/playwright');
const base=process.env.SHORTTRIP_BASE_URL||'http://127.0.0.1:8795';
const url=base+'/atlas.html?job=0410433b133b4bf4b32acfda5e756fbf&request=1edc6ec39f944a808d1f80c9a7861d12&candidate=034df8f6218a337ffea40d4c&day=1';
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:false});
 const page=await browser.newPage({viewport:{width:1440,height:960},reducedMotion:'reduce'});
 const result={checks:[],modes:[],pageErrors:[],localResourceFailures:[]};
 page.on('pageerror',e=>result.pageErrors.push(e.message));
 page.on('requestfailed',r=>{if(r.url().startsWith(base))result.localResourceFailures.push({url:r.url(),error:r.failure()?.errorText});});
 page.on('response',r=>{if(r.url().startsWith(base)&&r.status()>=400)result.localResourceFailures.push({url:r.url(),status:r.status()});});
 async function reset(){await page.goto(url);await page.getByRole('button',{name:'路线详情',exact:true}).first().waitFor({timeout:45000});
  if(await page.locator('#aiPane').isVisible())await page.locator('#aiCollapse').click();}
 async function check(name,fn){await fn();result.checks.push(name);console.log(name);}
 try{
  await reset();
  await page.getByRole('button',{name:'路线详情',exact:true}).first().click();
  assert.equal(await page.locator('#rmMode option').count(),4);
  for(const mode of ['walk','car','transit','subway']){
   await page.getByLabel('出行方式',{exact:true}).selectOption(mode);
   if(await page.getByLabel('接驳日期',{exact:true}).isVisible() && await page.getByLabel('接驳日期',{exact:true}).inputValue())await page.getByLabel('接驳日期',{exact:true}).fill('');
   await page.waitForFunction(()=>!document.querySelector('#rmRetry').disabled,{timeout:35000});
   const row=await page.evaluate(()=>({mode:document.querySelector('#rmMode').value,
    summary:document.querySelector('#rmNote').textContent,mapStatus:document.querySelector('#routeMapStatus').textContent,
    nativeFrame:document.querySelector('#routeMapSlot iframe')?.src,
    geometry:[...document.querySelectorAll('#routeMapSlot path.leaflet-interactive')].map(x=>x.getAttribute('d')),
    nav:document.querySelector('#rmNav').href}));
   assert.equal(row.mode,mode);assert.ok(row.nativeFrame?.startsWith('https://www.amap.com/ssr/embed/dir?'),JSON.stringify(row));assert.match(row.summary,/高德预计/);
   result.modes.push(row);await page.screenshot({path:path.join(out,'mode-'+mode+'.png')});
  }
  assert.notEqual(result.modes[0].nativeFrame,result.modes[1].nativeFrame);
  result.checks.push('四种出行方式分别核对耗时、切换高德原生地图和外链（地铁原图为公交）');
  await page.getByRole('button',{name:'关闭路线详情'}).click();
  await check('地点编辑菜单与时间修改表单',async()=>{
   await page.getByRole('button',{name:'编辑浙江省博物馆(之江馆区)',exact:true}).click();
   await page.getByRole('button',{name:'调整时间',exact:true}).click();
   await page.getByRole('button',{name:'试排并核验',exact:true}).waitFor();
   await page.screenshot({path:path.join(out,'edit-time-form.png')});
   await page.getByRole('button',{name:'取消',exact:true}).click();
  });
  await check('更换景点入口',async()=>{
   await page.getByRole('button',{name:'编辑浙江省博物馆(之江馆区)',exact:true}).click();
   await page.getByRole('button',{name:'换景点',exact:true}).click();
   await page.getByRole('button',{name:'试排并核验',exact:true}).waitFor({timeout:30000});
   await page.getByRole('button',{name:'取消',exact:true}).click();
  });
  await check('每日添加地点入口',async()=>{
   await page.getByRole('button',{name:'添加地点',exact:true}).first().click();
   await page.locator('#editView').waitFor();
   result.addPlaceText=await page.locator('#editView').innerText();
   await page.screenshot({path:path.join(out,'add-place.png')});
  });
  await reset();
  await check('方案比较面板',async()=>{
   await page.getByRole('button',{name:'比较方案',exact:true}).click();
   await page.locator('#modal:not([hidden])').waitFor();
   result.compareText=(await page.locator('#modalBox').innerText()).slice(0,1600);
   await page.screenshot({path:path.join(out,'compare-plans.png')});
  });
  await reset();
  await check('预订管理',async()=>{
   await page.getByRole('button',{name:'预订管理',exact:true}).click();
   await page.waitForFunction(()=>!document.querySelector('#planBody').textContent.includes('正在读取预订核对项'),{timeout:25000});
   result.bookingText=(await page.locator('#planBody').innerText()).slice(0,1600);
   assert.match(result.bookingText,/预订|参考|核对/);
  });
  await reset();
  await check('AI 修改对话入口',async()=>{
   await page.getByRole('button',{name:'AI助手',exact:true}).click();
   await page.getByRole('textbox',{name:'行程助手输入',exact:true}).waitFor();
   await page.screenshot({path:path.join(out,'ai-assistant.png')});
  });
  await reset();
  await check('地图的景点酒店美食筛选入口',async()=>{
   for(const name of ['景点','酒店','美食']){
    await page.getByRole('button',{name:new RegExp('^'+name+'(?: ✓)?$')}).click();
    await page.getByRole('button',{name:new RegExp('^'+name+'(?: ✓)?$')}).waitFor();
   }
   await page.screenshot({path:path.join(out,'poi-filters.png')});
  });
  await reset();
  await check('出发前核对面板',async()=>{
   await page.getByRole('button',{name:'出发前核对',exact:true}).click();
   await page.screenshot({path:path.join(out,'departure-review.png')});
  });
  assert.deepEqual(result.pageErrors,[]);
 }catch(e){result.failure=e.stack;
  await page.screenshot({path:path.join(out,'full-ui-failure.png')});
  result.failureDOM=await page.locator('#mapFilters').evaluate(e=>({html:e.outerHTML,style:getComputedStyle(e).cssText,
   buttons:[...e.querySelectorAll('button')].map(b=>({text:b.textContent,display:getComputedStyle(b).display,visibility:getComputedStyle(b).visibility}))}));throw e;}
 finally{fs.writeFileSync(path.join(out,'FULL_UI_CHECK.json'),JSON.stringify(result,null,2));await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../..');
const out=path.join(root,'runtime/output/playwright/feature-screenshots-20261206');
const base=process.env.SHORTTRIP_BASE_URL||'http://127.0.0.1:8795';
const confirm=base+'/atlas.html?new=1&request=e8c542a5a37a4d73a0543c1eb06c50d9';
const shanghai=base+'/atlas.html?job=acfa323bcb0f46e2bc03dc603a54b088&request=e8c542a5a37a4d73a0543c1eb06c50d9&candidate=4b5e8489579132d87f795a8c&day=2';
const wuhan=base+'/atlas.html?job=07ca86c5efea4b5b9e443f1691a010fd&request=ab605cc6f46e49b99cbc4e7f84108657&candidate=3215f5db3f0488d284c78666&day=1';
const hangzhou=base+'/atlas.html?job=0410433b133b4bf4b32acfda5e756fbf&request=1edc6ec39f944a808d1f80c9a7861d12&candidate=034df8f6218a337ffea40d4c&day=1';
const compareTrip=hangzhou.replace('034df8f6218a337ffea40d4c','78b4299fe6df9792d476c209');
const records=[];
async function save(page,device,name,title,caption){
 const dir=path.join(out,device);fs.mkdirSync(dir,{recursive:true});
 const file=path.join(dir,name+'.png');await page.screenshot({path:file,animations:'disabled'});
 records.push({device,file:path.relative(out,file),title,caption,url:page.url(),viewport:page.viewportSize(),deviceScaleFactor:2});
 fs.writeFileSync(path.join(out,'截图清单.json'),JSON.stringify(records,null,2));console.log(device+' '+title);
}
async function plan(page,url){
 await page.goto(url);await page.getByRole('button',{name:'路线详情',exact:true}).first().waitFor({timeout:45000});
 if(await page.locator('#aiPane').isVisible())await page.locator('#aiCollapse').click();
 await page.waitForFunction(()=>document.querySelector('#routeMapLoading')?.hidden,{timeout:45000});
 await page.waitForTimeout(900);
}
async function compare(page){
 await page.getByRole('button',{name:'比较方案',exact:true}).click();
 await page.locator('#modal:not([hidden])').waitFor();
 await page.locator('#modalBox .atlas-delta').first().waitFor();
 const options=await page.locator('#archiveCompare option').evaluateAll(es=>es.map(e=>({value:e.value,label:e.textContent})));
 const budget=options.find(x=>x.label.includes('预算优先'));
 if(budget)await page.locator('#archiveCompare').selectOption(budget.value);
}
async function editPreview(page){
 await page.getByRole('button',{name:'编辑武康路',exact:true}).click();
 await page.getByRole('button',{name:'调整时间',exact:true}).click();
 const fields=page.locator('#editView');
 const shift=t=>{const [h,m]=t.split(':').map(Number),n=h*60+m+15;return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');};
 const start=fields.locator('[name="start"]'),end=fields.locator('[name="end"]');
 await end.fill(shift(await end.inputValue()));
 await page.getByRole('button',{name:'试排并核验',exact:true}).click();
 await page.getByRole('heading',{name:'修改预览已通过核验',exact:true}).waitFor({timeout:70000});
 await page.getByRole('button',{name:'采用并保存',exact:true}).waitFor();
}
async function native(page, legIndex=2){
 await page.getByRole('button',{name:'路线详情',exact:true}).nth(legIndex).click();
 await page.getByLabel('出行方式',{exact:true}).selectOption('car');
 await page.waitForFunction(()=>!document.querySelector('#rmRetry').disabled,{timeout:30000});
 const frame=await(await page.locator('#routeMapSlot iframe').elementHandle()).contentFrame();
 await frame.getByText('更多选项',{exact:true}).waitFor({timeout:30000});
 await frame.locator('canvas').first().waitFor({state:'attached'});
 await page.waitForTimeout(8000);
}
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:false});
 try{
  const pc=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:2,reducedMotion:'reduce'});
  await pc.goto(confirm);await pc.getByRole('heading',{name:'确认旅行需求',exact:true}).waitFor();
  await save(pc,'PC端','01_需求确认与个性化','需求确认与个性化','真实原话拆为旅行信息、必须满足和希望满足，保留预算、预约、博物馆与本帮菜偏好。');
  await plan(pc,wuhan);
  await pc.getByRole('combobox',{name:'选择地图上的行程日期'}).selectOption('day-2');
  await pc.waitForTimeout(1000);
  await save(pc,'PC端','02_天气主题与行程地图','天气主题与行程地图','武汉真实行程，逐日时间线与地图联动；天气为查询结果，不人为改天气。');
  await plan(pc,compareTrip);await compare(pc);
  await save(pc,'PC端','03_方案比较与取舍','方案比较与取舍','展示同一需求下的真实备选，解释费用、交通与游览的优势和代价。');
  await plan(pc,shanghai);await editPreview(pc);
  await save(pc,'PC端','04_修改预览与约束复核','修改预览与约束复核','第三天武康路延长游览15分钟，真实试排并核验，保留原预约与返程；未采用修改。');
  await plan(pc,wuhan);await native(pc);
  await save(pc,'PC端','05_高德原生路线与路况','高德原生路线与路况','高德官方内嵌路线页，路线、交通颜色、卫星图和更多选项由高德提供。');
  const mobile=await browser.newPage({viewport:{width:430,height:932},deviceScaleFactor:2,isMobile:true,hasTouch:true,reducedMotion:'reduce'});
  await mobile.goto(confirm);await mobile.getByRole('heading',{name:'确认旅行需求',exact:true}).waitFor();
  await mobile.getByRole('heading',{name:'必须满足',exact:true}).scrollIntoViewIfNeeded();
  await save(mobile,'手机端','01_硬约束与偏好确认','硬约束与偏好确认','手机布局查看预算、交通、固定预约与兴趣菜系；由真实归档恢复。');
  await plan(mobile,shanghai);
  await mobile.getByRole('button',{name:'第2天11/28',exact:true}).click();
  await mobile.locator('.it').filter({hasText:'3.上海博物馆'}).first().scrollIntoViewIfNeeded();
  await save(mobile,'手机端','02_预约保护与逐日行程','预约保护与逐日行程','第二天15:00–16:00上海博物馆固定预约及前后接驳。');
  await plan(mobile,compareTrip);await compare(mobile);
  await save(mobile,'手机端','03_方案比较','手机端方案比较','在手机上比较方案的费用、接驳和其他取舍。');
  await plan(mobile,shanghai);await editPreview(mobile);
  await save(mobile,'手机端','04_修改预览','手机端修改预览','第三天武康路延长游览15分钟的真实核验预览，保留原方案和保存新版本的选择。');
  await plan(mobile,hangzhou);await native(mobile,0);
  await save(mobile,'手机端','05_高德原生导航','手机端高德原生路线','杭州南站到浙江省博物馆的高德原生路线地图，保留官方交互和版权。');
 }catch(e){console.error(e);throw e;}
 finally{await browser.close();}
 console.log('Saved '+records.length+' screenshots to '+out);
})().catch(e=>{process.exitCode=1;});

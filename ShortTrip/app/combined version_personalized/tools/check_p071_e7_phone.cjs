// Mobile acceptance against the live workbench and two archived QA itineraries.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.SHORTTRIP_PLAYWRIGHT || "playwright");

const root = process.env.SHORTTRIP_WORKBENCH_URL || "http://127.0.0.1:8795";
const output = process.argv[2];
const demo = {job:"9b1392dd08a443939a67d0f62a157d81", candidate:"4b5e8489579132d87f795a8c"};
const combination = {job:"01b135fda6c446b38440ab8716b0f4c2", candidate:"4c98df9bbd58c313bcc80b88",
  revision:"55350b07bb5546b1a8fbe374c6af0bc5", day:3};
const report = {origin:root, modelResponses:"live", viewport:{width:390,height:844}, tasks:{}, browserErrors:[]};

const url = args => root + "/?" + new URLSearchParams(args);
const shot = (page, name) => page.screenshot({path:path.join(path.dirname(output), name + ".png")});
const endpoint = (op, params) => root + "/api/itinerary-edits/" + op + "?" + new URLSearchParams(params);
const modal = page => page.locator("#editView");
const button = (page, name) => page.getByRole("button", {name, exact:true});
const settled = (page, id) => page.waitForResponse(async response => {
  if (!response.url().includes("/itinerary-edits/state?id=" + id)) return false;
  const body = await response.json();
  return !["starting","planning"].includes(body.state);
}, {timeout:65000});
const originalPlan = async request => {
  const response = await request.get(root + "/api/personalized/job?" + new URLSearchParams({id:demo.job}));
  assert.equal(response.status(), 200);
  return (await response.json()).group.versions.find(v => v.id === demo.candidate).plan;
};

async function open(page, args) {
  await page.goto(url(args), {waitUntil:"domcontentloaded"});
  await page.locator("#archiveChoice").waitFor();
}

async function ask(page, text) {
  const input = page.locator("#askInput");
  if (!(await input.isVisible())) await button(page, "AI助手").click();
  await input.fill(text);
  const pending = page.waitForResponse(r => r.url().endsWith("/itinerary-edits/assist") &&
    r.request().method() === "POST", {timeout:35000});
  await page.locator("#sendBtn").click();
  const response = await pending;
  assert.equal(response.status(), 200);
  const result = await response.json();
  return {request:response.request().postDataJSON(), result};
}

async function mapHandoff(page) {
  const results = [];
  for (const width of [360,390,430]) {
    await page.setViewportSize({width,height:844});
    await open(page, {...demo, day:2});
    await page.locator("#mapFab").click();
    const day = page.locator("#mapDaySelect");
    assert.equal(await day.inputValue(), "day-2");
    await day.selectOption("day-3");
    await page.waitForURL(u => u.searchParams.get("day") === "3");
    await page.locator("#map .pin:not(.dim)").first().waitFor();
    const markers = await page.locator("#map .leaflet-marker-icon:has(.pin:not(.dim))").all();
    let clicked = false;
    for (const marker of markers) {
      const pin = marker.locator(".b");
      if (await pin.click({trial:true,timeout:550}).then(() => true, () => false)) {
        await pin.click();
        clicked = true;
        break;
      }
    }
    assert.ok(clicked, "A visible stop on day 3 is selectable");
    const popup = page.locator("#mapStop .pp");
    const focus = popup.getByRole("button", {name:"在行程中查看",exact:true});
    const id = await focus.getAttribute("data-pp-focus");
    if (width === 390) await shot(page, "phone-map");
    await focus.click();
    const stop = page.locator(`.it.hl[data-uid="${id}"]`);
    await stop.waitFor();
    assert.equal(await page.locator("#planBody").isVisible(), true);
    const timelineDay = page.locator("#dayJumpSelect");
    if (await timelineDay.isVisible()) {
      assert.equal(await timelineDay.inputValue(), "day-3");
    } else {
      assert.equal(await page.locator("#dayChips .on").getAttribute("data-sec"), "day-3");
    }
    assert.equal(await stop.evaluate(el => document.activeElement === el), true);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    results.push({width, day:3, highlighted:id});
    report.tasks.map = results;
  }
  await page.setViewportSize(report.viewport);
}

async function editMenu(page, activity, action) {
  await page.locator(`[data-plan-edit="${activity._uid}"]`).click();
  await button(page, action).click();
}

async function checkLunchAndConflict(page, request, initial) {
  const day2 = initial.itinerary[1].activities;
  const meal = day2.find(a => a.position === "沪西老弄堂面馆(广东路店)");
  const alternative = "令谷花开·惊世料理(湖北路店)";
  await open(page, {...demo, day:2});
  await editMenu(page, meal, "换饭店");
  await page.locator('#searchEditPlaces input[name="q"]').fill(alternative);
  await modal(page).getByRole("button", {name:"搜索",exact:true}).click();
  await page.locator("#editPlaces option").filter({hasText:alternative}).waitFor({state:"attached"});
  await page.locator("#editPlaces").selectOption(alternative);
  const trial = page.waitForResponse(response => response.url().endsWith("/itinerary-edits/preview") &&
    response.request().postDataJSON().action === "replace");
  await page.locator("#checkReplacement").click();
  const started = await (await trial).json();
  const state = await (await settled(page, started.id)).json();
  report.tasks.mealReplacement = {state:state.state, id:started.id, message:state.message};
  assert.equal(state.state, "complete", JSON.stringify(report.tasks.mealReplacement));
  await modal(page).getByRole("heading", {name:"修改预览已通过核验"}).waitFor({timeout:65000});
  const replacement = await modal(page).innerText();
  assert.match(replacement, /令谷花开/);
  assert.match(replacement, /用餐前后接驳/);
  assert.match(replacement, /预约、返程和原需求经过复核/);
  await shot(page, "phone-meal-preview");
  await button(page, "返回原方案").click();
  Object.assign(report.tasks.mealReplacement, {verified:true, preview:replacement});

  const visit = day2.find(a => a.position === "人民广场");
  await editMenu(page, visit, "调整时间");
  await modal(page).locator('[name="start"]').fill("14:30");
  await modal(page).locator('[name="end"]').fill("15:30");
  const rejected = page.waitForResponse(async response => {
    if (!response.url().includes("/itinerary-edits/state?")) return false;
    return (await response.json()).state === "edit_conflict";
  }, {timeout:65000});
  await page.locator("#checkTimeEdit").click();
  const rejection = await (await rejected).json();
  const message = modal(page).getByText(rejection.message, {exact:true});
  await message.waitFor();
  assert.match(rejection.message, /预约|固定|锁定/);
  assert.equal(await page.locator("#adoptEdit").count(), 0);
  assert.deepEqual(await originalPlan(request), initial);
  await shot(page, "phone-reservation-conflict");
  await modal(page).getByRole("button", {name:"关闭",exact:true}).click();
  report.tasks.conflict = {state:rejection.state, message:rejection.message, originalUnchanged:true};
}

async function checkCombination(page, request) {
  await open(page, combination);
  await page.locator(".current-revision").waitFor();
  const input = "第3天下午轻松一点，把上海自然博物馆的游览从12:57–13:42改为12:57–13:27，晚饭换附近的本帮菜，保留15:00上海博物馆预约。";
  const response = await ask(page, input);
  report.tasks.combination = {interpretation:response.result};
  assert.equal(response.result.state, "proposal", JSON.stringify(response.result));
  assert.equal(response.result.proposal.pace_period, "afternoon");
  await button(page, "查看修改清单").click();
  assert.match(await modal(page).innerText(), /本帮菜/);
  await button(page, "一起试排").click();
  await modal(page).getByRole("heading", {name:"修改预览已通过核验"}).waitFor({timeout:65000});
  const preview = await modal(page).innerText();
  assert.match(preview, /13:27/);
  assert.match(preview, /上海博物馆 15:00 保留/);
  report.tasks.combination.preview = preview;
  await shot(page, "phone-combination");

  await button(page, "采用并保存").click();
  await page.waitForURL(u => u.searchParams.has("revision") && u.searchParams.get("revision") !== combination.revision);
  const saved = new URL(page.url()).searchParams.get("revision");
  const state = await (await request.get(endpoint("state", {id:saved}))).json();
  assert.equal(state.group.versions[0].revision.adopted, true);
  const liveLocks = state.group.versions[0].plan.itinerary.flatMap(day =>
    day.activities.filter(item => item._lock).map(item => [day.day, item._lock, item.start_time]));
  assert.ok(liveLocks.some(([day,lock,start]) => day === 3 && lock === "reservation" && start === "15:00"));
  assert.ok(liveLocks.some(([day,lock,start]) => day === 4 && lock === "departure" && start === "11:10"));
  await page.goto(root, {waitUntil:"domcontentloaded"});
  await page.locator("#menuBtn").click();
  const savedLink = page.locator(`#drawerList a[href*="${saved}"]`).first();
  await savedLink.click();
  await page.waitForURL(u => u.searchParams.get("revision") === saved && u.searchParams.get("day") === "3");
  await page.locator(".current-revision").waitFor();
  let timeline = await page.locator("#sec-day-3").innerText();
  assert.match(timeline, /13:27/);
  assert.match(timeline, /15:00/);
  report.tasks.reopen = {saved, day:3, locks:liveLocks};
  await shot(page, "phone-reopened");

  await page.locator("#moreBtn").click();
  await button(page, "修改记录").click();
  await button(page, "打开原方案").click();
  await page.waitForURL(u => !u.searchParams.has("revision") && u.searchParams.get("candidate") === combination.candidate);
  await page.locator(".current-revision").waitFor({state:"hidden"});
  timeline = await page.locator("#sec-day-3").innerText();
  assert.match(timeline, /15:00/);
  const stillSaved = await (await request.get(endpoint("state", {id:saved}))).json();
  assert.equal(stillSaved.group.versions[0].revision.adopted, true);
  report.tasks.restore = {original:combination.candidate, savedStillAvailable:true};
}

async function main() {
  const browser = await chromium.launch({headless:true,channel:"chrome"});
  try {
    const context = await browser.newContext({viewport:report.viewport,isMobile:true,hasTouch:true,
      deviceScaleFactor:2,reducedMotion:"reduce"});
    const page = await context.newPage();
    page.on("pageerror", e => report.browserErrors.push(e.message));
    page.setDefaultTimeout(14000);
    const initial = await originalPlan(context.request);
    assert.equal(initial.itinerary.filter(day => day.activities.some(a => a.type === "lunch")).length, 4);
    await open(page, demo);
    const ambiguous = await ask(page, "帮我把午餐改到12点开始。");
    report.tasks.ambiguous = ambiguous;
    assert.ok(!ambiguous.request.day && !ambiguous.request.focus);
    assert.equal(ambiguous.result.state, "clarify");
    assert.ok(!ambiguous.result.operations && !ambiguous.result.proposal);
    await page.getByText(ambiguous.result.message, {exact:true}).waitFor();
    await shot(page, "phone-clarify");
    await open(page, {...demo, day:2});
    const explicit = await ask(page, "把第二天的午餐改到12:15–13:15。");
    report.tasks.explicit = explicit;
    assert.equal(explicit.result.state, "action", JSON.stringify(explicit.result));
    const lunch = initial.itinerary[1].activities.find(a => a.type === "lunch");
    assert.deepEqual(explicit.result.operations, [{action:"time",activity:lunch._uid,start:"12:15",end:"13:15"}]);
    await checkLunchAndConflict(page, context.request, initial);
    await mapHandoff(page);
    await checkCombination(page, context.request);
    assert.deepEqual(report.browserErrors, []);
    report.passed = true;
  } catch (error) {
    report.error = error.stack;
    throw error;
  } finally {
    fs.writeFileSync(output, JSON.stringify(report,null,2));
    await browser.close();
  }
}

main().catch(error => {console.error(error);process.exitCode=1;});

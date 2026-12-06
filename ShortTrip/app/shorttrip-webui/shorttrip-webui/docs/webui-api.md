# 行程助手网页 ⇄ 后端接口约定

## 启动后端（已实现：`webui/backend/server.py`）

```bash
# 1. 准备 chinatravel-five-city（规划器 + 12 城数据），装好它的 requirements
git clone https://github.com/ruojimy/chinatravel-five-city ../chinatravel-five-city
# 2. 高德 Web 服务 key（路线规划用），三选一：
export AMAP_KEY=你的key            # 或写到 ../chinatravel-five-city/.secrets/amap.key，或 .env 里 AMAP_KEY=
# 3. 启动（只用标准库，网页和接口同一个端口）
python webui/backend/server.py --five-city ../chinatravel-five-city
#   可选：--python 指定装了 five-city 依赖的解释器；--llm http://127.0.0.1:18080 对话模型；--port 8000
# 4. 打开 http://127.0.0.1:8000 （同源自动进入 http 模式，不用加 ?api=）
```

| 后端模块 | 作用 |
| --- | --- |
| `backend/server.py` | HTTP 服务、存储（`webui/data/store.json`）、规划任务、对话转发 |
| `backend/plan_worker.py` | 子进程里调用 five-city 的 `ConstraintPlannerV2`，输出 ChinaTravel 行程 JSON |
| `backend/amap_route.py` | 高德 v5 驾车 / 步行 / 公交路径规划，返回折线、路况分段、公交分段；缓存在 `webui/data/route_cache/` |
| `export_plan.py` | 补坐标；后端启动时会把 five-city 的数据库（含西安）加入查找范围 |

没有高德 key 时，`/api/route` 返回 `source: "estimate"`（直线 × 1.3），页面标「估算」。

网页（`webui/`）所有数据都经过 `webui/api.js` 里的 `window.API`。有两种模式：

| 模式 | 怎么开 | 数据从哪来 |
| --- | --- | --- |
| mock（默认） | 直接打开 | `webui/data/trips.js`（`export_plan.py` 生成），编辑存在浏览器 localStorage，规划任务是假的进度 |
| http | 网址加 `?api=http://127.0.0.1:8000` | 下面这些接口 |

**接后端只需要实现下面的 HTTP 接口，前端不用改。** 如果后端字段不一样，就改 `api.js` 里对应的函数做转换，`app.js` 不用动。

## 数据结构（视图模型）

### TripGroup：一段对话里的一个行程，有多个版本

```jsonc
{ "id": "hz3d", "title": "杭州3日游…", "versions": [Trip, Trip] }  // 最后一个是最新版本
```

### Trip

```jsonc
{
  "id": "hz3d-v2",
  "title": "杭州3日游：西溪湿地+西湖全景",
  "query": "当前位置上海。我和朋友计划去杭州玩三天…",  // 左栏这一版对应的用户消息
  "guide": "# ✈️ 旅行导览\n## 📍 目的地印象\n**杭州**…\n- 去 [[西溪国家湿地公园]] …", // 左栏 AI 回复，markdown
  "thinking": "深度思考内容（可选，点「深度思考已完成」展开）",
  "startCity": "上海", "city": "杭州", "people": 2,
  "startDate": null,          // "2026-12-01"，用户在顶栏设置
  "totalCost": 3588,
  "missing": [],              // 找不到坐标的地点名（页面会提示）
  "days": [ { "day": 1, "title": null, "note": "", "items": [Item] } ],  // title 为 null 时自动生成「第1天 · A→B→C」
  "pending": [Item],          // 待安排
  "note": "",                 // 备注
  "edited": false,            // 用户手动改过（页面会提示时间为估算）
  "raw": { }                  // 原始 ChinaTravel plan（可选，导出时用）
}
```

`guide` 支持的 markdown：`# 大标题`、`## 小标题`、`- 列表`、`**粗体**`。地名写成 `[[名称]]` 会变成可点击的链接；如果它在行程里，后面还会带一个 ✓。

### Item：行程里的一项

```jsonc
{
  "uid": "唯一ID",
  "kind": "attraction",       // attraction | restaurant | hotel | station | airport | shopping
  "type": "attraction",       // ChinaTravel 原始类型：attraction/breakfast/lunch/dinner/accommodation/train/airplane
  "name": "西溪国家湿地公园",   // 显示名（火车是「上海虹桥站 → 杭州东站」）
  "place": "西溪国家湿地公园",  // 数据库地点名
  "pos": [30.27289, 120.0715], // [纬度, 经度]，null 则不上地图
  "start": "09:50", "end": "12:00",
  "price": 70, "cost": 140, "tickets": 2,
  "code": "G7501",            // 车次 / 航班号
  "duration": { "min": 1, "max": 2 },  // 建议游玩小时数 → 「建议玩1-2小时」
  "hours": "07:30-17:00",     // 开放/营业时间 → 「07:30-17:00开放」
  "category": "公园",          // 景点类型 / 菜系 / 房型
  "dishes": ["东坡肉"],
  "image": null,              // 【坑】图片 URL，没有就显示渐变色占位
  "rating": null,             // 【坑】评分
  "note": "",
  "leg": Leg | null,          // 从上一项到这一项的交通；null 时前端按直线距离估算，并标注「估算」
  "raw": { }                  // 原始 activity（回传后端时可以直接用）
}
```

### Leg / Segment

```jsonc
{ "mode": "taxi", "minutes": 50, "km": 18.8, "cost": 52.5,
  "segments": [ { "mode": "walk|taxi|metro|bus", "from": "A", "to": "B",
                  "fromPos": [lat, lng], "toPos": [lat, lng], "minutes": 5, "km": 0.3, "cost": 0,
                  "path": [[lat, lng], ...] } ] }   // 【坑】沿道路的折线（高德/百度路径规划），没有就画直线
```

地图上 `walk` 画虚线，其他方式画实线。

**交通方式浮层**（点交通行弹出：驾车 / 公共交通 / 步行 / 直线距离 / 批量更改同城交通方案）：

```jsonc
"leg": { ..., "options": [                       // 【坑】三种方式的真实结果（高德/百度路径规划）
  { "mode": "car",     "minutes": 3,  "km": 0.71, "cost": 13, "path": [[lat,lng],...], "segments": [...] },
  { "mode": "transit", "unavailable": true },     // 显示「无可用路线」
  { "mode": "walk",    "minutes": 2,  "km": 0.08, "path": [...] } ] }
```

- 没有 `options` 时：规划器给的方式标「规划方案」，其他方式按直线距离 × 1.3 估算，标「估算」。
- 用户的选择存在 `Item.legChoice`（`car` / `transit` / `walk`），随 `PUT /api/trips/:id` 一起保存；后端可以据此重算时间。
- 「导航」会打开高德网页导航（`uri.amap.com/navigation`），坐标按高德坐标系处理。

### Poi：地图上的推荐地点、替换候选、收藏

```jsonc
{ "id": "attraction:灵隐寺", "name": "灵隐寺", "kind": "attraction", "pos": [lat, lng],
  "info": { "类型": "历史古迹", "开放": "06:30-17:45", "门票": "75" },   // 弹窗里展示，键值随意
  "rating": null,  // 【坑】评分，「5分以上」筛选用；null 视为不过滤
  "heat": null,    // 【坑】热度，聚合列表里的 🔥5.2，并按它排序
  "image": null }
```

## 接口

| 方法 / 路径 | 请求 | 返回 | 页面上的位置 |
| --- | --- | --- | --- |
| `GET /api/trips` | — | `TripGroup[]` | 启动；左上 ☰ 我的行程 |
| `PUT /api/trips/:id` | `Trip` | `Trip`（可以重算时间/交通后返回） | 中栏任何编辑后约 0.6 秒自动保存 |
| `POST /api/plan` | `{text}` | `{jobId}` | 新建行程时在左栏发消息 |
| `POST /api/trips/:id/revise` | `{instruction}` | `{jobId}` | 左栏说「调整/换成/删掉…」 |
| `GET /api/jobs/:jobId` | — | `{status, progress:{step, steps[], message}, result?: Trip, error?}` | 左栏进度卡片，每 1.5 秒轮询一次 |
| `POST /api/chat` | `{tripId, messages:[{role, content}]}` | `text/event-stream`，每条 `data: {"delta":"…"}`；或 JSON `{text}` | 左栏普通问答 |
| `POST /api/optimize` | `{items: Item[]}` | `Item[]`（新顺序） | 「顺路优化」 |
| `POST /api/alternatives` | `{city, item:{kind,pos,place,name}}` | `Poi[]` | 卡片右侧 ↻ 替换 |
| `GET /api/route?from=lat,lng&to=lat,lng&mode=car\|transit\|walk&city=杭州` | — | `Route` | 交通浮层、路线详情弹窗 |
| `POST /api/routes` | `{city, legs:[{from:[lat,lng], to, mode}]}` | `Route[]` | 打开某天时批量拉当前方式的真实路线，画到地图上 |
| `GET /api/health` | — | `{ok, fiveCity, amap, amapCalls}` | 排查用 |
| `GET /api/pois?city=&kind=&bbox=` | — | `Poi[]` | 地图顶部筛选（景点/酒店/美食/购物/机场/火车站） |
| `GET /api/favorites`、`PUT /api/favorites` | `Poi[]` | `Poi[]` | 收藏 |
| `GET /api/inspirations?city=` | — | `[{title, desc, image, pois[]}]` | 「旅行灵感」tab |
| `GET /api/trips/:id/bookings`（未实现，前端暂时本地计算） | — | `[{itemUid, day, name, kind, code, start, price, status, url}]` | 「预订管理」tab |
| `POST /api/feedback` | `{score, text, tripId}` | `{ok}` | 「满意度调研」 |

`status` 取 `queued` / `running` / `done` / `failed`。`revise` 完成后返回的 `Trip` 会作为这一组的新版本追加，左栏出现「保留新版本 / 回到上一个版本」。

### 出发前天气与营业

抽取地点与天气信息时只读外部服务。接口返回观察、来源和适用日期，规划归档保持独立。

| 方法 | 参数 | 返回 |
|---|---|---|
| `GET /api/day-facts/place` | `city`、`kind`、`name`、`pos`（`lat,lng`），可选 `date` | `matched`（同名近坐标）、`site_match`（已知景区，待核对入口）、`ambiguous`、`unmatched` 或 `unavailable`。营业数据按 `todayDate` 与常规周时段区分。部分地点有 `official` 公告信息。 |
| `GET /api/day-facts/weather` | `city`、`start`、`days` | `forecast` 返回发布时刻、每日白天和夜间天气，以及 `dayTemp` 和 `nightTemp`（摄氏度）。缺失字段保留空值。整个区间过远返回 `outside_forecast`。 |

### 预订核对

预订页从行程快照取得参考价，从静态的 `data/booking-sources.json` 读取已核验的官网入口。用户勾选「我已预订」后，在本浏览器按行程、日期和预订条件保存标记。房价、余房和门票名额由用户到相应官方页面核对。

### Route（`/api/route` 返回）

按出发时刻查询公交或地铁时，增加 `departure=2026-11-23T12:25`（目的地当地时间，精确到分钟）。`mode=transit` 使用高德推荐策略，`mode=subway` 选择含地铁的方案。返回的 `requestedDeparture` 表示查询针对的出发时刻，`retrievedAt` 表示实际查询时间，`durationSeconds` 用于计算到达余量。缺少有效线路、耗时或权限时返回 `unavailable: true` 和原因。带日期的请求逐次查询，原归档的时间和费用仍可独立查看。

```jsonc
{ "ok": true, "source": "amap",          // amap = 高德实时规划；estimate = 估算（reason 说明原因）
  "mode": "car", "km": 2.8, "minutes": 6, "cost": 20,   // car 的 cost 是高德给的打车费估计
  "lights": 5, "straightKm": 2.1,
  "path": [[lat,lng], ...],               // 整条路线
  "tmcs": [{"status": "畅通|缓行|拥堵|严重拥堵|未知", "color": "#1db35b", "path": [...]}],   // 仅驾车，路况着色
  "steps": [{"instruction": "沿天目山路向东行驶468米", "road": "天目山路", "km": 0.47, "minutes": 1.2, "path": [...]}],
  "segments": [{"type": "walk|subway|bus|railway", "name": "地铁1号线(湘湖--临平)", "from": "龙翔桥", "to": "凤起路", "stops": 4, "km": 2.2, "minutes": 5, "path": [...]}],  // 仅公交
  "unavailable": true }                    // 公交无方案时
```


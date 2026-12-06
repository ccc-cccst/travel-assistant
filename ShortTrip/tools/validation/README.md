# 浏览器验收脚本

普通使用不需要 Node 或这些脚本。开发者复查时先启动 8795，再安装 Node.js 和 Chrome。

在交付根目录运行：

```powershell
npm install --prefix tools/validation playwright-core
node tools/validation/check-delivery-full.cjs
node tools/validation/check-curated-delivery.cjs
node tools/validation/check-native-map.cjs
```

前者操作出行方式、编辑入口、方案比较、预订管理、AI 入口与地点筛选；后者打开 18 条精选记录并切换每天地图。结果写入 `runtime/output/playwright`（新的运行输出；已有证据已整理到 `docs/验收记录/浏览器`）。会使用本机配置查询地图，可能消耗高德配额。不会提交新的云端规划或自动采用行程修改。

可只复查一条：`node tools/validation/check-curated-delivery.cjs <job ID>`。未配置高德时已有缓存可用于绘图，四方式实时查询不保证成功。

`check-native-map.cjs` 用普通有界面 Chrome 验收路线详情：高德 iframe 的起终点、模式、路线卡、地图和手机尺寸。无头 Chrome 实测会被高德重定向到旧首页，不能把该页面的加载事件当作原生路线成功。截图需要实际检查线路和底图，canvas 存在只表示初始化。此脚本使用本次武汉验证记录，复制到新环境需保留该记录或替换脚本中的测试 URL。

独立副本验证可先设置 `$env:SHORTTRIP_BASE_URL="http://127.0.0.1:8895"`；未设置时默认 8795。浏览器脚本会生成 runtime/output/playwright，不提交新模型规划或自动采用修改。

并发加载问题的复现工具：`node tools/validation/bootstrap-diagnostic.cjs`，4 轮×3 标签页，仅检查本机脚本初始化，不生成新行程。结果为 runtime/output/playwright/BOOTSTRAP_DIAGNOSTIC.json；请查看拒绝连接和页面错误，不能只看脚本退出。

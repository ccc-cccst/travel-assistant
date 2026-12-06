# ShortTrip

懂偏好、可核验、可调整的旅行规划助手。项目把模型需求理解与行程构想、程序试排、独立核验和 PC / 手机地图工作台连接起来。

**当前完整功能版在 [ShortTrip/](ShortTrip/README.md)，`main` 为默认运行入口。** 根目录的 ChinaTravel、reproduction 等早期复现代码保留，当前运行请使用 ShortTrip 子目录。

[完整功能项目](https://github.com/ccc-cccst/travel-assistant/tree/main/ShortTrip) · [配置与交付说明](DELIVERY.md) · [固定版本与演示附件](https://github.com/ccc-cccst/travel-assistant/releases/tag/v2026.12.06-complete)

![逐日时间线、天气主题与真实路线](docs/screenshots/workbench-desktop.png)

## 直接运行

需要 Windows 64 位 Python 3.12。固定版本包括十二城数据、已有路线几何、18 条精选行程、必要示例及 59 个离线依赖包。

```powershell
git clone --config core.longpaths=true --branch main https://github.com/ccc-cccst/travel-assistant.git
cd travel-assistant/ShortTrip
.\Demo.cmd
```

如需复查本次定稿快照，可下载 [v2026.12.06-complete](https://github.com/ccc-cccst/travel-assistant/tree/v2026.12.06-complete)；`main` 包含同一完整版及后续说明更新。

首次启动安装 Python 依赖并从随附 gzip 种子还原地点目录数据库。默认工作台为 http://127.0.0.1:8795/atlas.html?new=1 ，精选行程为 http://127.0.0.1:8795/archive-library.html 。没有启动本机服务时，这些地址不能直接访问。

要生成新行程或查询实时信息，运行 Configure.cmd 配置自己的 DeepSeek / 高德 Web 服务 Key，然后用 Start.cmd。已有存档无需重新调用模型；底图和高德原生页面仍需网络。

## 主要能力

- 自然语言与表单输入：保留硬约束、偏好、原文、冲突和待确认项。
- 构想与试排：模型及程序提出安排，程序补全交通、住宿、景点与用餐，再独立核验。
- 方案比较：逐项展示费用、接驳、步行与游览时间的取舍。
- 地图工作台：逐日路线与时间线联动，地点分类筛选，高德原生路线及外链。
- 行程调整：添加、更换、移除地点，调整时刻、顺路优化及 AI 修改，先预览再采用，保留预约与返程。
- 保存与核对：已有方案和修改重开，天气、营业信息与出发前事项核对。

天气目前只查询展示，不自动改变规划。酒店、门票为参考信息，余房、票额和预约需在官方入口确认。

## 云端 / 本地模型

云端使用项目现有 deepseek-flash 接口，需要自己的账号与 API Key。本地保留 Qwen3.5-4B Q8 入口，权重和运行器按 [固定版本下载与配置](ShortTrip/docs/使用说明/本地模型下载与配置.md) 准备，不把几 GB 模型二进制放入 Git。

两个模型入口均保留；模型构想可能失败并转入程序恢复，配置成功不表示每个需求一定能得到可行方案。

## 报告与演示材料

- [报告 PDF](report/ShortTrip_Report.pdf) 与 [LaTeX 源码](report/latex/ShortTrip_Final_Report.tex)
- [演示视频、PPT 与报告附件](https://github.com/ccc-cccst/travel-assistant/releases/tag/v2026.12.06-complete)
- [主要功能演示步骤](ShortTrip/docs/使用说明/演示步骤.md)
- [实验协议、汇总与相关源代码](report/materials/evidence/)
- [当前打包与复查说明](DELIVERY.md)

批量原始模型响应、个人配置、临时环境和完整运行日志不上传。历史实验汇总与复现脚本保留，既有研究结果不因打包调整而重写。

## 已验证范围

相关回归 20 项需求理解、9 项构想、4 项路线几何与 5 项数据还原测试通过。18 条精选存档覆盖 55 天、250 段路线。编辑表单、比较、预订核对、AI 入口及高德原图已实际操作；详情见 [精简版本复查](ShortTrip/docs/验收记录/精简复查.md)。没有将入口检查写成每个边界都完成全量端到端验收。

## 来源与协作

基于 ChinaTravel 研究框架与已有项目融合实现，原始源码、许可和数据来源说明保留在相应目录。参见 [第三方说明](THIRD_PARTY_NOTICES.md)。遵循 [协作流程](CONTRIBUTING.md)，完整版通过 PR 合并到 `main`，保留旧主分支历史与固定版本标签。

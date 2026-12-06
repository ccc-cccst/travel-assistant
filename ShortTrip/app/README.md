# 程序与正式数据

这里统一收纳应用实现，内部五个目录保留原有名称与相对位置，避免影响模块导入、数据快照定位和已有行程的读取。日常从上一层的 Start.cmd 启动，不单独双击网页文件。

| 看什么 | 位置 |
|---|---|
| 需求理解、个性化、构想与规划、核验、修改 | `combined version_personalized/chinatravel` |
| 用户行程、需求版本、修改与实验 | `combined version_personalized/result` |
| 共享规划核心、数据快照及本地模型 | `ShortTrip` |
| Atlas / 原版 UI、地图与网页后端 | `shorttrip-webui/shorttrip-webui/webui` |
| 数据集 | `datasets` |
| 独立体验评价 | `experience-scoring` |

完整说明见 [目录指南](../docs/使用说明/目录指南.md)。`result`、路线缓存和模型文件都属于要保留的成果或正式资产，不按临时文件删除。

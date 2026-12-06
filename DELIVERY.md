# 完整功能版交付说明

打开 [GitHub 仓库首页](https://github.com/ccc-cccst/travel-assistant) 即可查看完整功能版；应用源码、旅游数据、界面与已有行程位于 [main / ShortTrip](https://github.com/ccc-cccst/travel-assistant/tree/main/ShortTrip)。定稿快照 [v2026.12.06-complete](https://github.com/ccc-cccst/travel-assistant/tree/v2026.12.06-complete) 保留用于复查。报告和源码在 [report](report/ShortTrip_Report.pdf)，视频与 PPT 在 [Release](https://github.com/ccc-cccst/travel-assistant/releases/tag/v2026.12.06-complete)。

## 配置

Windows 64 位 Python 3.12 必须自行安装。59 个离线依赖包随源码提供；首次 Demo.cmd / Start.cmd 建立环境，并还原经过 SHA-256 核对的目录数据库。

- 云端：自己的 DEEPSEEK_API_KEY 与额度。
- 本地：[另行下载权重及运行器](ShortTrip/docs/使用说明/本地模型下载与配置.md)，准备合适硬件和驱动。
- 路线、天气与营业信息：自己的高德 Web 服务 AMAP_KEY 及对应权限；原生高德网页另需网络及兼容浏览器。

密钥由后端环境变量、个人 config/config.env 或 Windows 用户加密配置读取，不在仓库内。具体见 [配置与使用](ShortTrip/docs/使用说明/配置与使用.md)。

## 数据与实验

保留完整功能源代码、十二城冻结数据、18 条精选存档、采用过的修改、默认启动示例和必要回归夹具。压缩数据种子在首次启动时无损还原；完整目录数据库不会直接作为超大文件提交。

报告相关汇总、协议、图表脚本在 report/materials/evidence。批量历史原始响应和完整日志留在作者原工作区；不把它们当作运行功能的一部分重复上传。既有验收口径和后续精简复查均记录在项目 docs/验收记录中。

作者本地完整版本未删除或覆盖；本仓库是可独立运行的完整功能版，外部模型资源按固定链接准备。

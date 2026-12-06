# 工具

日常从根目录 Start.cmd / Configure.cmd / Demo.cmd / Stop.cmd 操作。

| 子目录 | 用途 |
|---|---|
| launcher | 启动器、凭据工具、PowerShell 入口及本地 Qwen 单独启停 |
| maintenance | 重新生成精选存档索引；交付文件与密钥扫描 |
| validation | 浏览器功能验证与界面截图，见该目录说明 |

维护命令在交付根目录执行：

```powershell
py -3.12 -B -X utf8 tools/maintenance/reindex_archives.py
py -3.12 -B -X utf8 tools/maintenance/package_delivery.py --scan-only
```

本次仅交付文件夹，不运行压缩打包。验证产生的临时结果统一在 `runtime/output/playwright`；经确认需保留的证据归入 `docs/验收记录`，正式展示截图归入 `项目材料/05_界面截图`。

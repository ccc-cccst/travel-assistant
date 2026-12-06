# 配置

推荐双击根目录 `Configure.cmd`，填写自己的 DeepSeek 与高德 Web 服务 Key；加密凭据按 Windows 用户保存，不在交付文件夹内。

也可将本目录的 `config.env.example` 复制为 `config.env` 后填写。后端环境变量优先，其次 `config/config.env`，最后本用户加密配置。旧根目录 `config.env` 仅作兼容回退；新配置统一放这里，真实密钥不要分享。

`VERSION.json` 记录版本、端口和正式模型位置。完整操作见 [配置与使用](../docs/使用说明/配置与使用.md)。

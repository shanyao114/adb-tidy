<div align="center">

<img src="src/adb_tidy/assets/icon.png" width="92" alt="ADB Tidy Icon" />

# ✦ ADB Tidy

**安卓无 Root 存储空间审计、安全缓存清理与可逆后台进程治理桌面工具**

[![License: MIT-NC](https://img.shields.io/badge/License-MIT--NC-2DD4BF?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-38BDF8?style=flat-square)](pyproject.toml)
[![GUI: PySide6](https://img.shields.io/badge/GUI-PySide6%20Qt6-10B981?style=flat-square)](requirements.txt)
[![No Root Required](https://img.shields.io/badge/Android-No%20Root%20Required-F59E0B?style=flat-square)](#核心特性)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-6366F1?style=flat-square)](#快速开始从源码运行)

**简体中文** · [English](README_EN.md) · [贡献规则指南](CONTRIBUTING.md)

</div>

![ADB Tidy Animated Promo](docs/promo.svg)

<details>
<summary>点击展开实机桌面端深色仪表盘截图</summary>

![Dashboard Dark](docs/screenshots/01_dashboard_dark.png)

</details>

---

## 核心特性

### 1. 坚持「先只读扫描 → 逐项勾选 → 重要项二次安全锁」
- **只读扫描零改动**：扫描阶段只读采集设备信息、存储目录、应用占用、进程与权限，支持扫描中途随时**一键取消**，绝不自动删除或改动任何内容。
- **四级风险分级 + 真实数值排序**：清晰标明 `🟢 安全` / `🟡 按需` / `🟠 谨慎` / `🔴 重点`；所有表格支持点击表头按真实字节、内存、CPU 耗时升降序排列。
- **重要文件 / 重要进程二次确认安全锁**：每次执行先展示完整目标明细；凡涉及**大体积/个人目录文件删除**、**清除应用数据 (`pm clear`)**、**冻结系统/厂商组件**、**修改微信/QQ/手表等重要保留应用**或**撤销无障碍/通知监听权限**时，强制弹出红色二次确认锁（勾选风险提示 + 输入 `确认` / `YES` 解锁）。

### 2. 智能存储扫描、孤儿残留检测与先备份后删
- **全机缓存 + 常见 App 深度规则**：覆盖原生 `pm trim-caches`、外部 `Android/data/*/cache`、`.thumbnails` / `.Trash`，以及 QQ 运行日志 (`msflogs`)、QQ 小程序旧版运行时（**自动保留最新版**）、QQ 音乐 `DataTransport` 边听边存缓存（**不动本地曲库**）。
- **已卸载应用残留目录自动检测**：交叉比对 `/sdcard/Android/data/*`、`Android/obb/*` 与设备安装包列表，揪出卸载 App 遗留的孤儿目录（删除前再次校验 `pm path` 确认未安装）。
- **MD5 实测去重 & 解压包核验**：同体积或 `(1)` 副本在设备端实算 `md5sum` 并在删除前一刻复核，只删副本保留主文件；压缩包仅在同目录存在非空解压文件夹时才建议清理。
- **过滤 `diskstats` 过期误报**：交叉比对 `dumpsys diskstats` 与 `pm list packages`，自动剔除缓存中已卸载的幽灵应用。
- **大文件右键「先备份到电脑 (`adb pull`)」**：大视频/文档删除前支持右键一键拉取备份到电脑，亦可复制路径或直开手机系统应用详情页。

![Storage Cleaner](docs/screenshots/02_storage_dark.png)

### 3. 后台进程、CPU 累计耗时、高权限治理与一键回滚
- **定位隐藏耗电大户**：采集开机以来各应用**累计 CPU 耗时**、内存 RSS、前台服务 (`isForeground=true`)、待机分组 (`standby-bucket`)、Doze 白名单、无障碍服务与通知监听。
- **精准权限手术（不误伤其他服务）**：撤销单个应用的无障碍或通知监听时，完整保留 GKD、Scene、桌面角标等其余服务。
- **操作前自动快照 & 一键回滚**：每次修改进程/权限前自动在本地 `~/.adb-tidy/snapshots/` 保存快照（无障碍、通知监听、Doze 白名单、待机分组与冻结包），可在「冻结恢复与日志」页**一键回滚**。
- **OEM 保护实测复验**：内置系统核心保护名单禁止误冻关键进程；冻结后自动复验 `pm list packages -d`，遇到 ColorOS 等系统保护拦截如实提示。

![Process Auditor](docs/screenshots/03_process_dark.png)

### 4. 零环境门槛：内置 ADB、USB 热插拔监听与无线调试
- **便携发行版开箱即用**：GitHub Releases 发布的 `ADB-Tidy-Windows-x64.zip` 已打包官方 Google `platform-tools`（附 `SHA256SUMS.txt`），解压双击 `ADB-Tidy.exe` 即用，无黑框 CMD 窗口，无需安装 Python 或 ADB。
- **一键官方 ADB 下载**：从源码运行若缺少 ADB，点击顶部横幅「一键下载官方 ADB」（或运行 `python scripts/fetch_adb.py`）自动拉取到 `vendor/platform-tools/`。
- **USB 热插拔自动识别 + 无线调试**：空闲时自动检测插拔与授权状态变更；内置「无线连接」弹窗支持 Android 11+ 无线配对 (`adb pair`) 与直连 (`adb connect`)。
- **智能连接排查引导**：未检测到设备、`unauthorized` 或 `offline` 时自动弹出场景化横幅与 5 步连接指南（排查仅充电线、切换「仅充电 ↔ 传输文件 MTP」、各品牌额外调试开关、5037 端口冲突及一键重启 ADB 服务）。
- **深浅双主题 & 偏好记忆**：自动记住主题、窗口尺寸、自定义 ADB 路径、大文件阈值和热插拔设置，并支持导出 Markdown 扫描报告。

| 冻结恢复、快照回滚与审计日志 | 浅色主题预览 |
| :---: | :---: |
| ![Recovery & Logs](docs/screenshots/04_recovery_dark.png) | ![Dashboard Light](docs/screenshots/05_dashboard_light.png) |

---

## 快速开始（从源码运行）

### 环境要求
- Python 3.10+
- `PySide6 >= 6.7`（唯一第三方依赖）

### 安装与启动
```bash
git clone https://github.com/shanyao114/adb-tidy.git
cd adb-tidy
pip install -r requirements.txt

# 可选：若本机没有 adb，可提前拉取官方 Platform-Tools 到 vendor/platform-tools/
python scripts/fetch_adb.py

# 1. 双击无黑框启动（推荐，自动隐藏 CMD 控制台窗口）
start.bat
# 或直接用 pythonw 运行
pythonw run.pyw
# 如需在终端查看调试输出：
python run.py --console
```

### 手机端准备
1. 进入 **设置 → 关于手机**，连续点击版本号开启「开发者选项」。
2. 开启 **USB 调试**（OPPO/一加建议开启「禁止权限监控」；小米建议开启「USB 调试（安全设置）」；华为/荣耀建议开启「仅充电模式下允许 ADB 调试」）。
3. 使用支持数据传输的线材连接电脑，下拉通知栏将 USB 模式切换为 **传输文件 (MTP)**，并在弹窗中勾选「一律允许」。

---

## 打包自带 ADB 的 Windows 便携版

```powershell
# 自动生成图标、拉取 Google 官方 ADB，并用 PyInstaller 打包 dist/ADB-Tidy-Windows-x64.zip + SHA256SUMS.txt
.\scripts\build_windows.ps1

# 或直接复用本地已有 platform-tools 目录
.\scripts\build_windows.ps1 -PlatformToolsDir "D:\path\to\platform-tools"
```

推送形如 `v0.1.0` 的 Git Tag 会自动触发 [.github/workflows/release.yml](.github/workflows/release.yml)，在云端构建自带官方 ADB 的便携版并附带 `SHA256SUMS.txt` 发布到 GitHub Releases。

---

## 外置规则库与社区贡献

所有厂商与 App 规则均外置在 [src/adb_tidy/data/rules.json](src/adb_tidy/data/rules.json)，同时支持在 `~/.adb-tidy/user_rules.json` 中自定义本地覆盖规则。欢迎查阅 [CONTRIBUTING.md](CONTRIBUTING.md) 提交 PR 补充更多机型与 App 规则！

## 运行测试

```bash
python -m unittest discover -s tests -v
```

## 开源许可与致谢

- 本项目代码采用 **[MIT-NC License（MIT 非商业许可协议）](LICENSE)** 开源：允许个人、学习与非商业用途自由使用、修改与分发（需保留版权声明），**禁止未经作者书面授权的任何商业用途、付费打包或倒卖**。
- 随发行版打包或由下载脚本获取的 Android SDK Platform-Tools (`adb`) 归 Google LLC 所有，遵循 Apache License 2.0，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

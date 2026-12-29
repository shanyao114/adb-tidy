# ✦ ADB Tidy

**安卓无 Root 存储空间审计、安全缓存清理与可逆后台进程治理桌面工具（基于 ADB + PySide6）**

*Cross-platform desktop GUI for read-only Android storage auditing, MD5-verified cleanup, and reversible background process/permission management via ADB — no root required.*

![Dashboard Dark](docs/screenshots/01_dashboard_dark.png)

---

## 核心特性

### 1. 坚持「先只读扫描，再逐项勾选，最后确认执行」
- **只读扫描零改动**：扫描阶段仅读取设备信息、目录体积、应用统计、进程与权限状态，绝不自动删除或修改任何内容。
- **四级风险标识**：清晰区分 `🟢 安全` / `🟡 按需` / `🟠 谨慎` / `🔴 重点`，大体积个人文件与后台进程默认**绝不自动勾选**。
- **执行前清单确认 + 重要项二次安全锁**：每次操作前展示完整目标明细；凡涉及**大体积/个人目录文件删除**、**清除应用数据 (`pm clear`)**、**冻结系统/厂商组件**、**修改微信/QQ/手表等重要保留应用**或**撤销无障碍/通知监听权限**时，自动触发红色**二次确认安全锁**（需勾选确认框 + 输入 `确认` / `YES` 解锁），防止误操作；执行后实时核验净释放空间（`df -k /data`）。

### 2. 智能存储扫描与防误删保护
- **全机缓存 + 常见 App 深度规则**：支持原生 `pm trim-caches`、外部 `Android/data/*/cache`、系统 `.thumbnails` / `.Trash`，以及 QQ 运行日志 (`msflogs`)、QQ 磁盘/广告缓存、QQ 小程序旧版运行时（**自动保留最新版**）、QQ 音乐 `DataTransport` 在线播放缓存（**绝不动本地已下载曲库**）。
- **MD5 实测去重 & 解压包核验**：自动发现同体积或 `(1)` 重复文件，在设备端实算 `md5sum` 且在删除前一刻再次复核，只删副本并保留主文件；压缩包仅在同目录存在非空解压文件夹时才建议清理。
- **解决 `diskstats` 过期误报**：交叉比对 `dumpsys diskstats` 与 `pm list packages`，自动剔除系统缓存中残留的已卸载应用。
- **大文件安全浏览**：独立列出 `>50 MB` 个人视频/文档/下载包，按体积排序，需手动勾选并二次警告确认。

![Storage Cleaner](docs/screenshots/02_storage_dark.png)

### 3. 后台进程、CPU 累计耗时与高权限审计
- **揪出隐藏耗电大户**：统计自开机以来各应用的**累计 CPU 耗时**、内存 RSS、前台服务 (`isForeground=true`) 与待机分组 (`standby-bucket`)，一眼定位像 Link to Windows、生活助手、智能建议等长期偷跑组件。
- **精准权限手术（不伤及其他服务）**：
  - 撤销单个应用的**无障碍权限 (`enabled_accessibility_services`)** 时，完整保留 GKD、Scene 等其他已开启服务。
  - 撤销**通知使用权 (`enabled_notification_listeners`)** 时，调用 `cmd notification disallow_listener` 并保留桌面角标监听。
  - 自由移出或恢复 **Doze 电池优化白名单 (`dumpsys deviceidle whitelist`)**。
- **可逆冻结与 OEM 保护实测复验**：内置系统核心白名单防止误冻关键进程；冻结后等待复验 `pm list packages -d`，如遇 ColorOS 等高版本系统的保护拦截会如实提示，绝不假报成功。

![Process Auditor](docs/screenshots/03_process_dark.png)

### 4. 一键冻结恢复、审计日志与深浅双主题
- 独立「冻结恢复与日志」页列出所有已冻结应用（`pm list packages -d`），点击即可 `pm enable` 一键恢复；同时支持手动加回 Doze 白名单与一键导出 **Markdown 扫描报告**。
- 内置 **深色（Midnight Slate） / 浅色（Crisp Porcelain）** 双主题实时切换。

| 冻结恢复与审计日志 | 浅色主题预览 |
| :---: | :---: |
| ![Recovery & Logs](docs/screenshots/04_recovery_dark.png) | ![Dashboard Light](docs/screenshots/05_dashboard_light.png) |

---

## 零环境门槛：内置 ADB 方案

为了让没有配置过环境变量的用户也能开箱即用，ADB Tidy 提供三级自动定位与内置机制：

1. **便携发行版（推荐普通用户）**：GitHub Releases 发布的 `ADB-Tidy-Windows-x64.zip` 已通过官方 GitHub Actions 自动打包进 Google 官方 `platform-tools`（`adb.exe` + 驱动 DLL），**解压后双击 `ADB-Tidy.exe` 即可运行，无需安装 Python 或 ADB**。
2. **源码运行一键自动下载**：从源码运行时若本机未安装 ADB，点击界面顶部横幅的 **「一键下载官方 ADB」**（或运行 `python scripts/fetch_adb.py`），即可直接从 Google 官方源下载并自动放到 `vendor/platform-tools/`。
3. **兼容已有环境与连接排查引导**：支持自动复用系统 `PATH` 中的 `adb` 或手动指定路径；未扫描到设备、处于 `unauthorized` 未授权或 `offline` 离线时自动弹出内联排查横幅与 5 步连接指南（线材检查、仅充电 ↔ 传输文件 MTP 切换、各品牌额外调试开关、5037 端口冲突排查及一键重启 ADB 守护进程）。

---

## 快速开始（从源码运行）

### 环境要求
- Python 3.10+
- `PySide6 >= 6.7`（唯一第三方依赖）

### 安装与启动
```bash
git clone https://github.com/<your-username>/adb-tidy.git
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
1. 进入手机 **设置 → 关于手机**，连续点击版本号开启「开发者选项」。
2. 在 **开发者选项** 中开启 **USB 调试**（部分机型若要调整后台权限/冻结应用，请一并开启「禁止权限监控」或「USB 调试（安全设置）」）。
3. 用数据线连接电脑，在手机弹窗中勾选「始终允许」并点击确定。

---

## 打包自带 ADB 的 Windows 便携版

项目提供一键打包脚本，会将 `adb.exe`、`AdbWinApi.dll`、`AdbWinUsbApi.dll` 与 `NOTICE.txt` 一并封入便携包：

```powershell
# 自动下载 Google 官方 ADB 并用 PyInstaller 打包成 dist/ADB-Tidy-Windows-x64.zip
.\scripts\build_windows.ps1

# 或直接复用本地已有的 platform-tools 目录
.\scripts\build_windows.ps1 -PlatformToolsDir "D:\path\to\platform-tools"
```

此外，推送形如 `v0.1.0` 的 Git Tag 会自动触发 `.github/workflows/release.yml`，在云端构建携带官方 ADB 的便携压缩包并发布到 GitHub Releases。

---

## 项目结构

```text
adb-tidy/
├── run.py                          # 源码快捷启动入口
├── start.bat                       # Windows 双击启动脚本
├── src/adb_tidy/
│   ├── core/
│   │   ├── adb.py                  # 线程安全 ADB 封装 + 内置/官方自动下载器
│   │   ├── models.py               # 强类型数据模型
│   │   ├── rules.py                # 三星/ColorOS/HyperOS/常用应用知识库与核心保护名单
│   │   ├── scanner.py              # 100% 只读全量扫描器（存储/MD5/diskstats/进程/权限）
│   │   ├── cleaner.py              # Toybox 兼容安全清理脚本生成与净释放校验
│   │   └── process_manager.py      # 权限精准移除、可逆冻结、OEM 拦截复验与报告导出
│   └── ui/
│       ├── main_window.py          # 主窗口、设备栏、异步进度与主题管理
│       ├── theme.py                # Dark / Light 现代 QSS 主题
│       ├── workers.py              # QThread 异步任务防止界面卡顿
│       └── tabs/                   # 概览仪表盘 / 存储清理 / 后台进程 / 冻结恢复与日志
├── scripts/
│   ├── fetch_adb.py                # 跨平台官方 ADB 下载脚本
│   └── build_windows.ps1           # PyInstaller + 内置 ADB 便携版打包脚本
├── tests/
│   └── test_core.py                # 核心解析与安全护栏单元测试
└── .github/workflows/
    ├── ci.yml                      # 多平台自动化测试
    └── release.yml                 # Tag 触发自动打包并发布 GitHub Release
```

## 运行测试

```bash
python -m unittest discover -s tests -v
```

## 开源许可与致谢

- 本项目代码采用 **[MIT-NC License（MIT 非商业许可协议）](LICENSE)** 开源：允许个人、学习与非商业用途自由使用、修改与分发（需保留版权声明），**禁止未经作者书面授权的任何商业用途、付费打包或倒卖**。
- 随发行版打包或由下载脚本获取的 Android SDK Platform-Tools (`adb`) 归 Google LLC 所有，遵循 Apache License 2.0，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

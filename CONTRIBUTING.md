# 贡献指南 (Contributing to ADB Tidy)

欢迎为 **ADB Tidy** 补充更多机型（三星 One UI、OPPO/一加 ColorOS、小米 HyperOS/MIUI、vivo OriginOS、华为/荣耀等）与常用应用的规则，或提交功能改进与 Bug 修复！

---

## 一、如何贡献包名与安全缓存规则（无需写 Python 代码）

所有规则均存放在 [`src/adb_tidy/data/rules.json`](src/adb_tidy/data/rules.json) 中：

### 1. 新增或补充应用/系统组件说明 (`packages`)
```json
"com.example.bloatapp": {
  "label": "应用中文名 (English Name)",
  "category": "厂商预装 / 遥测上报 / 电商购物",
  "risk": "high",
  "hint": "简明说明其后台行为及关闭后的影响。",
  "suggested_actions": ["doze_remove", "disable"],
  "keep_recommended": false
}
```
- `risk` 可选值：`"safe"` / `"moderate"` / `"caution"` / `"high"`
- `suggested_actions` 可选值：`"doze_remove"`、`"revoke_acc"`、`"revoke_nl"`、`"restrict"`、`"force_stop"`、`"disable"`、`"clear_data"`
- `keep_recommended`: 设为 `true` 时，用户在界面中试图冻结或修改该应用将**强制触发二次确认安全锁**（适用于核心聊天、支付、穿戴、笔记与常用工具）。

### 2. 新增安全外部缓存目录 (`safe_app_subdirs`)
```json
{
  "package": "com.example.app",
  "rel_path": "files/logs",
  "title": "示例应用运行日志 (logs)",
  "category": "App 日志与播放缓存",
  "description": "纯调试日志文件，清理不影响用户数据。"
}
```
⚠️ **安全红线**：`safe_app_subdirs` 绝不允许指向聊天数据库、已下载曲库、相册原图、用户收藏或用户接收文件目录！

### 3. 本地测试自定义规则
你可以在不改源码的情况下，于 `~/.adb-tidy/user_rules.json` 中新建同结构 JSON，在主窗口点击「偏好设置与规则 → 保存设置」即可立即热加载生效。

---

## 二、提交代码前检查清单

1. 运行全量单元测试确保通过：
   ```bash
   python -m unittest discover -s tests -v
   ```
2. 确认未将个人设备日志、截图隐私文件或 `vendor/platform-tools/` 二进制提交进 Git。
3. 涉及系统核心进程或不可逆删除的改动，必须补充对应单元测试。

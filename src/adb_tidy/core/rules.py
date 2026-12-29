from __future__ import annotations

from dataclasses import dataclass
from .models import RiskLevel


@dataclass(frozen=True)
class PackageRule:
    label: str
    category: str
    risk: RiskLevel
    hint: str
    suggested_actions: tuple[str, ...] = ()
    keep_recommended: bool = False


# Curated knowledge base for Samsung One UI, OPPO/OnePlus ColorOS, Xiaomi HyperOS/MIUI, and popular apps
PACKAGE_KB: dict[str, PackageRule] = {
    # --- Samsung One UI ---
    "com.microsoft.appmanager": PackageRule(
        "连接至 Windows (Link to Windows)",
        "跨端协同",
        RiskLevel.HIGH,
        "常见后台高 CPU 消耗源；如不使用 Windows 手机连接功能，建议关闭通知监听并停用。",
        ("revoke_nl", "disable"),
    ),
    "com.samsung.android.app.sreminder": PackageRule(
        "三星生活助手",
        "三星预装",
        RiskLevel.HIGH,
        "国行三星常驻双进程组件，常驻 Doze 白名单；如不用智能生活卡片，建议移出白名单并冻结。",
        ("doze_remove", "disable"),
    ),
    "com.samsung.android.smartsuggestions": PackageRule(
        "三星智能建议",
        "三星预装",
        RiskLevel.HIGH,
        "高优先级常驻系统推荐服务，长期累计 CPU 较高；不用智能推荐小组件可直接冻结。",
        ("disable",),
    ),
    "com.sec.android.easyMover": PackageRule(
        "三星换机助手 (Smart Switch)",
        "三星工具",
        RiskLevel.MODERATE,
        "换机完成后常残留数百 MB 数据并保留在 Doze 白名单；平时不用建议移出白名单并清理/冻结。",
        ("doze_remove", "clear_data", "disable"),
    ),
    "com.samsung.android.carlink": PackageRule(
        "三星车联 (CarLife/CarLink)",
        "三星预装",
        RiskLevel.HIGH,
        "常占用无障碍服务通道；不连接车机时建议关闭无障碍权限。",
        ("revoke_acc", "force_stop"),
    ),
    "com.samsung.android.bixby.agent": PackageRule(
        "Bixby 语音助手",
        "三星预装",
        RiskLevel.MODERATE,
        "常驻语音唤醒后台；不使用 Bixby 语音时可安全冻结。",
        ("disable",),
    ),
    "com.sec.android.diagmonagent": PackageRule(
        "三星诊断日志上报",
        "遥测上报",
        RiskLevel.MODERATE,
        "常驻系统诊断遥测进程；禁用后将于下次重启生效且不影响日常功能。",
        ("disable",),
    ),
    "com.sec.android.daemonapp": PackageRule(
        "三星天气守护服务",
        "三星预装",
        RiskLevel.MODERATE,
        "默认位于 Doze 白名单并常驻内存；不用桌面实时天气组件可移出白名单。",
        ("doze_remove", "force_stop"),
    ),
    "com.samsung.android.smartmirroring": PackageRule(
        "Smart View 无线投屏",
        "跨端协同",
        RiskLevel.MODERATE,
        "挂载通知监听权限；可仅撤销通知监听，不影响手动开启投屏。",
        ("revoke_nl", "force_stop"),
    ),
    "com.samsung.android.app.spage": PackageRule(
        "三星负一屏 (Samsung Free)",
        "三星预装",
        RiskLevel.MODERATE,
        "桌面负一屏资讯聚合进程；不使用负一屏时可冻结。",
        ("disable",),
    ),
    "com.sec.android.app.dexonpc": PackageRule(
        "Samsung DeX for PC",
        "跨端协同",
        RiskLevel.MODERATE,
        "PC 端有线 DeX 协同组件；不用 DeX 连电脑时可冻结。",
        ("disable",),
    ),
    "com.sec.android.app.shealth": PackageRule(
        "三星健康 (Samsung Health)",
        "健康穿戴",
        RiskLevel.MODERATE,
        "挂载常驻前台计步/同步服务；如不使用三星健康或手表同步可收紧/停用。",
        ("restrict", "force_stop"),
    ),
    "com.samsung.wearable.watch6plugin": PackageRule(
        "Galaxy Watch6 插件",
        "健康穿戴",
        RiskLevel.MODERATE,
        "手表连接核心插件；手表仍在连本机请保留，已换绑其他设备再停用。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.app.watchmanager": PackageRule(
        "Galaxy Wearable",
        "健康穿戴",
        RiskLevel.MODERATE,
        "三星穿戴设备管理主程序；仍连接手表/耳机请保留。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.app.notes": PackageRule(
        "三星笔记",
        "效率工具",
        RiskLevel.SAFE,
        "常用笔记应用，建议保留。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.service.aircommand": PackageRule(
        "S Pen 浮窗指令",
        "系统特性",
        RiskLevel.SAFE,
        "S Pen 核心交互服务，使用手写笔请保留。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.soundassistant": PackageRule(
        "Sound Assistant (Good Lock)",
        "系统增强",
        RiskLevel.SAFE,
        "音量细调/多音频控制模块，建议保留。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.multistar": PackageRule(
        "MultiStar (Good Lock)",
        "系统增强",
        RiskLevel.SAFE,
        "多窗口增强模块，建议保留。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.spay": PackageRule(
        "三星钱包 (Samsung Pay)",
        "支付出行",
        RiskLevel.SAFE,
        "NFC 门禁/交通卡/支付服务，使用刷卡功能请保留。",
        (),
        keep_recommended=True,
    ),
    "com.sec.android.gallery3d": PackageRule(
        "三星相册",
        "系统应用",
        RiskLevel.SAFE,
        "系统相册核心应用。",
        (),
        keep_recommended=True,
    ),
    "com.samsung.android.sm_cn": PackageRule(
        "三星智能管理器 (国行)",
        "系统核心",
        RiskLevel.SAFE,
        "国行电源与安全管理核心组件，建议保留。",
        (),
        keep_recommended=True,
    ),

    # --- OPPO / OnePlus / Realme ColorOS ---
    "com.heytap.speechassist": PackageRule(
        "小布语音助手 (Breeno)",
        "ColorOS 预装",
        RiskLevel.HIGH,
        "常驻语音唤醒后台；不使用小布语音可冻结。",
        ("disable",),
    ),
    "com.oppo.instant.local.service": PackageRule(
        "快应用本地服务",
        "ColorOS 预装",
        RiskLevel.HIGH,
        "快应用弹窗与广告跳转常见载体，可安全冻结。",
        ("disable",),
    ),
    "com.heytap.pictorial": PackageRule(
        "乐划锁屏",
        "ColorOS 预装",
        RiskLevel.HIGH,
        "锁屏资讯推送组件；ColorOS 高版本可能保护系统冻结，建议至少移出 Doze 白名单并强停。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.heytap.browser": PackageRule(
        "欢太浏览器",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "自带浏览器常驻白名单与推送；不用可移出白名单并限制后台。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.heytap.themestore": PackageRule(
        "主题商店",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "常驻 Doze 白名单并推送活动；建议移出白名单并设为受限后台。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.nearme.gamecenter": PackageRule(
        "游戏中心",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "常驻广告推送；建议移出 Doze 白名单并设为受限后台。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.heytap.market": PackageRule(
        "软件商店",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "常驻后台更新检测；可移出 Doze 白名单。",
        ("doze_remove", "force_stop"),
    ),
    "com.heytap.vip": PackageRule(
        "我的 OPPO / 一加会员",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "会员推送服务；建议移出 Doze 白名单。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.heytap.quicksearchbox": PackageRule(
        "全局搜索",
        "ColorOS 预装",
        RiskLevel.MODERATE,
        "系统内置搜索服务，部分版本受保护。",
        ("restrict",),
    ),

    # --- Xiaomi / HyperOS / MIUI ---
    "com.miui.analytics": PackageRule(
        "小米数据分析 (Analytics)",
        "遥测上报",
        RiskLevel.HIGH,
        "MIUI/HyperOS 后台埋点与广告上报组件，可冻结。",
        ("disable",),
    ),
    "com.miui.systemAdSolution": PackageRule(
        "小米系统广告服务 (MSA)",
        "广告推送",
        RiskLevel.HIGH,
        "系统级广告分发组件，冻结后可减少广告弹窗。",
        ("disable",),
    ),
    "com.miui.msa.global": PackageRule(
        "MIUI System Ads (Global)",
        "广告推送",
        RiskLevel.HIGH,
        "国际版系统广告分发服务，建议冻结。",
        ("disable",),
    ),
    "com.miui.hybrid": PackageRule(
        "小米快应用服务框架",
        "广告推送",
        RiskLevel.MODERATE,
        "快应用跳转载体，如不用快应用可冻结。",
        ("disable",),
    ),
    "com.miui.daemon": PackageRule(
        "MIUI Daemon 诊断守护",
        "遥测上报",
        RiskLevel.MODERATE,
        "后台性能日志采集守护进程，可按需冻结。",
        ("disable",),
    ),

    # --- Popular Mainstream Apps ---
    "com.tencent.mm": PackageRule(
        "微信 (WeChat)",
        "即时通讯",
        RiskLevel.SAFE,
        "核心聊天应用，建议保留 Doze 白名单以免漏接消息；空间过大请在微信内清理。",
        (),
        keep_recommended=True,
    ),
    "com.tencent.mobileqq": PackageRule(
        "QQ",
        "即时通讯",
        RiskLevel.SAFE,
        "核心聊天应用，建议保留保活；外部日志/缓存可安全清理，内部大体积聊天记录请在 QQ 内清理。",
        (),
        keep_recommended=True,
    ),
    "com.tencent.qqmusic": PackageRule(
        "QQ 音乐",
        "影音娱乐",
        RiskLevel.SAFE,
        "DataTransport 在线缓存常膨胀至数 GB，清理不影响本地下载曲库。",
        (),
    ),
    "tv.danmaku.bili": PackageRule(
        "哔哩哔哩 (Bilibili)",
        "影音娱乐",
        RiskLevel.SAFE,
        "视频缓存可在安全清理项中清空。",
        (),
    ),
    "tv.danmaku.bilibilihd": PackageRule(
        "哔哩哔哩 HD",
        "影音娱乐",
        RiskLevel.SAFE,
        "平板版 B 站；download 目录为离线缓存视频。",
        (),
    ),
    "com.eg.android.AlipayGphone": PackageRule(
        "支付宝",
        "支付出行",
        RiskLevel.MODERATE,
        "后台常多进程驻留占用大量内存；平时可强停或设为受限后台，用时秒开。",
        ("restrict", "force_stop"),
    ),
    "com.taobao.taobao": PackageRule(
        "淘宝",
        "电商购物",
        RiskLevel.MODERATE,
        "后台易常驻唤醒；如在 Doze 白名单建议移出并设为受限后台。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.jingdong.app.mall": PackageRule(
        "京东",
        "电商购物",
        RiskLevel.MODERATE,
        "后台易常驻唤醒；建议移出 Doze 白名单并设为受限后台。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.xunmeng.pinduoduo": PackageRule(
        "拼多多",
        "电商购物",
        RiskLevel.MODERATE,
        "建议设为受限后台防止保活。",
        ("doze_remove", "restrict", "force_stop"),
    ),
    "com.baidu.netdisk": PackageRule(
        "百度网盘",
        "网盘工具",
        RiskLevel.SAFE,
        "cache/dynamic_plugin_temp 常积累旧插件压缩包，可安全清理。",
        (),
    ),
    "com.baidu.netdisk.samsung": PackageRule(
        "百度网盘 (三星定制版)",
        "网盘工具",
        RiskLevel.SAFE,
        "cache/dynamic_plugin_temp 常积累旧插件压缩包，可安全清理。",
        (),
    ),
    "com.baidu.BaiduMap": PackageRule(
        "百度地图",
        "导航出行",
        RiskLevel.SAFE,
        "地图导航应用。",
        (),
    ),
    "com.baidu.map.location": PackageRule(
        "百度网络定位组件",
        "系统定位",
        RiskLevel.MODERATE,
        "国行系统融合定位服务；如需国内精准网络定位请保留。",
        (),
    ),
    "com.netease.uuremote": PackageRule(
        "网易 UU 远程",
        "远程控制",
        RiskLevel.MODERATE,
        "无需把本机当被控端时，建议关闭其无障碍权限以减少系统开销。",
        ("revoke_acc", "force_stop"),
    ),
    "com.omarea.vtools": PackageRule(
        "Scene 工具箱",
        "玩机工具",
        RiskLevel.SAFE,
        "若用于帧率/温控监控请保留；不用场景模式时可关无障碍。",
        (),
        keep_recommended=True,
    ),
    "li.songe.gkd": PackageRule(
        "GKD (开屏跳过)",
        "玩机工具",
        RiskLevel.SAFE,
        "规则化跳广告无障碍工具，按需保留。",
        (),
        keep_recommended=True,
    ),
    "moe.shizuku.privileged.api": PackageRule(
        "Shizuku",
        "玩机工具",
        RiskLevel.SAFE,
        "ADB 授权桥接服务，建议保留。",
        (),
        keep_recommended=True,
    ),
    "com.natfrp.mux": PackageRule(
        "SakuraFrp 内网穿透",
        "网络工具",
        RiskLevel.MODERATE,
        "挂载常驻前台隧道服务；若非刻意长期挂机使用，用完记得停止。",
        ("force_stop",),
    ),
    "com.google.android.wearable.app.cn": PackageRule(
        "Wear OS 国行版",
        "健康穿戴",
        RiskLevel.MODERATE,
        "Wear OS 手表保活前台服务；手表仍在连本机请保留。",
        (),
        keep_recommended=True,
    ),
    "com.google.android.syncadapters.calendar": PackageRule(
        "Google 日历同步",
        "云同步",
        RiskLevel.SAFE,
        "Google 日历后台同步适配器。",
        (),
        keep_recommended=True,
    ),
    "com.xt.retouch": PackageRule(
        "醒图",
        "修图摄影",
        RiskLevel.SAFE,
        "修图应用。",
        (),
    ),
    "com.xt.retouchoversea": PackageRule(
        "醒图海外版 (Hypic)",
        "修图摄影",
        RiskLevel.SAFE,
        "海外版醒图。",
        (),
    ),
    "io.local.bypasscharging": PackageRule(
        "旁路充电独立开关",
        "玩机工具",
        RiskLevel.SAFE,
        "三星旁路充电快捷工具，建议保留。",
        (),
        keep_recommended=True,
    ),
}

# Packages that must NEVER be recommended for disabling (system stability guard)
CORE_PROTECTED_PREFIXES = (
    "android",
    "com.android.systemui",
    "com.android.phone",
    "com.android.settings",
    "com.android.bluetooth",
    "com.android.networkstack",
    "com.android.se",
    "com.android.shell",
    "com.android.providers.",
    "com.google.android.providers.",
    "com.google.android.ext.services",
    "com.google.android.gms",
    "com.sec.android.app.launcher",
    "com.oplus.launcher",
    "com.miui.home",
    "com.sec.imsservice",
    "com.sec.sve",
    "com.sec.android.sdhms",
    "com.qualcomm.",
    "com.qti.",
    ".qti",
    ".qms",
    "com.samsung.android.honeyboard",
    "com.samsung.android.providers.",
    "com.samsung.android.sm_cn",
)


# Curated safe-to-clean app external directories (strictly excluding user data, chats, songs, downloads)
@dataclass(frozen=True)
class SafeSubdirRule:
    package: str
    rel_path: str
    title: str
    category: str
    description: str


SAFE_APP_SUBDIR_RULES: tuple[SafeSubdirRule, ...] = (
    SafeSubdirRule(
        "com.tencent.qqmusic",
        "files/DataTransport",
        "QQ 音乐在线边听边存缓存 (DataTransport)",
        "App 日志与播放缓存",
        "在线播放加密缓存，清理不影响 Music/qqmusic/song 本地已下载无损曲库。",
    ),
    SafeSubdirRule(
        "com.tencent.qqmusic",
        "files/qqmusic/xlog",
        "QQ 音乐运行日志 (xlog)",
        "App 日志与播放缓存",
        "纯调试日志文件，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.qqmusic",
        "files/tbslog",
        "QQ 音乐内核日志 (tbslog)",
        "App 日志与播放缓存",
        "纯调试日志文件，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "files/tencent/msflogs",
        "QQ MSF 运行日志 (msflogs)",
        "App 日志与播放缓存",
        "纯网络调试日志，可安全清空，不影响任何聊天记录。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "Tencent/MobileQQ/diskcache",
        "QQ 磁盘临时缓存 (diskcache)",
        "App 日志与播放缓存",
        "图片/动态临时磁盘缓存，会自动重建，不影响聊天记录与已收文件。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "Tencent/MobileQQ/thumb",
        "QQ 缩略图缓存 (thumb)",
        "App 日志与播放缓存",
        "聊天图片缩略图缓存，浏览时可自动重新生成。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "Tencent/MobileQQ/head",
        "QQ 头像缓存 (head)",
        "App 日志与播放缓存",
        "好友/群头像缓存，联网自动重新加载。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "files/luggage/CodeCache",
        "QQ 小程序代码缓存 (CodeCache)",
        "App 日志与播放缓存",
        "小程序脚本编译缓存，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "files/luggage/videocache",
        "QQ 小程序视频缓存 (videocache)",
        "App 日志与播放缓存",
        "小程序临时视频缓存，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "files/vas_ad",
        "QQ 广告素材缓存 (vas_ad)",
        "App 日志与播放缓存",
        "开屏/装扮广告缓存，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.mobileqq",
        "files/check_unused_code",
        "QQ 冗余代码检测缓存",
        "App 日志与播放缓存",
        "开发期诊断残留文件，可安全清空。",
    ),
    SafeSubdirRule(
        "com.tencent.mm",
        "MicroMsg/mapsdk",
        "微信地图组件缓存 (mapsdk)",
        "App 日志与播放缓存",
        "定位地图瓦片缓存，打开定位时自动重建，不影响聊天记录。",
    ),
    SafeSubdirRule(
        "com.tencent.mm",
        "MicroMsg/hbstoryvideo",
        "微信红包封面视频缓存",
        "App 日志与播放缓存",
        "临时广告/红包动画缓存，可安全清空。",
    ),
)


def is_core_protected(package_name: str) -> bool:
    base = package_name.split(":")[0].strip()
    if base in ("system", "system_server", "surfaceflinger", "logd", "lmkd", "netd", "vold"):
        return True
    return any(base == p or base.startswith(p) for p in CORE_PROTECTED_PREFIXES)


def lookup_package(package_name: str) -> PackageRule:
    base = package_name.split(":")[0].strip()
    if base in PACKAGE_KB:
        return PACKAGE_KB[base]
    # Reasonable fallback label
    short = base.split(".")[-1] if "." in base else base
    return PackageRule(
        label=short,
        category="第三方/其他应用",
        risk=RiskLevel.MODERATE,
        hint="",
        suggested_actions=(),
    )

from __future__ import annotations


def format_bytes(num_bytes: int) -> str:
    b = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(b) < 1024.0:
            if unit in ("GB", "TB"):
                return f"{b:.2f} {unit}"
            if unit == "B":
                return f"{int(b)} B"
            return f"{b:.1f} {unit}"
        b /= 1024.0
    return f"{b:.2f} PB"


def format_kb(num_kb: int) -> str:
    return format_bytes(max(0, num_kb) * 1024)


def format_standby_bucket(bucket: int) -> str:
    mapping = {
        5: "5 (豁免/最高)",
        10: "10 (活跃)",
        20: "20 (常用)",
        30: "30 (频繁)",
        40: "40 (较少)",
        45: "45 (受限)",
        50: "50 (从未使用)",
    }
    if bucket < 0:
        return "-"
    return mapping.get(bucket, str(bucket))

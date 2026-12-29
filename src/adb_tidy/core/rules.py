from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from .models import RiskLevel


@dataclass(frozen=True)
class PackageRule:
    label: str
    category: str
    risk: RiskLevel
    hint: str
    suggested_actions: tuple[str, ...] = ()
    keep_recommended: bool = False


@dataclass(frozen=True)
class SafeSubdirRule:
    package: str
    rel_path: str
    title: str
    category: str
    description: str


def _builtin_rules_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        cand = Path(sys._MEIPASS) / "adb_tidy" / "data" / "rules.json"
        if cand.is_file():
            return cand
    return Path(__file__).resolve().parents[1] / "data" / "rules.json"


def get_user_rules_path() -> Path:
    from .storage_state import get_state_dir
    return get_state_dir() / "user_rules.json"


def _load_rules() -> tuple[dict[str, PackageRule], tuple[str, ...], tuple[SafeSubdirRule, ...]]:
    raw = json.loads(_builtin_rules_path().read_text(encoding="utf-8"))

    # Merge optional user overrides (~/.adb-tidy/user_rules.json) without breaking builtin rules
    user_file = get_user_rules_path()
    if user_file.is_file():
        try:
            u_raw = json.loads(user_file.read_text(encoding="utf-8"))
            if isinstance(u_raw.get("packages"), dict):
                raw.setdefault("packages", {}).update(u_raw["packages"])
            if isinstance(u_raw.get("safe_app_subdirs"), list):
                raw.setdefault("safe_app_subdirs", []).extend(u_raw["safe_app_subdirs"])
            if isinstance(u_raw.get("core_protected_prefixes"), list):
                raw.setdefault("core_protected_prefixes", []).extend(u_raw["core_protected_prefixes"])
        except Exception:
            pass

    pkg_kb: dict[str, PackageRule] = {}
    for pkg, entry in raw.get("packages", {}).items():
        try:
            risk = RiskLevel(entry.get("risk", "moderate"))
        except ValueError:
            risk = RiskLevel.MODERATE
        pkg_kb[pkg] = PackageRule(
            label=str(entry.get("label", pkg)),
            category=str(entry.get("category", "第三方/其他应用")),
            risk=risk,
            hint=str(entry.get("hint", "")),
            suggested_actions=tuple(entry.get("suggested_actions", ())),
            keep_recommended=bool(entry.get("keep_recommended", False)),
        )

    protected = tuple(dict.fromkeys(str(x) for x in raw.get("core_protected_prefixes", [])))
    subdirs = tuple(
        SafeSubdirRule(
            package=str(s["package"]),
            rel_path=str(s["rel_path"]),
            title=str(s["title"]),
            category=str(s["category"]),
            description=str(s["description"]),
        )
        for s in raw.get("safe_app_subdirs", [])
        if "package" in s and "rel_path" in s
    )
    return pkg_kb, protected, subdirs


PACKAGE_KB, CORE_PROTECTED_PREFIXES, SAFE_APP_SUBDIR_RULES = _load_rules()


def reload_rules() -> None:
    """Reload builtin + user rules JSON at runtime."""
    global PACKAGE_KB, CORE_PROTECTED_PREFIXES, SAFE_APP_SUBDIR_RULES
    PACKAGE_KB, CORE_PROTECTED_PREFIXES, SAFE_APP_SUBDIR_RULES = _load_rules()


def is_core_protected(package_name: str) -> bool:
    base = package_name.split(":")[0].strip()
    if base in ("system", "system_server", "surfaceflinger", "logd", "lmkd", "netd", "vold"):
        return True
    return any(base == p or base.startswith(p) for p in CORE_PROTECTED_PREFIXES)


def lookup_package(package_name: str) -> PackageRule:
    base = package_name.split(":")[0].strip()
    if base in PACKAGE_KB:
        return PACKAGE_KB[base]
    short = base.split(".")[-1] if "." in base else base
    return PackageRule(
        label=short,
        category="第三方/其他应用",
        risk=RiskLevel.MODERATE,
        hint="",
        suggested_actions=(),
    )

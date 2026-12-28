"""
BWAT v0.1 —— 必应壁纸自动化工具 (Bing Wallpaper Automation Tool)
非官方工具，与微软无关。图片版权归必应及原作者，仅限个人桌面使用。

模型：网格轮询 + 内容幂等守卫，跑完即退出，零常驻。
首次双击：生成配置 -> 注册计划任务 -> 换图 -> 暂停显示结果。
后续由计划任务静默运行：任务自检 -> 取元数据 -> 守卫比对 -> 无变化秒退 / 有变化换图。
失败即退出（退出码 1），可靠性交给调度网格；失败永不破坏现有壁纸。
依赖：100% 标准库。环境：Windows 10/11 + Python 3.9+（开发验证目标 3.13）。
"""

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

# ---------------- 路径与常量（绿色布局：脚本目录即工具目录） ----------------
APP_NAME = "BWAT"
TOOL_DIR = Path(__file__).resolve().parent   # 以脚本定位，与双击时的工作目录无关
IMAGE_DIR = TOOL_DIR / "images"              # 唯一子目录
CONFIG_FILE = TOOL_DIR / "config.json"
STATE_FILE = TOOL_DIR / "state.json"
LOG_FILE = TOOL_DIR / "bwat.log"

TASK_DAILY = "BWAT-Daily"
TASK_LOGON = "BWAT-Logon"

API = "https://www.bing.com/HPImageArchive.aspx?format=js&idx=0&n=1&mkt={mkt}"
UA = {"User-Agent": "Mozilla/5.0"}
META_TIMEOUT = 15          # 元数据超时
META_ATTEMPTS = 2          # 至多一次快速重试，无长退避
META_RETRY_GAP = 15
IMG_TIMEOUT = 45           # 单档位下载超时；失败立即降档，不等待

TIERS = ["uhd", "1080", "1366x768", "800x480"]          # 降档链
TIER_SUFFIX = {"uhd": "_UHD.jpg", "1080": "_1920x1080.jpg",
               "1366x768": "_1366x768.jpg", "800x480": "_800x480.jpg"}
STYLE_MAP = {"fill": "10", "fit": "6", "stretch": "2", "center": "0", "span": "22"}
MKTS = {"zh-CN", "en-US", "en-GB", "ja-JP", "de-DE", "fr-FR"}

DEFAULT_CONFIG = {
    "mkt": "zh-CN", "resolution": "auto", "style": "fill", "keep": 7,
    "start_time": "08:07", "interval_hours": 2, "duration_hours": 12,
    "logon_delay_min": 2, "random_delay_min": 10,
}
SCHEDULE_KEYS = ("start_time", "interval_hours", "duration_hours",
                 "logon_delay_min", "random_delay_min")

SPI_SETDESKWALLPAPER = 0x0014
SPIF_WRITE_AND_BROADCAST = 3     # 写入配置并广播变更，资源管理器立即刷新
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

log = logging.getLogger(APP_NAME)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def setup_logger() -> None:
    """滚动日志 1MB x 2；有控制台时同时输出到 stderr（pythonw 下 stderr 为 None）。"""
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        log.addHandler(sh)


# ---------------- 配置与状态（均自愈，原子写） ----------------
def atomic_write_json(path: Path, obj: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _int_in_range(raw, key, lo, hi, cfg, warns):
    v = raw.get(key, cfg[key])
    if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi:
        cfg[key] = v
    else:
        warns.append(f"{key}={v!r} 非法，回退默认 {cfg[key]}")


def validate_config(raw):
    """白名单校验；非法项回退默认并告警。不开放 API 主机/URL 键。"""
    cfg = dict(DEFAULT_CONFIG)
    warns = []
    if not isinstance(raw, dict):
        return cfg, ["配置文件不是 JSON 对象，整体回退默认"]
    for k in raw:
        if k not in DEFAULT_CONFIG:
            warns.append(f"忽略未知键 {k}")
    v = raw.get("mkt", cfg["mkt"])
    if v in MKTS:
        cfg["mkt"] = v
    else:
        warns.append(f"mkt={v!r} 非法，回退默认 {cfg['mkt']}")
    v = raw.get("resolution", cfg["resolution"])
    if v == "auto" or v in TIERS:
        cfg["resolution"] = v
    else:
        warns.append(f"resolution={v!r} 非法，回退默认 {cfg['resolution']}")
    v = raw.get("style", cfg["style"])
    if v in STYLE_MAP:
        cfg["style"] = v
    else:
        warns.append(f"style={v!r} 非法，回退默认 {cfg['style']}")
    v = raw.get("start_time", cfg["start_time"])
    if isinstance(v, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        cfg["start_time"] = v
    else:
        warns.append(f"start_time={v!r} 非法，回退默认 {cfg['start_time']}")
    _int_in_range(raw, "keep", 1, 60, cfg, warns)
    _int_in_range(raw, "interval_hours", 1, 12, cfg, warns)
    _int_in_range(raw, "duration_hours", 1, 24, cfg, warns)
    _int_in_range(raw, "logon_delay_min", 0, 30, cfg, warns)
    _int_in_range(raw, "random_delay_min", 0, 60, cfg, warns)
    if cfg["duration_hours"] < cfg["interval_hours"]:
        warns.append("duration_hours 小于 interval_hours，回退默认 12")
        cfg["duration_hours"] = DEFAULT_CONFIG["duration_hours"]
    return cfg, warns


def load_config() -> dict:
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        cfg = dict(DEFAULT_CONFIG)
        atomic_write_json(CONFIG_FILE, cfg)
        log.info("已生成默认 config.json")
        return cfg
    except (json.JSONDecodeError, OSError) as e:
        log.warning("config.json 损坏（%s），重建默认", e)
        cfg = dict(DEFAULT_CONFIG)
        atomic_write_json(CONFIG_FILE, cfg)
        return cfg
    cfg, warns = validate_config(raw)
    for w in warns:
        log.warning("配置：%s", w)
    if cfg != raw:                      # 有修正/未知键时写回规范化结果
        atomic_write_json(CONFIG_FILE, cfg)
    return cfg


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, OSError):
        log.warning("state.json 损坏，按从未应用处理")
        return {}


def save_state(state: dict) -> None:
    atomic_write_json(STATE_FILE, state)


# ---------------- 网络（fail-fast） ----------------
def http_get(url: str, timeout: int, attempts: int = 1, gap: int = 0) -> bytes:
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == attempts - 1:
                raise
            log.warning("请求失败，%ds 后快速重试一次：%s", gap, url)
            time.sleep(gap)


# ---------------- 计划任务（自检 + 自动注册，先于网络操作） ----------------
def find_pythonw() -> Path:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return exe
    cand = exe.with_name("pythonw.exe")
    if cand.is_file():
        return cand
    raise RuntimeError(f"未找到 pythonw.exe（{cand}），请确认使用官网完整版 Python")


def task_exists(name: str) -> bool:
    r = subprocess.run(["schtasks.exe", "/Query", "/TN", name],
                       capture_output=True, timeout=30, creationflags=NO_WINDOW)
    return r.returncode == 0


def build_ps_script(cfg: dict, pythonw: Path, script: Path) -> str:
    pw = str(pythonw).replace("'", "''")
    sc = str(script).replace("'", "''")
    rd = (f"$daily.RandomDelay = 'PT{cfg['random_delay_min']}M'"
          if cfg["random_delay_min"] > 0 else "")
    ld = (f"$logon.Delay = 'PT{cfg['logon_delay_min']}M'"
          if cfg["logon_delay_min"] > 0 else "")
    return f"""
$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute '{pw}' -Argument '"{sc}"'
$daily = New-ScheduledTaskTrigger -Daily -At '{cfg['start_time']}'
$daily.Repetition = (New-ScheduledTaskTrigger -Once -At '{cfg['start_time']}' -RepetitionInterval (New-TimeSpan -Hours {cfg['interval_hours']}) -RepetitionDuration (New-TimeSpan -Hours {cfg['duration_hours']})).Repetition
{rd}
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\\$env:USERNAME"
{ld}
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName '{TASK_DAILY}' -Action $action -Trigger $daily -Settings $settings -Principal $principal -Force | Out-Null
Register-ScheduledTask -TaskName '{TASK_LOGON}' -Action $action -Trigger $logon -Settings $settings -Principal $principal -Force | Out-Null
"""


def register_tasks(cfg: dict, pythonw: Path) -> None:
    ps = build_ps_script(cfg, pythonw, Path(__file__).resolve())
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True, timeout=90,
                       creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "").strip()[-500:])


def schedule_fingerprint(cfg: dict, pythonw: Path) -> str:
    payload = {"script": str(Path(__file__).resolve()), "pythonw": str(pythonw)}
    payload.update({k: cfg[k] for k in SCHEDULE_KEYS})
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def ensure_tasks(cfg: dict, state: dict) -> bool:
    """返回是否为"首次注册"（用于首跑暂停显示）。注册失败仅告警，不阻塞换图。"""
    pythonw = find_pythonw()
    fp = schedule_fingerprint(cfg, pythonw)
    ok = task_exists(TASK_DAILY) and task_exists(TASK_LOGON)
    if ok and state.get("installed_fingerprint") == fp:
        return False
    first = not state.get("installed_fingerprint")
    try:
        register_tasks(cfg, pythonw)
    except Exception as e:
        log.error("任务注册失败（不阻塞换图，下次运行重试）：%s", e)
        return False
    state["installed_fingerprint"] = fp
    save_state(state)
    log.info("计划任务已注册/更新（%s / %s）", TASK_DAILY, TASK_LOGON)
    return first


# ---------------- 壁纸（Windows 专属调用均懒加载） ----------------
def physical_screen() -> tuple:
    import ctypes
    u = ctypes.windll.user32
    u.SetProcessDPIAware()          # 先声明 DPI 感知，防缩放导致分辨率误判
    return u.GetSystemMetrics(0), u.GetSystemMetrics(1)


def choose_tier(cfg: dict) -> str:
    if cfg["resolution"] != "auto":
        return cfg["resolution"]
    w, h = physical_screen()
    return "uhd" if (w >= 2560 and h >= 1440) else "1080"


def download_image(urlbase: str, dest: Path, start_tier: str):
    """从所选档位起逐级降档，每档一次不等待；.part 临时写 + 原子改名防并发写坏。"""
    base = "https://www.bing.com" + urlbase
    last = None
    for tier in TIERS[TIERS.index(start_tier):]:
        try:
            data = http_get(base + TIER_SUFFIX[tier], IMG_TIMEOUT)
        except Exception as e:
            last = e
            log.info("档位 %s 失败（%s），立即降档", tier, e)
            continue
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        return dest, len(data), tier
    raise RuntimeError(f"所有档位下载失败，最后错误：{last}")


def apply_wallpaper(path: Path, style: str) -> None:
    import ctypes
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop",
                        0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, STYLE_MAP[style])
        winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, "0")
    if not ctypes.windll.user32.SystemParametersInfoW(
            SPI_SETDESKWALLPAPER, 0, str(path), SPIF_WRITE_AND_BROADCAST):
        raise RuntimeError("SystemParametersInfoW 设置壁纸失败")


def cleanup(keep: int, current: Path) -> int:
    """文件名 enddate 前缀保证字典序=时间序；显式跳过当前壁纸，双保险。"""
    removed = 0
    for p in sorted(IMAGE_DIR.glob("bing_*.jpg"), reverse=True)[keep:]:
        if p == current:
            continue
        p.unlink(missing_ok=True)
        removed += 1
    return removed


def has_console() -> bool:
    if os.name != "nt":
        return False
    import ctypes
    return bool(ctypes.windll.kernel32.GetConsoleWindow())


# ---------------- 主流程 ----------------
def wallpaper_update(cfg: dict, state: dict) -> None:
    t0 = time.monotonic()
    meta = json.loads(http_get(API.format(mkt=cfg["mkt"]),
                               META_TIMEOUT, META_ATTEMPTS, META_RETRY_GAP))
    img = meta["images"][0]
    urlbase, enddate = img["urlbase"], img["enddate"]

    # 内容幂等守卫：判据是"最新图是否已应用"，与"今天"无关
    if (state.get("applied_urlbase") == urlbase
            and Path(state.get("applied_file") or "").is_file()):
        state["last_result"] = "no-change"
        state["last_error"] = ""
        save_state(state)
        log.info("无变化（%s），秒退", enddate)
        return

    # 文件名 = 日期 + urlbase 哈希：同日换图也必然刷新，绕开 Windows 路径缓存
    tag = hashlib.sha256(urlbase.encode("utf-8")).hexdigest()[:8]
    dest = IMAGE_DIR / f"bing_{enddate}_{tag}.jpg"
    path, size, tier = download_image(urlbase, dest, choose_tier(cfg))
    apply_wallpaper(path, cfg["style"])
    removed = cleanup(cfg["keep"], path)

    state.update({
        "applied_urlbase": urlbase, "applied_enddate": enddate,
        "applied_file": str(path), "applied_at": now_iso(),
        "last_result": "ok", "last_error": "",
        "copyright": img.get("copyright", ""),
    })
    save_state(state)
    log.info("已更换：%s [%s]（%.1f MB，清理 %d 张，耗时 %.1fs）%s",
             enddate, tier, size / 1048576, removed, time.monotonic() - t0,
             img.get("copyright", ""))


if __name__ == "__main__":
    setup_logger()
    code = 0
    first_install = False
    try:
        cfg = load_config()
        state = load_state()
        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        state["last_attempt_at"] = now_iso()
        first_install = ensure_tasks(cfg, state)   # 先装任务：首跑断网也有兜底
        wallpaper_update(cfg, state)
    except Exception as e:
        log.exception("运行失败")
        try:
            s = load_state()
            s["last_attempt_at"] = now_iso()
            s["last_result"] = "error"
            s["last_error"] = f"{type(e).__name__}: {e}"
            save_state(s)
        except Exception:
            pass
        code = 1
    finally:
        # 仅首次注册那次暂停显示结果；其余一律即退，避免挂住计划任务/wrapper
        if first_install and has_console():
            try:
                input("\n首次运行结束（结果见上方日志），按回车退出…")
            except Exception:
                pass
    sys.exit(code)

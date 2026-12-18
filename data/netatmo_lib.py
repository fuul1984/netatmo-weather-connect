#!/usr/bin/env python3
import configparser
import fcntl
import logging
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
import json
import os
import re
import unicodedata
from decimal import Decimal, DecimalException
import socket
import tempfile
import time

PLUGIN_FOLDER = "netatmo-weather-connect"
LOX_EPOCH = 1230768000
UPGRADE_GUARD_SECONDS = 600


class NetatmoConfigError(RuntimeError):
    pass


_LB_DEFAULTS = {
    "LBPCONFIG": ("config", "plugins"),
    "LBPDATA": ("data", "plugins"),
    "LBPLOG": ("log", "plugins"),
    "LBSCONFIG": ("config", "system"),
}


def lbpath(name, fallback=None):
    """LoxBerry path from the environment, else derived from LBHOMEDIR.

    Never fall back to the current working directory: a cron/CGI call without
    environment would otherwise silently create plugin data in an arbitrary place.
    """
    value = os.getenv(name)
    if not value and fallback:
        value = fallback
    if not value and name in _LB_DEFAULTS:
        value = os.path.join(os.getenv("LBHOMEDIR") or os.getenv("LBHOME") or "/opt/loxberry", *_LB_DEFAULTS[name])
    if not value or not os.path.isabs(value):
        raise NetatmoConfigError("LoxBerry-Pfadvariable fehlt oder ist nicht absolut: " + name)
    return value



def config_path():
    return os.path.join(lbpath("LBPCONFIG"), PLUGIN_FOLDER, "netatmo.cfg")


def data_dir():
    return os.path.join(lbpath("LBPDATA"), PLUGIN_FOLDER)


def upgrade_in_progress(now=None):
    """An upgrade guard lives outside the replaced plugin directory.

    Expire it automatically after a bounded installation failure; never
    leave a permanent disable flag or daemon behind.
    """
    path = os.path.join(lbpath("LBPDATA"), "." + PLUGIN_FOLDER + ".upgrade")
    try:
        age = (time.time() if now is None else now) - os.stat(path).st_mtime
    except FileNotFoundError:
        return False
    return -60 <= age < UPGRADE_GUARD_SECONDS


def log_dir():
    return os.path.join(lbpath("LBPLOG"), PLUGIN_FOLDER)


def read_config(path=None):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(path or config_path())
    if not cfg.has_section("NETATMO"):
        cfg.add_section("NETATMO")
    defaults = {
        "ENABLED":"0", "MINISERVER":"1",
        "UDPPORT":"5005", "LOCALTIME":"1", "INTERVAL":"5", "UDPENABLED":"1",
        "HEARTBEAT":"1", "HEARTBEAT_KEY":"Netatmo.Heartbeat", "HEARTBEAT_FAILURE_THRESHOLD":"3", "STALE_MINUTES":"15",
        "SEND_MODE":"all", "LOG_MAX_KB":"2560", "LOG_LEVEL":"INFO", "AUTH_MODE":"oauth", "CHANGES_RESEND_MINUTES":"10",
        "STALE_VAL_TEMPERATURE":"-30",
        "STALE_VAL_HUMIDITY":"-1",
        "STALE_VAL_CO2":"300",
        "STALE_VAL_PRESSURE":"900",
        "STALE_VAL_NOISE":"-1",
        "STALE_VAL_RAIN":"-0.1",
        "STALE_VAL_WIND":"-1",
        "STALE_VAL_DIRECTION":"-1",
        "STALE_VAL_BATTERY":"-1",
        "STALE_VAL_RADIO":"-1",
        "STALE_VAL_TREND":"-2",
        "STALE_VAL_OTHER":"-1"
    }
    for k,v in defaults.items():
        if not cfg.has_option("NETATMO", k):
            cfg.set("NETATMO", k, v)
    return cfg


def atomic_write_text(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path), text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_json(path, obj, mode=0o600):
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), mode)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def status_path(): return os.path.join(data_dir(), "status.json")
def selection_path(): return os.path.join(lbpath("LBPCONFIG"), PLUGIN_FOLDER, "udp_selection.json")
def last_values_path(): return os.path.join(data_dir(), "last_udp_values.json")
def last_run_path(): return os.path.join(data_dir(), "last_success.txt")
def last_attempt_path(): return os.path.join(data_dir(), "last_attempt.txt")
def heartbeat_state_path(): return os.path.join(data_dir(), "heartbeat_state.json")
def lock_path(): return os.path.join(data_dir(), "worker.lock")
def scheduler_lock_path(): return os.path.join(data_dir(), "scheduler.lock")


def auth_path(): return os.path.join(data_dir(), "auth.json")


def load_auth():
    data = load_json(auth_path(), {})
    return data if isinstance(data, dict) else {}


def save_auth(auth):
    atomic_write_json(auth_path(), auth, 0o600)



@contextmanager
def file_mutex(path):
    """Short interprocess mutex; file stays in place so inode identity is stable."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def update_status(**kwargs):
    # Worker and minute scheduler can update distinct status fields concurrently.
    with file_mutex(status_path() + ".flock"):
        s = load_json(status_path(), {})
        s.update(kwargs)
        atomic_write_json(status_path(), s)


def miniserver_ip(cfg):
    raw = cfg.get("NETATMO", "MINISERVER", fallback="1").strip()
    msid = raw.replace("MINISERVER", "") if raw.upper().startswith("MINISERVER") else raw
    general_json = os.path.join(lbpath("LBSCONFIG"), "general.json")
    if os.path.exists(general_json):
        data = load_json(general_json, {})
        ms = data.get("Miniserver", {}).get(msid)
        if ms:
            return ms.get("Ipaddress") or ms.get("IPAddress"), ms.get("Name", "Miniserver " + msid)
    general_cfg = os.path.join(lbpath("LBSCONFIG"), "general.cfg")
    if os.path.exists(general_cfg):
        gc = configparser.ConfigParser(interpolation=None); gc.read(general_cfg)
        section = "MINISERVER" + msid
        if gc.has_section(section):
            return gc.get(section, "IPADDRESS", fallback=""), gc.get(section, "NAME", fallback=section)
    raise NetatmoConfigError("Konfigurierter Miniserver wurde in der LoxBerry-Grundkonfiguration nicht gefunden")


def is_stale(ts, stale_minutes, now=None):
    try:
        if isinstance(ts, bool) or not re.fullmatch(r"[0-9]{1,12}", str(ts)):
            return True
        ts = int(ts)
    except (TypeError, ValueError):
        return True
    now = int(now or time.time())
    return ts <= 0 or ts > now + 300 or now - ts > int(stale_minutes) * 60


def lox_time(epoch, localtime):
    if isinstance(epoch, bool):
        raise ValueError("Ungültiger Zeitstempel")
    text = str(epoch)
    if not re.fullmatch(r"[0-9]{1,12}", text):
        raise ValueError("Ungültiger Zeitstempel")
    epoch = int(text)
    if not 0 < epoch <= 4102444800:
        raise ValueError("Ungültiger Zeitstempel")
    if localtime:
        lt=time.localtime(epoch)
        epoch += getattr(lt, "tm_gmtoff", 0)
    return epoch - LOX_EPOCH


def normalize_value(sensor, raw, localtime=False):
    low=sensor.lower()
    if low in ("time_utc","date_min_temp","date_max_temp","date_max_wind_str"):
        return str(lox_time(raw, localtime))
    if low in ("pressure_trend","temp_trend"):
        return {"up":"1","down":"-1","stable":"0"}.get(str(raw).lower(), str(raw))
    if low == "reachable":
        if not isinstance(raw, bool) and (type(raw) is not int or raw not in (0,1)):
            raise ValueError("Ungültiger Erreichbarkeitswert")
        return "1" if raw else "0"
    if isinstance(raw, bool):
        return "1" if raw else "0"
    return str(raw)


def stale_replacement(sensor, cfg):
    """Return a numeric Loxone-safe type-specific substitute, or None for timestamps.

    No changes to the published key naming or boolean wire format.
    """
    name = str(sensor).lower()
    if name in {"time_utc", "date_min_temp", "date_max_temp", "date_max_wind_str"}:
        return None  # Never invent event timestamps
    if name == "reachable":
        return "0"  # Digital always 1/0
    if name in {"temp_trend", "pressure_trend"}:
        kind = "TREND"
    elif name in {"temperature", "min_temp", "max_temp"}:
        kind = "TEMPERATURE"
    elif name == "humidity":
        kind = "HUMIDITY"
    elif name == "co2":
        kind = "CO2"
    elif name in {"pressure", "absolutepressure"}:
        kind = "PRESSURE"
    elif name == "noise":
        kind = "NOISE"
    elif name in {"rain", "sum_rain_1", "sum_rain_24"}:
        kind = "RAIN"
    elif name in {"windstrength", "guststrength", "max_wind_str"}:
        kind = "WIND"
    elif name in {"windangle", "gustangle", "max_wind_angle"}:
        kind = "DIRECTION"
    elif name == "battery_percent":
        kind = "BATTERY"
    elif name in {"wifi_status", "rf_status"}:
        kind = "RADIO"
    else:
        kind = "OTHER"
    value = cfg.get("NETATMO", "STALE_VAL_" + kind)
    try:
        return safe_value(value)
    except ValueError as exc:
        raise NetatmoConfigError("Ungültiger numerischer Ersatzwert für " + kind) from exc


def log_level(cfg):
    return logging.DEBUG if cfg.get("NETATMO", "LOG_LEVEL", fallback="INFO").upper() == "DEBUG" else logging.INFO


class SharedRotatingFileHandler(RotatingFileHandler):
    """Serialize every append/rotation, reopening after another process rotates."""
    def emit(self, record):
        try:
            with file_mutex(self.baseFilename + ".flock"):
                try:
                    super().emit(record)
                finally:
                    if self.stream is not None:
                        self.stream.close()
                        self.stream = None
        except Exception:
            self.handleError(record)


def make_log_handler(cfg, path):
    try:
        kb = max(256, min(10240, int(cfg.get("NETATMO", "LOG_MAX_KB", fallback="2560"))))
    except (TypeError, ValueError):
        kb = 2560
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    handler = SharedRotatingFileHandler(path, maxBytes=kb * 1024, backupCount=1,
                                        encoding="utf-8", delay=True)
    handler.setLevel(log_level(cfg))
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s", "%Y-%m-%d %H:%M:%S"))
    return handler


def plugin_log_event(cfg, level, message):
    if level < log_level(cfg):
        return
    logger = logging.getLogger("netatmo.scheduler.event")
    logger.setLevel(log_level(cfg))
    logger.propagate = False
    handler = make_log_handler(cfg, os.path.join(log_dir(), "netatmo-weather-connect.log"))
    logger.addHandler(handler)
    try:
        logger.log(level, "%s", message)
    finally:
        logger.removeHandler(handler)
        handler.close()


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as handle:
            return handle.read().strip()
    except OSError:
        return ""  # Missing /proc is fine in a test environment


def last_udp_sent_path():
    return os.path.join(data_dir(), "last_udp_sent.json")


# No rewriting of unsafe keys: that can collide with another configured input.
def safe_key_part(v):
    if not isinstance(v, str) or not v or len(v.encode("utf-8")) > 512:
        raise ValueError("Ungültiger UDP-Name")
    if "=" in v or any(unicodedata.category(ch).startswith("C") or ch in "\u2028\u2029" for ch in v):
        raise ValueError("Ungültiger UDP-Name")
    return v


_NUMERIC = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")


def safe_value(v):
    s = str(v).strip()
    if len(s)>64 or not _NUMERIC.fullmatch(s):
        raise ValueError("Nicht numerischer Messwert")
    try:
        n = Decimal(s)
        if not n.is_finite() or (n and not -15 <= n.adjusted() <= 15):
            raise ValueError("Numerischer Messwert ausserhalb des Darstellungsbereichs")
        if "e" in s.lower():
            if abs(int(s.lower().split("e")[1])) > 30:
                raise ValueError("Ungültiger Exponent")
            return format(n, "f") if n else "0"
        return s
    except (DecimalException, OverflowError) as exc:
        raise ValueError("Ungültiger Messwert") from exc



def heartbeat_key(cfg):
    key = cfg.get("NETATMO", "HEARTBEAT_KEY", fallback="Netatmo.Heartbeat")
    try:
        return safe_key_part(key)
    except ValueError as exc:
        raise NetatmoConfigError("Ungültiger Heartbeat-Name") from exc


def udp_message(home, module, sensor, value):
    return f"{safe_key_part(home)}.{safe_key_part(module)}.{safe_key_part(sensor)}={safe_value(value)}"


class UdpSender:
    def __init__(self, ip, port):
        self.ip = ip
        self.port = int(port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, message):
        key, sep, value = message.partition("=")
        if not sep or safe_key_part(key) != key:
            raise ValueError("Ungültiges UDP-Telegramm")
        data = (key + "=" + safe_value(value)).encode("utf-8")
        sent = self.sock.sendto(data, (self.ip, self.port))
        if sent != len(data):
            raise RuntimeError(f"UDP unvollständig gesendet: {sent}/{len(data)} Bytes")

    def close(self):
        self.sock.close()


def send_udp(message, ip, port):
    sender = UdpSender(ip, port)
    try:
        sender.send(message)
    finally:
        sender.close()


def load_selection():
    obj = load_json(selection_path(), {})
    return obj if isinstance(obj, dict) else {}


def save_selection(selection):
    atomic_write_json(selection_path(), selection)


def selection_lock_path():
    # Shared with index.cgi (save_udp) so both writers serialize.
    return selection_path() + ".flock"


def add_new_selection_keys(keys):
    """Add newly discovered keys (default: selected) without overwriting choices
    the user saved in the web UI while the worker was running."""
    keys = list(keys)
    if not keys:
        return 0
    with file_mutex(selection_lock_path()):
        current = load_selection()
        if not isinstance(current, dict):
            current = {}
        added = 0
        for k in keys:
            if k not in current:
                current[k] = True
                added += 1
        if added:
            save_selection(current)
        return added


def selection_for(key, discovered, selection=None):
    sel = selection if selection is not None else load_selection()
    if key not in sel:
        sel[key] = True
        if selection is None:
            add_new_selection_keys([key])
    discovered[key] = bool(sel.get(key, True))
    return bool(sel.get(key, True))


def save_discovered(discovered):
    atomic_write_json(os.path.join(data_dir(), "discovered_udp.json"), discovered)


# Kernel locks are independent from 1.0.2 PID files. The open descriptor,
# not the file contents, owns the lock; process termination/reboot releases it.
_LOCK_FDS = {}
WORKER_TIMEOUT = 180
WORKER_SKIPPED = 2


def _legacy_owner(path, script):
    """During a hot upgrade only a verified, still-running legacy script blocks."""
    try:
        with open(path, "r", encoding="ascii") as handle:
            pid = int(handle.read().strip())
        if pid <= 0 or pid == os.getpid():
            return None
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            args = handle.read().split(b"\0")
        wanted = os.path.realpath(os.path.join(data_dir(), script))
        # A reused PID belonging to an unrelated process is not a lock owner.
        if any(os.path.realpath(os.fsdecode(arg)) == wanted for arg in args[1:] if arg.startswith(b"/")):
            return pid
    except (OSError, ValueError, UnicodeError):
        pass
    return None


def _acquire_lock(path, legacy_path, script, source):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path in _LOCK_FDS or _legacy_owner(legacy_path, script):
        return False
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        # Metadata is diagnostic only; never used to grant or break the lock.
        meta = json.dumps({"pid": os.getpid(), "started": int(time.time()), "source": source}) + "\n"
        os.ftruncate(fd, 0)
        os.write(fd, meta.encode("ascii"))
        _LOCK_FDS[path] = fd
        return True
    except BaseException:
        os.close(fd)
        raise


def _release_lock(path):
    fd = _LOCK_FDS.pop(path, None)
    if fd is not None:
        os.close(fd)  # flock automatically released, never unlink the inode


def worker_flock_path():
    return os.path.join(data_dir(), "worker.flock")


def scheduler_flock_path():
    return os.path.join(data_dir(), "scheduler.flock")


def worker_lock(source="direct"):
    return _acquire_lock(worker_flock_path(), lock_path(), "netatmo.py", source)


def worker_lock_diagnostic():
    owner = _legacy_owner(lock_path(), "netatmo.py")
    if owner:
        try:
            age = max(0, int(time.time() - os.path.getmtime(lock_path())))
            return f"Legacy-PID={owner}, Sperralter={age}s"
        except OSError:
            return f"Legacy-PID={owner}"
    try:
        meta = load_json(worker_flock_path(), {})
        pid = int(meta["pid"])
        age = max(0, int(time.time()) - int(meta["started"]))
        source = meta.get("source")
        source = source if source in ("scheduler", "manual", "direct") else "unbekannt"
        return f"PID={pid}, Quelle={source}, Sperralter={age}s"
    except (KeyError, TypeError, ValueError):
        return "Sperrinhaber gerade nicht lesbar"


def unlock_worker():
    _release_lock(worker_flock_path())


def scheduler_lock():
    return _acquire_lock(scheduler_flock_path(), scheduler_lock_path(), "scheduler.py", "scheduler")


def unlock_scheduler():
    _release_lock(scheduler_flock_path())

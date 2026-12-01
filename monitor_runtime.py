"""Bounded, independent query processes. No network or GUI work in the scheduler."""
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from quota_state import finite, timestamp, safe_error, SOURCES


def atomic_json(path, value):
    """Keep the previous file intact if serialization/replacement fails."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class QueryHistory:
    """Bounded event-only history; never retain payloads, paths or exception text."""
    LIMIT = 200
    MAX_BYTES = 128 * 1024

    def __init__(self, path):
        self.path = Path(path)
        self.failed = False
        self.events = []
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(self.MAX_BYTES + 1)
            if len(raw) > self.MAX_BYTES:
                raise ValueError('oversized history')
            rows = json.loads(raw)
            if not isinstance(rows, list):
                raise ValueError('invalid history')
            self.events = [clean for row in rows[-self.LIMIT:]
                           if (clean := self.sanitize(row)) is not None]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError):
            self.failed = True

    @staticmethod
    def sanitize(row):
        if not isinstance(row, dict) or row.get('event') not in ('start','result','loop_gap'):
            return None
        if row.get('source') not in (*SOURCES, 'system') or not timestamp(row.get('at')):
            return None
        clean = {k: row[k] for k in ('at','source','event')}
        clean['at'] = timestamp(clean['at'])
        if row['event'] == 'result':
            clean['ok'] = row.get('ok') is True
            clean['error'] = '' if clean['ok'] else (safe_error(row.get('error')) or 'QueryFailed')
        for key in ('attempt','duration_seconds','retry_in_seconds','late_by_seconds','gap_seconds'):
            value = row.get(key)
            if finite(value) and 0 <= value <= 365*86400:
                clean[key] = round(value, 2)
        return clean

    def record(self, row):
        clean = self.sanitize(row)
        if clean is None:
            return
        self.events = (self.events + [clean])[-self.LIMIT:]
        try:
            atomic_json(self.path, self.events)
            self.failed = False
        except (OSError, ValueError):
            self.failed = True  # querying must continue even if diagnostics cannot save


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(name, data):
    """Call CryptProtectData/CryptUnprotectData for the current Windows user.

    Returns None on any failure (non-Windows, empty input, API error) so callers
    can decide what to do instead of silently storing a plaintext secret.
    """
    if os.name != "nt" or not data:
        return None
    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        call = getattr(crypt32, name)
        call.argtypes = [ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                         ctypes.POINTER(_DataBlob)]
        call.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        source = ctypes.create_string_buffer(data, len(data))
        in_blob = _DataBlob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_char)))
        out_blob = _DataBlob()
        if not call(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))
    except Exception:
        return None


def dpapi_protect(secret):
    """Encrypt a secret (str/bytes) for the current user; None when unavailable."""
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    return _dpapi("CryptProtectData", bytes(secret or b""))


def dpapi_unprotect(blob):
    """Decrypt a blob produced by dpapi_protect; None when unavailable/corrupt."""
    return _dpapi("CryptUnprotectData", bytes(blob or b""))


class KillJob:
    """Windows closes the entire owned query tree, even if the GUI crashes."""
    def __init__(self):
        self.handle = None
        if os.name != "nt":
            return
        class Basic(ctypes.Structure):
            _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                        ("flags", wintypes.DWORD), ("min_ws", ctypes.c_size_t),
                        ("max_ws", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                        ("scheduling", wintypes.DWORD)]
        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in
                        ("read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")]
        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", IO), ("process_memory", ctypes.c_size_t),
                        ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t),
                        ("peak_job", ctypes.c_size_t)]
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            err = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(err)

    def assign(self, process):
        if self.handle and not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


class SingleInstance:
    """Second launch asks the existing window to show, then exits."""
    def __init__(self, name):
        self.mutex = self.event = None
        self.existing = False
        if os.name != "nt":
            return
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        for method in ("CreateMutexW", "CreateEventW"):
            getattr(self.api, method).restype = wintypes.HANDLE
        self.api.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        self.api.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self.api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.api.SetEvent.argtypes = [wintypes.HANDLE]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.mutex = self.api.CreateMutexW(None, False, "Local\\" + name)
        if not self.mutex:
            raise ctypes.WinError(ctypes.get_last_error())
        self.existing = ctypes.get_last_error() == 183
        self.event = self.api.CreateEventW(None, False, False, "Local\\" + name + "-show")
        if not self.event:
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())
        if self.existing:
            self.api.SetEvent(self.event)

    def requested(self):
        return bool(self.event and self.api.WaitForSingleObject(self.event, 0) == 0)

    def close(self):
        for attr in ("event", "mutex"):
            handle = getattr(self, attr)
            if handle:
                self.api.CloseHandle(handle)
                setattr(self, attr, None)


PERCENT_KEYS = {
    "kimi": ("k5_pct", "kw_pct"), "codex": ("c5_pct", "cw_pct"),
    "glm": ("g5_pct", "gw_pct"), "main": ("cr_main24", "cr_main48"),
    "antigravity": ("a5_pct", "aw_pct", "a3p_pct", "a3p5_pct"),
    "ag_reset": (),
    # Pay-as-you-go accounts have no percentage quota; they report money.
    "deepseek": (),
    "tokens": (),
}

# Sources that report amounts instead of (or in addition to) percentages.
REQUIRED_KEYS = {"deepseek": ("ds_balance",), "tokens": ("ds_tokens_total", "ds_tokens_fresh")}


def validate_result(name, data):
    if name not in PERCENT_KEYS or not isinstance(data, dict):
        raise ValueError("invalid response")
    fields = {
        'kimi': ('k5_pct','kw_pct','k5_reset','kw_reset','k_plan'),
        'codex': ('c5_pct','cw_pct','c5_reset','cw_reset','c_plan','c_window_expired',
                  'cr_credit_count','cr_credit_expiry','cr_credit_expiries','cr_credit_tokens','cr_credit_scope','c_auto_balance'),
        'glm': ('g5_pct','gw_pct','g5_reset','gw_reset','g_plan'),
        'deepseek': ('ds_balance','ds_spend','ds_spend_day','ds_granted','ds_topped_up',
                     'ds_currency','ds_available','ds_plan','ds_spend_error'),
        'main': ('cr_main24','cr_main48','cr_main_updated','cr_main24_at','cr_main48_at',
                 'cr_main24_updated','cr_main48_updated','cr_main24_missing','cr_main48_missing',
                 'cr_main_phase','cr_main_signal_at','cr_main_expires_at','cr_main_review_at',
                 'cr_main_reset_at','cr_main_signal_key','cr_main_at'),
        'antigravity': ('a5_pct','a5_reset','a5_disabled','aw_pct','aw_reset',
                        'a3p_pct','a3p_reset','a3p5_pct','a3p5_reset',
                        'a_credits','a_credits_enabled','a_plan','a_captured_at'),
        'ag_reset': ('ag_reset_phase','ag_reset_level','ag_reset_at','ag_reset_type','ag_reset_scope',
                     'ag_reset_verified','ag_reset_signal_at','ag_reset_scheduled_at',
                     'ag_reset_expires_at','ag_reset_review_at','ag_reset_signal_key',
                     'ag_reset_updated','ag_reset_checked_at'),
        'tokens': ('ds_tokens_total','ds_tokens_fresh','ds_tokens_day'),
    }[name]
    data = {k: v for k, v in data.items() if k in fields}
    from datetime import date
    for key, value in list(data.items()):
        if value is None:
            continue
        if (key.endswith('_reset') or key in ('cr_credit_expiry', 'a_captured_at')
                or (key.startswith(('cr_main', 'ag_reset')) and key.endswith(('_updated', '_at')))):
            parsed = timestamp(value)
            if parsed is None:
                raise ValueError('invalid timestamp')
            data[key] = parsed
        elif key == 'cr_credit_expiries':
            if not isinstance(value, list) or len(value) > 10000 or any(timestamp(v) is None for v in value):
                raise ValueError('invalid expiries')
            data[key] = [timestamp(v) for v in value]
        elif key == 'cr_credit_tokens':
            if not isinstance(value, list) or len(value) > 10000 or any(
                    not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v) for v in value):
                raise ValueError('invalid voucher fingerprints')
        elif key in ('cr_credit_scope', 'cr_main_signal_key', 'ag_reset_signal_key'):
            if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError('invalid account scope')
        elif key == 'cr_main_phase':
            from quota_radar import PHASES
            if value not in PHASES:
                raise ValueError('invalid radar phase')
        elif key == 'ag_reset_phase':
            from quota_antigravity import AG_RESET_PHASES
            if value not in AG_RESET_PHASES:
                raise ValueError('invalid antigravity reset phase')
        elif key == 'ag_reset_level':
            from quota_antigravity import AG_WATCH_LEVELS
            if value not in AG_WATCH_LEVELS:
                raise ValueError('invalid antigravity watch level')
        elif key == 'ag_reset_type':
            from quota_antigravity import AG_RESET_TYPES
            if value not in AG_RESET_TYPES:
                raise ValueError('invalid antigravity reset type')
        elif key == 'ag_reset_verified':
            from quota_antigravity import AG_RESET_VERIFICATIONS
            if value not in AG_RESET_VERIFICATIONS:
                raise ValueError('invalid antigravity verification')
        elif key == 'ag_reset_scope':
            if not isinstance(value, str) or len(value) > 24:
                raise ValueError('invalid antigravity scope')
        elif key.endswith('_day'):
            if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
                raise ValueError('invalid date')
        elif key in ('c_window_expired','ds_available', 'cr_main24_missing', 'cr_main48_missing',
                     'a5_disabled', 'a_credits_enabled'):
            if not isinstance(value, bool):
                raise ValueError('invalid flag')
        elif key.endswith('_plan'):
            if not isinstance(value, str) or len(value) > 100:
                raise ValueError('invalid plan')
        elif key == 'ds_currency':
            if value not in ('CNY','USD'):
                raise ValueError('invalid currency')
        elif key == 'ds_spend_error':
            if value not in ('SpendWriteFailed',):
                raise ValueError('invalid status')
        elif not finite(value) or not 0 <= value <= 1e18:
            raise ValueError('invalid number')
        elif key.startswith('ds_tokens_') or key == 'cr_credit_count':
            if type(value) is not int:
                raise ValueError('invalid count')
    values = [data.get(key) for key in PERCENT_KEYS[name]]
    for value in values:
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not 0 <= value <= 100):
            raise ValueError("invalid percentage")
    for key in REQUIRED_KEYS.get(name, ()):
        value = data.get(key)
        if not finite(value) or value < 0:
            raise ValueError("invalid amount")
    if name == "tokens":
        from datetime import date
        if data.get("ds_tokens_day") != date.today().isoformat():
            raise ValueError("wrong usage date")
    if (all(value is None for value in values) and not REQUIRED_KEYS.get(name)
            and not (name == 'main' and data.get('cr_main_phase'))
            and not (name == 'ag_reset' and data.get('ag_reset_phase'))
            and not (name == 'antigravity' and finite(data.get('a_credits')))):
        raise ValueError("missing quota/probability")
    return data


class QueryProcess:
    def __init__(self, script, name):
        self.process = None
        self.job = KillJob()
        try:
            if getattr(sys, 'frozen', False):
                command = [str(Path(sys.executable).with_name('quota-cli.exe')), '--query', name]
            else:
                executable = str(Path(sys.executable).with_name("python.exe")) if os.name == "nt" else sys.executable
                command = [executable, "-u", script, "--query", name]
            self.process = subprocess.Popen(
                command, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            # Worker cannot start network/spawn Codex before ownership is secured.
            self.job.assign(self.process)
            self.process.stdin.write(b"go\n")
            self.process.stdin.close()
        except Exception:
            self.close()
            raise

    def poll(self):
        return self.process.poll()

    def result(self):
        # A descendant must not keep the stdout pipe open after its worker exits.
        self.job.close()
        return json.loads(self.process.stdout.read(32768).decode("utf-8"))

    def close(self):
        self.job.close()
        if self.process is not None:
            if self.process.poll() is None:
                self.process.kill()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
            if os.name == "nt":
                # Popen may cache the exit code before Windows signals complete teardown.
                self.job.api.WaitForSingleObject(int(self.process._handle), 1000)
            for stream in (self.process.stdin, self.process.stdout):
                if stream is not None and not stream.closed:
                    stream.close()


class Scheduler:
    """At most two workers; each attempt has a hard deadline; one schedule/source."""
    def __init__(self, script, on_result, interval=900, factory=QueryProcess,
                 monotonic=time.monotonic, wall=time.time, on_event=None):
        self.script, self.on_result, self.interval = script, on_result, interval
        self.factory, self.monotonic, self.wall = factory, monotonic, wall
        self.states = {}
        self.closed = False
        self.last_mono, self.last_wall = monotonic(), wall()
        self.on_event = on_event

    def _event(self, event, source, **fields):
        if self.on_event:
            try:
                self.on_event(dict(event=event, source=source, at=self.wall(), **fields))
            except Exception:
                pass  # diagnostic callbacks cannot stop the refresh scheduler

    def configure(self, names):
        for name in list(self.states):
            if name not in names:
                state = self.states.pop(name)
                if state.get("worker"):
                    state["worker"].close()
        for name in names:
            self.states.setdefault(name, dict(due=0, attempt=0, worker=None))

    def refresh(self):
        # Repeated clicks cannot spawn duplicates or reset active timeouts.
        for state in self.states.values():
            if state["worker"] is None:
                cooldown = state.get('cooldown_until', 0)
                state.update(due=cooldown if cooldown > self.wall() else 0, attempt=0)
                if cooldown > self.wall():
                    state['due'] = self.monotonic() + cooldown-self.wall()

    @property
    def active(self):
        return any(s["worker"] is not None for s in self.states.values())

    def _finish(self, name, state, payload, now):
        worker = state["worker"]
        state["worker"] = None
        if worker:
            worker.close()
        if payload.get("ok"):
            try:
                payload = dict(payload, data=validate_result(name, payload.get("data")))
            except (ValueError, TypeError):
                payload = dict(ok=False, error="InvalidResponse", retryable=True)
        success = bool(payload.get("ok"))
        retry_after = payload.get('retry_after')
        if not success and payload.get('error') == 'HTTP429':
            delay = min(86400, max(60, retry_after)) if finite(retry_after) else 60
            state['cooldown_until'] = self.wall() + delay
        elif success:
            state.pop('cooldown_until', None)
        if success:
            state.update(attempt=0, due=now + self.interval)
            if name in ('codex','kimi','glm','antigravity'):
                wall = self.wall()
                prefix = {'codex':'c','kimi':'k','glm':'g','antigravity':'a'}[name]
                resets = [payload["data"].get(prefix+k) for k in ('5_reset', 'w_reset')]
                future = [v - wall + 1 for v in resets
                          if isinstance(v, (int, float)) and math.isfinite(v) and v > wall]
                if future:
                    state["due"] = min(state["due"], now + min(future))
        elif payload.get("retryable", True) and state["attempt"] < 3:
            delay = 2 if state['attempt'] == 1 else 5
            retry_after = payload.get('retry_after')
            if isinstance(retry_after, (int, float)) and math.isfinite(retry_after):
                delay = max(delay, min(86400, max(0, retry_after)))
            state["due"] = now + delay
        else:
            # Exhausted rounds back off five minutes; auth errors wait normal interval.
            state.update(attempt=0, due=now + (300 if payload.get("retryable", True) else self.interval))
        if state.get('cooldown_until', 0) > self.wall():
            state['due'] = max(state['due'], now+state['cooldown_until']-self.wall())
        state["error"] = None if success else payload.get("error", "QueryFailed")
        diagnostics = dict(
            duration_seconds=round(now - state.get("started", now), 2),
            retry_in_seconds=round(state["due"] - now),
            attempt=state.get("last_attempt", 0))
        self._event('result', name, ok=success, error=state['error'], **diagnostics)
        self.on_result(name, payload, diagnostics)

    def tick(self):
        if self.closed:
            return
        now, wall = self.monotonic(), self.wall()
        gap = max(now - self.last_mono, wall - self.last_wall)
        if gap > 30:
            self._event('loop_gap', 'system', gap_seconds=gap)
        # Windows monotonic clocks can exclude suspend time. Detect that separately.
        suspended = max(0, (wall - self.last_wall) - (now - self.last_mono))
        self.last_mono, self.last_wall = now, wall
        if suspended > 30:
            for state in self.states.values():
                state["due"] -= suspended
                if state["worker"]:
                    state["started"] -= suspended
        for name, state in list(self.states.items()):
            worker = state["worker"]
            if worker is None:
                continue
            timeout = 65 if name == "kimi" else 50 if name == "codex" else 25
            if now - state["started"] >= timeout:
                self._finish(name, state, dict(ok=False, error="Timeout", retryable=True), now)
            elif worker.poll() is not None:
                try:
                    payload = worker.result()
                    if not isinstance(payload, dict):
                        raise ValueError()
                except Exception:
                    payload = dict(ok=False, error="WorkerFailed", retryable=True)
                self._finish(name, state, payload, now)
        capacity = 2 - sum(s["worker"] is not None for s in self.states.values())
        for name, state in self.states.items():
            if capacity <= 0:
                break
            if state["worker"] is not None or state["due"] > now:
                continue
            state["attempt"] += 1
            late = max(0, now - state['due']) if state['due'] else 0
            state.update(started=now, last_attempt=state["attempt"])
            self._event('start', name, attempt=state['attempt'], late_by_seconds=late)
            try:
                state["worker"] = self.factory(self.script, name)
                capacity -= 1
            except Exception:
                self._finish(name, state, dict(ok=False, error="StartFailed", retryable=True), now)

    def close(self):
        self.closed = True
        for state in self.states.values():
            if state["worker"]:
                state["worker"].close()
                state["worker"] = None

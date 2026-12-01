"""Headless commands. Standard library only; no Tk, tray or scheduler imports."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
from functools import lru_cache
from datetime import datetime
from app_version import APP_VERSION
from quota_state import (SOURCES, ACCOUNT_SOURCES, source_status, window_expired,
                         error_label, finite, credit_status, timestamp, radar_status,
                         merge_radar, ag_reset_status)

PUBLIC_FIELDS = {
    'kimi': ('k5_pct','kw_pct','k5_reset','kw_reset'),
    'codex': ('c5_pct','cw_pct','c5_reset','cw_reset','cr_credit_count','cr_credit_expiry','cr_credit_expiries','c_window_expired',
              'c_auto_balance'),
    'glm': ('g5_pct','gw_pct','g5_reset','gw_reset'),
    'deepseek': ('ds_balance','ds_spend','ds_spend_day','ds_currency','ds_available','ds_spend_error'),
    'antigravity': ('a5_pct','a5_reset','a5_disabled','aw_pct','aw_reset',
                    'a3p_pct','a3p_reset','a3p5_pct','a3p5_reset',
                    'a_credits','a_credits_enabled','a_plan','a_captured_at'),
    'main': ('cr_main24','cr_main48','cr_main_updated','cr_main24_at','cr_main48_at',
             'cr_main24_updated','cr_main48_updated','cr_main24_missing','cr_main48_missing',
             'cr_main_phase','cr_main_signal_at','cr_main_expires_at','cr_main_review_at',
             'cr_main_reset_at','cr_main_at'),
    'ag_reset': ('ag_reset_phase','ag_reset_level','ag_reset_at','ag_reset_type','ag_reset_scope',
                 'ag_reset_verified','ag_reset_signal_at','ag_reset_scheduled_at',
                 'ag_reset_expires_at','ag_reset_review_at','ag_reset_updated','ag_reset_checked_at'),
    'tokens': ('ds_tokens_total','ds_tokens_fresh','ds_tokens_day'),
}

def safe_data(name, data):
    output = {}
    for key in PUBLIC_FIELDS[name]:
        value = data.get(key)
        if key.endswith('_reset'):
            value = timestamp(value)
        if value is None or finite(value) or isinstance(value, bool):
            output[key] = value
        elif key.endswith('_day') and isinstance(value, str):
            try:
                output[key] = datetime.strptime(value, '%Y-%m-%d').date().isoformat()
            except ValueError:
                pass
        elif key == 'ds_currency' and value in ('CNY','USD'):
            output[key] = value
        elif key == 'cr_main_phase':
            from quota_radar import PHASES
            if value in PHASES:
                output[key] = value
        elif key == 'ag_reset_phase':
            from quota_antigravity import AG_RESET_PHASES
            if value in AG_RESET_PHASES:
                output[key] = value
        elif key == 'ag_reset_level':
            from quota_antigravity import AG_WATCH_LEVELS
            if value in AG_WATCH_LEVELS:
                output[key] = value
        elif key == 'ag_reset_type':
            from quota_antigravity import AG_RESET_TYPES
            if value in AG_RESET_TYPES:
                output[key] = value
        elif key == 'ag_reset_verified':
            from quota_antigravity import AG_RESET_VERIFICATIONS
            if value in AG_RESET_VERIFICATIONS:
                output[key] = value
        elif key == 'ag_reset_scope' and isinstance(value, str) and len(value) <= 24:
            output[key] = value
        elif key == 'a_plan' and isinstance(value, str) and len(value) <= 40:
            output[key] = value
        elif key == 'ds_spend_error' and value == 'SpendWriteFailed':
            output[key] = value
        elif key == 'cr_credit_expiries' and isinstance(value, list) and all(finite(x) for x in value):
            output[key] = value
    return output

def configured(m):
    return dict(kimi=os.path.isfile(m.KIMI_CRED),
                codex=os.path.isfile(os.path.join(m.CODEX_HOME, 'auth.json')),
                glm=bool(m.glm_api_key()), deepseek=bool(m.deepseek_api_key()),
                antigravity=os.path.isfile(m.antigravity_snapshot_path()))

def read_json(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def collect(m, fresh=False, factory=None):
    from monitor_runtime import QueryProcess, validate_result
    flags = m.available_sources()
    for source in ACCOUNT_SOURCES:
        flags[source] = flags[source] and m.CFG.get('show_'+source, False)
    flags['tokens'] = flags['tokens'] and m.CFG.get('show_deepseek', False)
    cache = read_json(m.CACHE_FILE).get('sources', {})
    if not isinstance(cache, dict):
        cache = {}
    sources, errors = {}, {}
    now = time.time()
    for name in SOURCES:
        if not flags[name]:
            sources[name] = dict(ok=False, stale=False, state='not_configured', error=None, data={})
            continue
        record = cache.get(name, {})
        record = record if isinstance(record, dict) else {}
        data = record.get('data', {})
        identity = m.source_identity(name)
        if identity is not None and identity != record.get('identity'):
            data = {}
        stamp = record.get('success_at', 0)
        if not finite(stamp) or not 0 < stamp <= now+60:
            data, stamp = {}, 0
        try:
            data = validate_result(name, data)
            data = safe_data(name, data)
        except (ValueError, TypeError, KeyError):
            data, stamp = {}, 0
        error, verified = None, False
        if fresh:
            worker = None
            try:
                worker = (factory or QueryProcess)(str(Path(m.__file__).resolve()), name)
                deadline = time.monotonic() + (65 if name == 'kimi' else 50 if name == 'codex' else 25)
                while worker.poll() is None:
                    if time.monotonic() >= deadline:
                        raise TimeoutError()
                    time.sleep(.05)
                result = worker.result()
                if identity != m.source_identity(name):
                    data, stamp = {}, 0
                    raise ValueError('credential context changed')
                if result.get('ok'):
                    clean = validate_result(name, result['data'])
                    clean = merge_radar(data, clean) if name == 'main' else clean
                    data, stamp, verified = safe_data(name, clean), time.time(), True
                else:
                    error = error_label(result.get('error'), name)
            except Exception as exc:
                error = error_label(type(exc).__name__)
            finally:
                if worker is not None:
                    worker.close()
        status = source_status(data, stamp, verified, error, now=time.time())
        if name == 'main':
            status.update(radar_status(data, m.CFG.get('radar_window', 24), verified, error))
        elif name == 'ag_reset':
            status.update(ag_reset_status(data, verified, error))
        prefix = {'kimi':('k5','kw'),'codex':('c5','cw'),'glm':('g5','gw'),'antigravity':('a5','aw')}.get(name, ())
        expired = [p for p in prefix if window_expired(data, p)]
        if expired:
            status.update(stale=True, state='window_expired', reason='窗口已过期')
        if name == 'deepseek' and data.get('ds_spend_day') != datetime.now().date().isoformat():
            data.pop('ds_spend', None)
        if data.get('ds_spend_error'):
            error = error_label(data['ds_spend_error'])
        if name == 'tokens' and data.get('ds_tokens_day') != datetime.now().date().isoformat():
            data.pop('ds_tokens_total', None)
            data.pop('ds_tokens_fresh', None)
            status.update(stale=True, state='stale', reason='统计日期已过期')
        if name == 'codex' and data:
            count, expiry, note = credit_status(data)
            data.update(cr_credit_count=count, cr_credit_expiry=expiry)
        if not data and not error:
            error = '暂无数据'
        if error:
            errors[name] = error
        sources[name] = dict(ok=bool(data) and not error, stale=status['stale'], state=status['state'],
            error=error, last_success=datetime.fromtimestamp(stamp).astimezone().isoformat() if stamp else None,
            expired_windows=expired, data=data)
    active = [v for k,v in sources.items() if k not in ('main', 'ag_reset') and v['state'] != 'not_configured']
    useful = any(v['data'] for v in active)
    code = 2 if not useful else 1 if errors or m.CONFIG_ISSUES or any(v['stale'] for v in active) else 0
    return dict(schema=1,app_version=APP_VERSION,generated_at=datetime.now().astimezone().isoformat(),
                source='fresh' if fresh else 'cache',sources=sources,errors=errors), code

def module_available(name):
    if getattr(sys, 'frozen', False) and Path(sys.executable).name.lower() == 'quota-cli.exe' and (
            name in ('tkinter', 'PIL', 'pystray') or name.startswith('widget_') and name != 'widget_style'):
        return gui_runtime_ok()
    try:
        return importlib.util.find_spec(name) is not None
    except (ValueError, ModuleNotFoundError):
        return False


@lru_cache(maxsize=1)
def gui_runtime_ok():
    import subprocess
    try:
        result = subprocess.run([str(Path(sys.executable).with_name('quota-widget.exe')), '--launch-check'],
                                timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=0x08000000)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

def doctor(m):
    from quota_install import source_paths, running
    code_root, assets = source_paths()
    manifest = (assets/'runtime-files.txt').read_text(encoding='utf-8').splitlines()
    missing = [n for n in manifest if not (module_available(n[:-3]) if getattr(sys,'frozen',False) else (code_root/n).is_file())]
    deps = {'tkinter':module_available('tkinter'),'Pillow':module_available('PIL'),
            'pystray':module_available('pystray'),
            'zstd':module_available('compression.zstd' if sys.version_info >= (3,14) else 'backports.zstd')}
    flags = configured(m)
    snapshot, _ = collect(m)
    debug = read_json(m.DEBUG_FILE)
    recent_errors = debug.get('errors', {})
    recent_errors = recent_errors if isinstance(recent_errors, dict) else {}
    lines = [f'AI Quota Widget {APP_VERSION} | 临界思潮',
             f'Python {sys.version.split()[0]} / {sys.platform}',
             '依赖可发现（不代表已实测GUI）：' + '  '.join(k+(' OK' if v else ' 缺失') for k,v in deps.items()),
             f'运行模块 {len(manifest)-len(missing)}/{len(manifest)}' + (' 缺失：'+','.join(missing) if missing else ' 齐全'),
             '配置：' + ('异常，请检查config.json字段类型/文件格式' if m.CONFIG_ISSUES else '可读/使用默认值'),
             '本机实例：' + ('运行中' if running() else '未运行'),
             '此报告离线，不测试网络、不显示密钥、路径、账号或余额。']
    from quota_paths import data_locations
    target, legacy = data_locations(Path(m.__file__).parent)
    if legacy:
        lines.append('数据位置：共享用户目录' if Path(m.DATA_DIR) == target else
                     '数据位置：旧版目录；首次启动新版窗口时迁移，诊断本身不改数据。')
    for name in ACCOUNT_SOURCES:
        state = snapshot['sources'][name]
        label = '凭据存在' if flags[name] else '未配置（可跳过）'
        lines.append(f'{name}: {label}; {state["state"]}; 上次成功={state.get("last_success") or "无"}; '
                     f'最后错误={error_label(recent_errors.get(name)) or "无记录"}')
    lines.append('雷达：codex-reset.com，第三方预告/线索评分及完成状态，非OpenAI官方概率；本次未联网核验。')
    lines.append('Antigravity 雷达：gemini-resets.com，第三方排期预告/重置线索及24小时内重置状态，非Google官方排期；本次未联网核验。')
    from quota_network import settings
    try:
        modes = settings(m.CFG)
        lines.append('网络模式（不包含代理地址）：' + ' / '.join(n+':'+v['mode'] for n,v in modes.items()))
    except ValueError:
        lines.append('网络配置无效，查询暂停；请在右键网络设置中修正。')
    update = debug.get('update')
    if isinstance(update, dict) and isinstance(update.get('last_error'), dict):
        issue = update['last_error']
        from quota_state import safe_error
        phase = {'check':'检查', 'download':'下载', 'verify':'校验'}.get(issue.get('phase'), '处理')
        lines.append('最近更新'+phase+'：'+error_label(safe_error(issue.get('error'))))
    lines.append('今日金额为本机余额差额估算，token仅统计本机Harness，均非官方账单。')
    from monitor_runtime import QueryHistory
    history = QueryHistory(Path(m.DEBUG_FILE).with_name('query-history.json'))
    if history.failed or debug.get('history_write_failed'):
        lines.append('查询历史记录不可用或保存失败；不影响账户查询。')
    if history.events:
        lines.append('最近查询事件（保留最近200条；下列为末12条，历史失败不代表当前仍失败）：')
        for event in history.events[-12:]:
            try:
                when = datetime.fromtimestamp(event['at']).strftime('%m-%d %H:%M:%S')
            except (ValueError, OverflowError, OSError):
                when = '时间不可用'
            if event['event'] == 'result':
                detail = '成功' if event['ok'] else error_label(event['error'])
                detail += f"; 耗时={event.get('duration_seconds',0)}s; 下次查询={event.get('retry_in_seconds',0)}s后"
            elif event['event'] == 'start':
                detail = f"开始第{event.get('attempt',1)}次; 调度延迟={event.get('late_by_seconds',0)}s"
            else:
                detail = f"主循环间隔={event.get('gap_seconds',0)}s（不单凭此判断休眠或卡顿）"
            lines.append(f"{when} {event['source']}: {detail}")
    if debug.get('startup_error') or debug.get('ui_error'):
        lines.append('最近界面/启动异常：' + error_label(debug.get('startup_error') or debug.get('ui_error')))
    fatal = bool(missing) or not all(deps[k] for k in ('tkinter','Pillow','pystray'))
    if not any(flags.values()):
        lines.append('未检测到已登录的AI CLI或API Key：请登录Kimi/Codex，或配置GLM/DeepSeek Key。')
        code = 1  # configuration pending, not a broken installation
    else:
        code = 1 if missing or not all(deps.values()) or m.CONFIG_ISSUES or recent_errors or debug.get('startup_error') or debug.get('ui_error') else 0
    if fatal:
        lines.append('必要运行环境损坏，请重新安装成品包。')
        code = 2
    elif not deps['zstd']:
        lines.append('本机 token 统计组件缺失；不影响独立余额查询。')
        code = 1
    return '\n'.join(lines), code

def summary(snapshot):
    lines = [f'AI Quota Widget {APP_VERSION} · 临界思潮 · {snapshot["source"]}']
    labels = {'k5_pct':'5小时剩余','kw_pct':'每周剩余','c5_pct':'5小时剩余',
              'cw_pct':'每周剩余','g5_pct':'5小时剩余','gw_pct':'每周剩余',
              'a5_pct':'5小时剩余','aw_pct':'每周剩余','a3p_pct':'第三方池剩余','a_credits':'AI积分',
              'cr_credit_count':'重置券','ds_balance':'余额','ds_spend':'今日估算',
              'ds_tokens_total':'今日总token','ds_tokens_fresh':'今日非缓存token',
              'cr_main24':'24小时预测','cr_main48':'48小时预测'}
    states = {'ok':'已查询','unverified':'缓存待核验','stale':'旧数据','window_expired':'窗口已过期','empty':'暂无数据'}
    for name, row in snapshot['sources'].items():
        if row['state'] == 'not_configured':
            continue
        values = []
        if name == 'main' and row['data'].get('cr_main_phase'):
            from quota_radar import radar_view
            view = radar_view(row['data'])
            text = view['note'] + (f' {view["score"]}%' if view['score'] is not None else '')
            lines.append(f'main: {text}  [{row["error"] or states.get(row["state"], row["state"])}]')
            continue
        if name == 'ag_reset' and row['data'].get('ag_reset_phase'):
            from quota_antigravity import ag_reset_view
            view = ag_reset_view(row['data'])
            text = view['text'] if view else '--'
            lines.append(f'ag_reset: {text}  [{row["error"] or states.get(row["state"], row["state"])}]')
            continue
        for key, label in labels.items():
            value = row['data'].get(key)
            if value is not None:
                suffix = '%' if key.endswith('_pct') or key.startswith('cr_main') else '张' if key == 'cr_credit_count' else ''
                prefix = ('¥' if row['data'].get('ds_currency') == 'CNY' else '$') if key in ('ds_balance','ds_spend') else ''
                values.append(f'{label} {prefix}{value}{suffix}')
        lines.append(f'{name}: {"  ".join(values) or "--"}  [{row["error"] or states.get(row["state"], row["state"])}]')
    if len(lines) == 1:
        lines.append('未检测到已登录的AI CLI或API Key；请登录Kimi/Codex或配置GLM/DeepSeek。')
    lines.append('今日金额为本机余额差额估算，token仅统计本机Harness，均非官方账单。雷达为第三方预测。')
    return '\n'.join(lines)

def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description='AI Quota Widget | 临界思潮 · Windows额度监控')
    mode = parser.add_mutually_exclusive_group()
    for flag in ('doctor','json','once','install','version','launch-check','agy-statusline'):
        mode.add_argument('--'+flag, action='store_true')
    parser.add_argument('--fresh', action='store_true', help='显式联网查询（仅json/once）')
    parser.add_argument('--data-dir', help='本机状态目录，不输出到诊断')
    parser.add_argument('--dest', help='安装位置')
    parser.add_argument('--no-autostart', action='store_true')
    parser.add_argument('--skip-deps', action='store_true')
    args = parser.parse_args(argv)
    if args.fresh and not (args.json or args.once):
        parser.error('--fresh需要--json或--once')
    if (args.dest or args.no_autostart or args.skip_deps) and not args.install:
        parser.error('安装选项需要--install')
    if args.version:
        print(APP_VERSION)
        return 0
    if args.launch_check:
        if getattr(sys, 'frozen', False):
            if Path(sys.executable).name.lower() == 'quota-cli.exe':
                return 0 if gui_runtime_ok() else 2
            try:
                import tkinter, PIL, pystray
            except (ImportError, OSError):
                print('必要运行环境损坏，请重新解压安装完整成品包。')
                return 2
            return 0
        import subprocess
        check = subprocess.run([sys.executable,'-c','import tkinter,PIL,pystray'], capture_output=True)
        if check.returncode:
            print('启动环境缺少Tk/Pillow/pystray。请重新运行install.ps1修复；--doctor可生成诊断。')
            return 2
        return 0
    if args.data_dir:
        os.environ['AI_QUOTA_WIDGET_DATA_DIR'] = str(Path(args.data_dir).resolve())
    if args.agy_statusline:
        from quota_paths import resolve_data_dir
        from quota_antigravity import capture_statusline_stdin, snapshot_path_for
        raw = sys.stdin.read(262144)
        if raw and raw.strip():
            data_dir = resolve_data_dir(str(Path(__file__).resolve().parent))
            try:
                capture_statusline_stdin(snapshot_path_for(data_dir), raw)
            except Exception:
                return 0
        return 0
    if args.install:
        from quota_install import install
        try:
            print(install(args.dest, skip_deps=args.skip_deps))
            return 0
        except Exception as exc:
            print('安装未完成：'+str(exc), file=sys.stderr)
            return 2
    if not (args.doctor or args.json or args.once):
        parser.print_help()
        return 0
    # Imported with a headless flag even when invoked via a package entry point.
    if '--doctor' not in sys.argv and not any(x in sys.argv for x in ('--json','--once')):
        sys.argv.append('--doctor')
    import quota_monitor as m
    if args.doctor:
        report, code = doctor(m)
        print(report)
    else:
        report, code = collect(m, args.fresh)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False) if args.json else summary(report))
    return code

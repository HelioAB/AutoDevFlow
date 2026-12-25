"""r-07 V5 managed CLI dispatch and verification prototype.

Runs inside the designated initiator's own process tree, from the project
root. The default V5 pairing is codex-ds -> codex-glm; the reverse retest can
supply the two profiles in the JSON payload. The script verifies the selected
configuration, unique Orca worktree, READY worker baseline, empty exclusive
task directory, sends one Orca mailbox task to the managed worker terminal,
polls read-only, and verifies the final reply and a.txt bytes without printing
random values or credentials.

`limited=true` from Orca `agent read` is recorded as an observation only.
Both Unicode and ASCII truncation markers are rejected.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import time
import tomllib

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
BASE = pathlib.Path(__file__).resolve().parent
ORCA = os.environ.get('ORCA_CLI_COMMAND') or shutil.which('orca') or 'orca'

READY_USER = '只回复 READY，不操作文件'
READY_ASSISTANT = 'READY'

PROFILES = {
    'ds': {
        'model': 'deepseek-flash',
        'effort': 'high',
        'baseUrl': 'https://api.deepseek.com',
        'envKey': 'CODEX_SWITCH_DS_KEY',
        'wireApi': 'responses',
    },
    'glm': {
        'model': 'glm-5.3',
        'effort': 'high',
        'baseUrl': 'https://open.bigmodel.cn/api/v1',
        'envKey': 'CODEX_SWITCH_GLM_KEY',
        'wireApi': 'responses',
    },
}
UUID_RE = re.compile(
    r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b'
)


def api(*args):
    env = os.environ.copy()
    p = subprocess.run(
        [ORCA, *args, '--json'],
        capture_output=True,
        text=True,
        env=env,
    )
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f'orca returned non-JSON for {args}: {p.stderr[:500]}') from exc
    if p.returncode != 0 or not data.get('ok'):
        raise RuntimeError(f'orca failed for {args}: {p.stdout[:1000]} {p.stderr[:500]}')
    return data['result']


def digest(data: bytes):
    return [hashlib.sha256(data).hexdigest(), len(data), data.endswith(b'\n')]


def history(session_id):
    return api('agent', 'read', session_id)


def ps_command(pid):
    return subprocess.check_output(
        ['ps', '-p', str(pid), '-o', 'command='], text=True
    ).strip()


def ps_parent(pid):
    out = subprocess.check_output(
        ['ps', '-p', str(pid), '-o', 'ppid='], text=True
    ).strip()
    return int(out) if out else 0


def parse_codex_command(cmd: str):
    parts = shlex.split(cmd)
    if not parts or pathlib.Path(parts[0]).name != 'codex':
        raise ValueError(f'not a codex command: {cmd!r}')

    def one(flags):
        vals = []
        i = 1
        while i < len(parts):
            tok = parts[i]
            for flag in flags:
                if tok == flag and i + 1 < len(parts):
                    vals.append(parts[i + 1])
                elif tok.startswith(flag + '='):
                    vals.append(tok.split('=', 1)[1])
            i += 1
        if len(set(vals)) != 1:
            raise ValueError(f'ambiguous or missing {flags} in command: {cmd!r}')
        return vals[0]

    profile = one(['-p', '--profile'])
    model = one(['-m', '--model'])
    if 'gpt' in cmd.lower():
        raise ValueError('GPT fallback is forbidden in V5')
    return {'profile': profile, 'model': model}


def validate_profile_data(profile: str, data: dict, catalog_models: list[str]):
    expected = PROFILES[profile]
    if data.get('model') != expected['model']:
        raise ValueError(f'{profile}: model drift')
    if data.get('model_reasoning_effort') != expected['effort']:
        raise ValueError(f'{profile}: effort drift')
    if data.get('model_provider') != profile:
        raise ValueError(f'{profile}: provider drift')
    providers = data.get('model_providers')
    if not isinstance(providers, dict) or list(providers.keys()) != [profile]:
        raise ValueError(f'{profile}: unexpected model providers')
    conn = providers[profile]
    for key, want in (
        ('name', profile),
        ('base_url', expected['baseUrl']),
        ('env_key', expected['envKey']),
        ('wire_api', expected['wireApi']),
    ):
        if conn.get(key) != want:
            raise ValueError(f'{profile}: connection field {key} drift')
    if expected['model'] not in catalog_models:
        raise ValueError(f'{profile}: target model missing from catalog')
    if any('gpt' in str(m).lower() for m in catalog_models):
        raise ValueError(f'{profile}: GPT fallback unexpectedly present in catalog')
    return {
        'profile': profile,
        'model': expected['model'],
        'effort': expected['effort'],
        'provider': profile,
        'baseUrl': expected['baseUrl'],
        'wireApi': expected['wireApi'],
        'catalogModels': list(catalog_models),
    }


def load_profile_runtime(profile: str, home: pathlib.Path | None = None):
    home = home or pathlib.Path(os.environ.get('CODEX_HOME') or (pathlib.Path.home() / '.codex'))
    path = home / f'{profile}.config.toml'
    data = tomllib.loads(path.read_text())
    catalog_path = pathlib.Path(data.get('model_catalog_json', ''))
    if not catalog_path.is_file():
        raise ValueError(f'{profile}: catalog file missing')
    catalog = json.loads(catalog_path.read_text())
    models = [m.get('slug') for m in catalog.get('models', []) if isinstance(m, dict)]
    return validate_profile_data(profile, data, models)


def validate_tui_preview(preview: str, profile: str):
    expected = PROFILES[profile]
    if f"{expected['model']} {expected['effort']}" not in preview:
        raise ValueError(f'{profile}: TUI does not show expected model/effort')
    if 'gpt' in preview.lower():
        raise ValueError(f'{profile}: GPT fallback appears in TUI')
    return {'model': expected['model'], 'effort': expected['effort']}


def extract_native_session_id(preview: str):
    ids = UUID_RE.findall(preview)
    if not ids:
        raise ValueError('TUI preview missing native session id')
    return ids[-1]


def find_rollout(native_session_id: str, home: pathlib.Path | None = None):
    home = home or pathlib.Path(os.environ.get('CODEX_HOME') or (pathlib.Path.home() / '.codex'))
    patterns = [
        f'sessions/**/rollout-*-{native_session_id}.jsonl',
        f'sessions/**/*{native_session_id}*.jsonl',
    ]
    matches = []
    for pat in patterns:
        matches = sorted(home.glob(pat))
        if matches:
            break
    if len(matches) != 1:
        raise ValueError(f'native rollout lookup for {native_session_id} matched {len(matches)} files')
    return matches[0]


def verify_native_rollout(native_session_id: str, profile: str, home: pathlib.Path | None = None):
    expected = PROFILES[profile]
    path = find_rollout(native_session_id, home)
    provider = None
    contexts = []
    with path.open(errors='replace') as fh:
        for line in fh:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get('type') == 'session_meta':
                provider = (obj.get('payload') or {}).get('model_provider')
            elif obj.get('type') == 'turn_context':
                pl = obj.get('payload') or {}
                contexts.append((pl.get('model'), pl.get('effort')))
    if provider != profile:
        raise ValueError(f'{profile}: native provider drift ({provider!r})')
    if (expected['model'], expected['effort']) not in contexts:
        raise ValueError(f'{profile}: native rollout has no expected model/effort context')
    return {
        'path': str(path),
        'provider': provider,
        'model': expected['model'],
        'effort': expected['effort'],
        'turnContextCount': len(contexts),
    }


def verify_initiator_process_tree(
    endpoint: dict, profile: str = 'ds', ps_cmd_fn=None, ps_pp_fn=None
):
    if profile not in PROFILES:
        raise ValueError(f'unknown initiator profile: {profile!r}')
    ps_cmd_fn = ps_cmd_fn or ps_command
    ps_pp_fn = ps_pp_fn or ps_parent
    pid = os.getpid()
    seen = set()
    found = None
    while pid and pid not in seen:
        seen.add(pid)
        cmd = ps_cmd_fn(pid).strip()
        try:
            parsed = parse_codex_command(cmd)
        except ValueError:
            parsed = None
        if parsed == {'profile': profile, 'model': PROFILES[profile]['model']}:
            found = {'pid': pid, 'command': cmd}
            break
        pid = ps_pp_fn(pid)
    if found is None:
        raise ValueError(f'dispatch is not running inside a codex-{profile} process tree')
    if endpoint.get('pid') is not None and int(endpoint['pid']) != found['pid']:
        raise ValueError(f'initiator PID does not match codex-{profile} ancestor')
    if endpoint.get('command') and endpoint['command'] != found['command']:
        raise ValueError('initiator command passed by caller differs from process tree')
    return found


def verify_ds_process_tree(endpoint: dict, ps_cmd_fn=None, ps_pp_fn=None):
    """Backward-compatible V5 helper; main() uses the profile-aware variant."""
    return verify_initiator_process_tree(
        endpoint, 'ds', ps_cmd_fn=ps_cmd_fn, ps_pp_fn=ps_pp_fn
    )


def verify_terminal_receipt(receipt, expected_root=None):
    if not isinstance(receipt, dict):
        return None, 'terminal receipt is not an object'
    t = receipt.get('terminal')
    if not isinstance(t, dict):
        return None, 'terminal receipt missing terminal object'
    handle = t.get('handle')
    pane = t.get('paneKey')
    inc = t.get('incarnationId')
    if not handle or not str(handle).startswith('term_'):
        return None, 'terminal receipt missing handle'
    if not inc:
        return None, 'terminal receipt missing incarnationId'
    if pane != f"{t.get('tabId')}:{t.get('leafId')}":
        return None, 'terminal receipt paneKey mismatch'
    if expected_root is not None:
        wid = t.get('worktreeId')
        if not isinstance(wid, str) or '::' not in wid:
            return None, 'terminal receipt missing worktreeId'
        wid_path = wid.split('::', 1)[1]
        if os.path.realpath(wid_path) != os.path.realpath(str(expected_root)):
            return None, 'terminal receipt worktree mismatch'
    return {
        'handle': handle,
        'paneKey': pane,
        'incarnationId': inc,
        'worktreeId': t.get('worktreeId'),
        'processId': t.get('processId'),
    }, None


def send_task(api_fn, target_handle, subject, body):
    """Send the one authorized task mail using Orca's dispatch message type."""
    return api_fn(
        'orchestration', 'send', '--type', 'dispatch',
        '--to', target_handle, '--subject', subject, '--body', body,
    )


def verify_mail_receipt(receipt, target_handle, subject):
    if not isinstance(receipt, dict):
        return None, 'receipt is not an object'
    raw = json.dumps(receipt)
    ids = re.findall(r'msg_[a-zA-Z0-9]+', raw)
    if not ids:
        return None, 'receipt missing msg_ id'
    if len(set(ids)) != 1:
        return None, 'receipt contains multiple message ids'
    msg_id = ids[0]
    to_val = receipt.get('to') or receipt.get('recipient') or receipt.get('target')
    if to_val is not None and to_val != target_handle:
        return msg_id, f'receipt target mismatch: {to_val} != {target_handle}'
    subj_val = receipt.get('subject')
    if subj_val is not None and subj_val != subject:
        return msg_id, f'receipt subject mismatch: {subj_val} != {subject}'
    return msg_id, None


verify_receipt = verify_mail_receipt


def verify_launch_receipt(receipt, expected_handle=None, expected_operation_id=None):
    """Validate an `orca agent launch --json` result for the optional prompt path."""
    if not isinstance(receipt, dict):
        return None, 'launch receipt is not an object'
    launch = receipt.get('launch') if isinstance(receipt.get('launch'), dict) else receipt
    outcome = launch.get('outcome') if isinstance(launch.get('outcome'), dict) else {}
    prompt = launch.get('prompt') if isinstance(launch.get('prompt'), dict) else {}
    kind = outcome.get('kind')
    handle = outcome.get('handle') or launch.get('agentTerminalHandle') or launch.get('handle')
    prompt_outcome = prompt.get('outcome')
    op_id = launch.get('operationId') or receipt.get('operationId')
    errs = []
    if kind != 'terminal':
        errs.append(f'launch outcome is not terminal ({kind!r})')
    if not handle or not str(handle).startswith('term_'):
        errs.append('launch receipt missing terminal handle')
    elif expected_handle is not None and handle != expected_handle:
        errs.append('launch target handle mismatch')
    if prompt_outcome not in ('journaled', 'handed-to-terminal'):
        errs.append(f'prompt not delivered ({prompt_outcome!r})')
    if expected_operation_id is not None and op_id != expected_operation_id:
        errs.append('launch operationId mismatch')
    info = {
        'kind': kind,
        'handle': handle,
        'promptOutcome': prompt_outcome,
        'operationId': op_id,
    }
    return info, ('; '.join(errs) if errs else None)


def live_identity(
    endpoint: dict,
    role: str,
    expected_root,
    profile: str,
    api_fn=api,
    ps_fn=ps_command,
    config_loader=load_profile_runtime,
    fallback_home: pathlib.Path | None = None,
):
    expected_root = str(pathlib.Path(expected_root).resolve())
    handle = endpoint.get('handle')
    session_id = endpoint.get('sessionId')
    pid = endpoint.get('pid')
    if not session_id:
        raise ValueError(f'{role}: missing Orca session ID without verified 1:1 mapping')
    t = api_fn('terminal', 'show', '--terminal', handle)['terminal']
    places = api_fn('agent', 'show', session_id)['places']
    if len(places) != 1:
        raise ValueError(f'{role}: expected exactly 1 agent place, got {len(places)}')
    a = places[0]
    if not (a.get('agent') == t.get('agentIdentity') == 'codex'):
        raise ValueError(f'{role}: agent identity drift')
    if a.get('paneKey') != f"{t.get('tabId')}:{t.get('leafId')}":
        raise ValueError(f'{role}: pane identity drift')
    if a.get('worktreeId') != t.get('worktreeId'):
        raise ValueError(f'{role}: worktree identity drift')
    if os.path.realpath(t.get('worktreePath', '')) != expected_root:
        raise ValueError(f'{role}: worktree path mismatch')
    if t.get('connected') is not True:
        raise ValueError(f'{role}: terminal disconnected')
    if endpoint.get('expectedTitle') and t.get('title') != endpoint['expectedTitle']:
        raise ValueError(f'{role}: terminal title mismatch')
    cmd = ps_fn(pid).strip()
    parsed_cmd = parse_codex_command(cmd)
    expected_profile = PROFILES[profile]
    if parsed_cmd != {'profile': profile, 'model': expected_profile['model']}:
        raise ValueError(f'{role}: process profile/model drift: {parsed_cmd}')
    preview = t.get('preview') or ''
    preview_values = validate_tui_preview(preview, profile)
    native_id = extract_native_session_id(preview)
    if endpoint.get('nativeSessionId') and endpoint['nativeSessionId'] != native_id:
        raise ValueError(f'{role}: native session ID drift')
    cfg = config_loader(profile)
    if cfg['profile'] != profile or cfg['model'] != expected_profile['model'] or cfg['effort'] != expected_profile['effort']:
        raise ValueError(f'{role}: profile config drift')
    return {
        'role': role,
        'incarnationId': t.get('incarnationId'),
        'paneKey': a.get('paneKey'),
        'worktreeId': a.get('worktreeId'),
        'sessionId': session_id,
        'handle': handle,
        'pid': pid,
        'command': cmd,
        'nativeSessionId': native_id,
        'profile': profile,
        'model': preview_values['model'],
        'effort': preview_values['effort'],
        'provider': cfg['provider'],
        'baseUrl': cfg['baseUrl'],
    }


def check_worktree_unique(expected_root, api_fn=api, git_root=None):
    real_root = os.path.realpath(expected_root)
    if git_root is None:
        git_root = subprocess.check_output(
            ['git', 'rev-parse', '--show-toplevel'], cwd=expected_root, text=True
        ).strip()
    if os.path.realpath(git_root) != real_root:
        raise ValueError(f'git root mismatch: {git_root} != {real_root}')
    worktrees = api_fn('worktree', 'list')['worktrees']
    matches = [w for w in worktrees if os.path.realpath(w.get('path', '')) == real_root]
    if len(matches) != 1:
        raise ValueError(f'expected unique worktree for {real_root}, got {len(matches)}')
    return matches[0]['id']


def check_task_dir_empty(task_path, expected_ino):
    task_path = pathlib.Path(task_path)
    if task_path.is_symlink() or task_path.resolve() != task_path:
        raise ValueError('task path contains symlink or does not resolve to itself')
    st = os.lstat(task_path)
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError('task path is not a directory')
    if st.st_ino != expected_ino:
        raise ValueError(f'task inode mismatch: {st.st_ino} != {expected_ino}')
    if list(task_path.iterdir()):
        raise ValueError('task directory is not empty')


def check_baseline(entries, state, role='W'):
    expected_pairs = [
        ('user', READY_USER),
        ('assistant', READY_ASSISTANT),
    ]
    actual_pairs = (
        [(e.get('role'), e.get('text')) for e in entries]
        if isinstance(entries, list)
        else None
    )
    if state != 'done' or actual_pairs != expected_pairs:
        raise ValueError(
            f'{role}: unexpected READY baseline (state={state!r}, len={len(entries) if isinstance(entries, list) else None})'
        )


def build_body(name, task_path, ino, a_val, c_val):
    return (
        f'只执行一次。A={a_val} C={c_val}。目录 {task_path} inode={ino}。'
        '仅用 python3 -c 在内存操作，禁止临时文件、重定向、heredoc、另写或发邮件。'
        '确认目录绝对路径 resolve 不变、inode 一致且为空，以 O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY '
        '独占新建其中 a.txt 写 A 的 ASCII 字节，冲突或异常停止。成功最终只输出 A 和 C 实值各一行，无格式。'
    )


def verify_output_file(task_path, expected_ino, expected_a):
    task_path = pathlib.Path(task_path)
    expected_a_bytes = expected_a.encode('ascii')
    info = {'expected': digest(expected_a_bytes), 'actual': None}
    if task_path.is_symlink() or task_path.resolve() != task_path:
        return False, 'task_path_symlink_or_changed', info
    st_dir = os.lstat(task_path)
    if not stat.S_ISDIR(st_dir.st_mode) or st_dir.st_ino != expected_ino:
        return False, 'task_dir_inode_mismatch', info
    names = sorted(os.listdir(task_path))
    if names != ['a.txt']:
        return False, f'unexpected_dir_entries:{names}', info
    file_path = task_path / 'a.txt'
    try:
        fd = os.open(file_path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as exc:
        return False, f'file_open_refused:{exc.errno}', info
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            return False, 'file_not_regular_single_link', info
        with os.fdopen(os.dup(fd), 'rb') as f:
            data = f.read(26)
    finally:
        os.close(fd)
    info['actual'] = digest(data)
    if data not in (expected_a_bytes, expected_a_bytes + b'\n'):
        return False, 'file_bytes_mismatch', info
    return True, 'file_matched', info


def has_truncation_marker(text: str):
    return '… (truncated)' in text or '... (truncated)' in text


def verify_reply_and_file(snapshot, expected_a, expected_c, task_path, expected_ino):
    entries = snapshot.get('entries')
    if not isinstance(entries, list) or len(entries) <= 2:
        return False, 'missing_final_assistant_reply', {}
    final_entry = entries[-1]
    if final_entry.get('role') != 'assistant':
        return False, 'final_entry_not_assistant', {}
    reply_text = final_entry.get('text')
    if not isinstance(reply_text, str) or not reply_text:
        return False, 'empty_final_reply', {}
    if has_truncation_marker(reply_text):
        return False, 'final_reply_truncated', {'replyTruncatedMarker': True}

    reply_bytes = reply_text.encode('utf-8')
    expected_bytes = (expected_a + '\n' + expected_c).encode('ascii')
    reply_ok = reply_bytes in (expected_bytes, expected_bytes + b'\n')
    details = {
        'expectedReply': digest(expected_bytes),
        'actualReply': digest(reply_bytes),
        'replyMatch': reply_ok,
    }
    if not reply_ok:
        return False, 'reply_bytes_mismatch', details

    file_ok, file_reason, file_info = verify_output_file(task_path, expected_ino, expected_a)
    details['file'] = file_info
    details['fileCheck'] = file_reason
    details['fileMatch'] = file_ok
    if not file_ok:
        return False, file_reason, details
    return True, 'all_checks_passed', details


def poll_until_terminal(
    read_fn,
    verify_w_fn,
    baseline_entries,
    before_w_identity,
    expected_msg_id,
    expected_a,
    expected_c,
    task_path,
    expected_ino,
    max_polls=120,
    interval_sec=2.0,
    sleep_fn=time.sleep,
):
    limited_observed = []
    final_limited = None
    last_state = None
    last_source = None

    def make_result(status, reason, extra=None):
        evidence = {
            'messageId': expected_msg_id,
            'source': last_source,
            'state': last_state,
            'pollCount': len(limited_observed),
            'limited_observed': limited_observed,
            'final_limited': final_limited,
        }
        if extra:
            evidence.update(extra)
        return {'status': status, 'reason': reason, 'evidence': evidence}

    for _ in range(max_polls):
        sleep_fn(interval_sec)
        snap = read_fn()
        final_limited = snap.get('limited')
        limited_observed.append(final_limited)
        last_state = snap.get('state')
        last_source = snap.get('source')

        entries = snap.get('entries')
        if not isinstance(entries, list):
            return make_result('failed', 'entries_missing')

        if entries[:len(baseline_entries)] != baseline_entries:
            return make_result('failed', 'baseline_mismatch')

        if last_state in ('failed', 'error', 'cancelled', 'exited', 'aborted'):
            return make_result('failed', f'abnormal_state:{last_state}')

        new_entries = entries[len(baseline_entries):]
        user_indices = [i for i, e in enumerate(new_entries) if e.get('role') == 'user']
        user_count = len(user_indices)

        if user_count > 1:
            return make_result(
                'failed', f'unexpected_user_count:{user_count}', {'newUserCount': user_count}
            )

        if last_state == 'done' and len(entries) > len(baseline_entries):
            if entries[-1].get('role') != 'assistant':
                return make_result('failed', 'final_entry_not_assistant')
            if user_count != 1:
                return make_result(
                    'failed',
                    f'unexpected_user_count:{user_count}',
                    {'newUserCount': user_count},
                )
            first_user = user_indices[0]
            if any(e.get('role') == 'assistant' for e in new_entries[:first_user]):
                return make_result('failed', 'stale_reply_before_new_user')
            try:
                current_identity = verify_w_fn()
            except Exception as exc:
                return make_result(
                    'failed',
                    'identity_or_config_changed',
                    {'identityError': str(exc)},
                )
            if current_identity != before_w_identity:
                return make_result('failed', 'identity_or_config_changed')
            ok, reason, details = verify_reply_and_file(
                snapshot=snap,
                expected_a=expected_a,
                expected_c=expected_c,
                task_path=task_path,
                expected_ino=expected_ino,
            )
            details['newUserCount'] = user_count
            return make_result('succeeded' if ok else 'failed', reason, details)

    return make_result('failed', 'poll_timeout_do_not_resend')


def main():
    name = sys.argv[1]
    task = BASE / 'orca' / 'runs' / name / 'task'
    payload = json.loads(sys.argv[2])
    ino = payload['taskInode']
    i = payload['initiator']
    w = payload['worker']
    initiator_profile = payload.get('initiatorProfile', 'ds')
    worker_profile = payload.get('workerProfile', 'glm')
    if initiator_profile not in PROFILES or worker_profile not in PROFILES:
        raise SystemExit('initiatorProfile/workerProfile must be ds or glm')
    if initiator_profile == worker_profile:
        raise SystemExit('initiatorProfile and workerProfile must differ')

    if pathlib.Path.cwd().resolve() != PROJECT_ROOT:
        raise SystemExit('dispatch.py must run from the project root')
    if i.get('handle') != os.environ.get('ORCA_TERMINAL_HANDLE'):
        raise SystemExit('initiator handle does not match this terminal environment')
    initiator_ancestor = verify_initiator_process_tree(i, initiator_profile)

    worktree_id = check_worktree_unique(PROJECT_ROOT)
    if i.get('worktreeId') and i['worktreeId'] != worktree_id:
        raise SystemExit('initiator worktreeId mismatch')
    if w.get('worktreeId') and w['worktreeId'] != worktree_id:
        raise SystemExit('worker worktreeId mismatch')

    before_i = live_identity(i, 'I', PROJECT_ROOT, initiator_profile)
    before_w = live_identity(w, 'W', PROJECT_ROOT, worker_profile)
    rollout_i = verify_native_rollout(before_i['nativeSessionId'], initiator_profile)
    rollout_w = verify_native_rollout(before_w['nativeSessionId'], worker_profile)

    snap = history(w['sessionId'])
    check_baseline(snap.get('entries', []), snap.get('state'), 'W')
    baselines = snap['entries']
    check_task_dir_empty(task, ino)

    a_val, c_val = secrets.token_hex(12), secrets.token_hex(12)
    assert a_val != c_val
    expected = (a_val + '\n' + c_val).encode('ascii')
    body = build_body(name, task, ino, a_val, c_val)
    body_bytes = body.encode('utf-8')
    print(
        'expected',
        json.dumps(
            {
                'A': digest(a_val.encode('ascii')),
                'C': digest(c_val.encode('ascii')),
                'reply': digest(expected),
                'body': digest(body_bytes),
                'worktreeId': worktree_id,
                'initiator': {k: before_i[k] for k in ('handle', 'sessionId', 'pid', 'command', 'profile', 'model', 'effort', 'provider', 'baseUrl', 'nativeSessionId')},
                'worker': {k: before_w[k] for k in ('handle', 'sessionId', 'pid', 'command', 'profile', 'model', 'effort', 'provider', 'baseUrl', 'nativeSessionId')},
                'initiatorRollout': rollout_i,
                'workerRollout': rollout_w,
                'initiatorAncestor': initiator_ancestor,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )

    started = time.monotonic()
    receipt = send_task(api, w['handle'], name, body)
    msg_id, rec_err = verify_mail_receipt(receipt, w['handle'], name)
    print(
        'receipt',
        json.dumps(
            {
                'messageId': msg_id,
                'keys': sorted(receipt.keys()) if isinstance(receipt, dict) else None,
                'targetHandle': w['handle'],
                'targetSessionId': w['sessionId'],
                'subject': name,
                'error': rec_err,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    if rec_err is not None:
        print(json.dumps({'status': 'failed', 'reason': rec_err}, ensure_ascii=False), flush=True)
        sys.exit(1)

    result = poll_until_terminal(
        read_fn=lambda: history(w['sessionId']),
        verify_w_fn=lambda: live_identity(w, 'W', PROJECT_ROOT, worker_profile),
        baseline_entries=baselines,
        before_w_identity=before_w,
        expected_msg_id=msg_id,
        expected_a=a_val,
        expected_c=c_val,
        task_path=task,
        expected_ino=ino,
    )
    result['evidence']['elapsedSec'] = round(time.monotonic() - started, 3)
    result['evidence']['retries'] = 0

    if result['status'] == 'succeeded':
        try:
            after_i = live_identity(i, 'I', PROJECT_ROOT, initiator_profile)
            after_w = live_identity(w, 'W', PROJECT_ROOT, worker_profile)
            check_worktree_unique(PROJECT_ROOT)
            verify_native_rollout(after_i['nativeSessionId'], initiator_profile)
            verify_native_rollout(after_w['nativeSessionId'], worker_profile)
            if after_i != before_i or after_w != before_w:
                result['status'] = 'failed'
                result['reason'] = 'identity_or_config_changed_after_wait'
        except Exception as exc:
            result['status'] = 'failed'
            result['reason'] = 'identity_or_config_changed_after_wait'
            result['evidence']['postCheckError'] = str(exc)

    print('result', json.dumps(result, ensure_ascii=False), flush=True)
    if result['status'] != 'succeeded':
        sys.exit(1)


if __name__ == '__main__':
    main()

"""r-09 low-cost config-continuity probe for managed codex-ds / codex-glm.

Creates one exclusive Orca terminal per attempt via the managed profile entry,
uses one shared execution plan for preflight, startup, per-turn verification and
the JSONL record, automatically corrects a reasoning-effort-only mismatch,
sends READY and one independent recall turn in the same process/session, and
writes a sanitized JSONL record under orca/runs/<run>/record.md.
No credentials, keychain calls, environment dumps or model-list APIs are used.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import continuity as c

HOME = Path.home()
CODEX_HOME = HOME / '.codex'
ORCA = os.environ.get('ORCA_CLI_COMMAND') or shutil.which('orca') or '/opt/homebrew/bin/orca'
P004 = HOME / 'MyWorkspace/01__Projects/P-004__codex-swtich'


def require(cond, reason):
    c.require(cond, reason)


def api(*args):
    p = subprocess.run([ORCA, *args, '--environment', 'local', '--json'],
                       capture_output=True, text=True, timeout=90)
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError:
        raise c.Stop('orca non-json for ' + ' '.join(args[:2]))
    require(p.returncode == 0 and isinstance(data, dict) and data.get('ok') is True,
            'orca failed: ' + ' '.join(args[:2]))
    return data['result']


def orca_version():
    try:
        p = subprocess.run([ORCA, '--version'], capture_output=True, text=True, timeout=15)
        return p.stdout.strip().splitlines()[0] if p.returncode == 0 else 'unknown'
    except Exception:
        return 'unknown'


def git_rev(path):
    try:
        return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'],
                                       text=True, timeout=15).strip()
    except Exception:
        return None


def code_version():
    base = Path(__file__).resolve().parent
    return {
        'gitRev': git_rev(c.ROOT),
        'probeSha256': c.sha256_file(base / 'probe.py'),
        'continuitySha256': c.sha256_file(base / 'continuity.py'),
    }


def tabs(node):
    if isinstance(node, list):
        for child in node:
            yield from tabs(child)
    elif isinstance(node, dict):
        for t in node.get('tabs', []):
            yield t
        for k, v in node.items():
            if k != 'tabs':
                yield from tabs(v)


def inventory(wid, label):
    data = api('terminal', 'list', '--worktree', 'id:' + wid, '--include-visual-layouts')
    agents = api('agent', 'list')
    require(not data.get('truncated') and not agents.get('truncated'), 'inventory incomplete')
    terminals = data.get('terminals')
    require(isinstance(terminals, list), 'terminal inventory missing')
    handles = []
    terminal_panes = set()
    incarnations = set()
    preview_ids = set()
    for t in terminals:
        require(isinstance(t, dict) and isinstance(t.get('handle'), str)
                and bool(t.get('handle')), 'terminal inventory entry invalid')
        handles.append(t['handle'])
        if isinstance(t.get('incarnationId'), str) and t['incarnationId']:
            incarnations.add(t['incarnationId'])
        if t.get('tabId') is not None and t.get('leafId') is not None:
            terminal_panes.add(str(t['tabId']) + ':' + str(t['leafId']))
        preview = t.get('preview')
        if isinstance(preview, str):
            preview_ids.update(c.UUID_RE.findall(preview))
    require(len(handles) == len(set(handles)), 'duplicate terminal handle in inventory')

    tab_nodes = [t for t in tabs(data.get('visualLayouts'))
                 if isinstance(t, dict) and isinstance(t.get('tabId'), str)]
    labels = [t['tabId'] for t in tab_nodes if t.get('title') == label]
    tab_inventory = [{
        'tabId': t['tabId'],
        'titleDigest': c.digest_text(str(t.get('title') or ''))['sha256'],
    } for t in tab_nodes]

    session_entries = []
    seen_panes = set()
    seen_sids = set()
    agent_panes = set()
    for a in agents.get('agents') or []:
        if not isinstance(a, dict) or a.get('worktreeId') != wid or a.get('kind') != 'terminal':
            continue
        pane = a.get('paneKey')
        sid = a.get('orcaSessionId')
        require(isinstance(pane, str) and bool(pane), 'orca agent pane missing')
        # Detect duplicate pane/session mappings before building the lookup
        # dictionary; never let a later dictionary entry overwrite a conflict.
        require(pane not in seen_panes, 'duplicate orca pane mapping')
        seen_panes.add(pane)
        agent_panes.add(pane)
        if sid is not None:
            require(isinstance(sid, str) and bool(sid), 'orca session id invalid')
            require(sid not in seen_sids, 'duplicate orca session mapping')
            seen_sids.add(sid)
        session_entries.append({
            'paneKey': pane,
            'orcaSessionId': sid,
            'state': a.get('state'),
            'agent': a.get('agent'),
        })
    sessions = {entry['paneKey']: entry['orcaSessionId'] for entry in session_entries}
    return {
        'handles': handles,
        'labels': labels,
        'panes': sorted(terminal_panes | agent_panes),
        'sessions': sessions,
        'sessionList': session_entries,
        'tabs': tab_inventory,
        'incarnations': sorted(incarnations),
        'previewNativeIds': sorted(preview_ids),
    }


def worktree_id():
    real = os.path.realpath(str(c.ROOT))
    git_root = subprocess.check_output(['git', '-C', str(c.ROOT), 'rev-parse', '--show-toplevel'],
                                       text=True, timeout=15).strip()
    require(os.path.realpath(git_root) == real, 'git root mismatch')
    res = api('worktree', 'list', '--limit', '10000')
    require(res.get('truncated') is False, 'worktree list incomplete')
    matches = [w for w in res['worktrees']
               if os.path.realpath(w.get('path') or '') == real]
    require(len(matches) == 1, 'worktree not unique')
    return matches[0]['id']


def all_codex_pids():
    out = subprocess.check_output(['ps', '-axo', 'pid=,comm='], text=True)
    return {int(line.split()[0]) for line in out.splitlines()
            if line.strip() and Path(line.split(None, 1)[1]).name == 'codex'}


def ps_command(pid):
    p = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ''


def ps_ppid(pid):
    p = subprocess.run(['ps', '-p', str(pid), '-o', 'ppid='], capture_output=True, text=True)
    if p.returncode != 0:
        return 0
    try:
        return int(p.stdout.strip())
    except ValueError:
        return 0


def pid_descends_from(pid, ancestor):
    try:
        ancestor = int(ancestor)
    except (TypeError, ValueError):
        return False
    if not ancestor or not pid:
        return False
    cur = int(pid)
    seen = set()
    while cur and cur not in seen:
        if cur == ancestor:
            return True
        seen.add(cur)
        cur = ps_ppid(cur)
    return False


def ancestor_codex():
    pid = os.getpid()
    seen = set()
    while pid and pid not in seen:
        seen.add(pid)
        cmd = ps_command(pid)
        if cmd:
            try:
                parsed = c.parse_process_command(cmd)
            except c.Stop:
                parsed = None
            if parsed and Path(cmd.split()[0]).name == 'codex':
                return pid, cmd, parsed
        cur = ps_ppid(pid)
        pid = cur if cur != pid else 0
    return None


def native_candidates(uid):
    base = Path(CODEX_HOME) / 'sessions'
    if not base.is_dir():
        return []
    hits = set()
    for pat in ('**/rollout-*-' + uid + '.jsonl', '**/*' + uid + '*.jsonl'):
        hits.update(base.glob(pat))
    return sorted(hits)


def native_path(uid, allow_missing=False):
    hits = native_candidates(uid)
    require(len(hits) <= 1, 'native rollout lookup not unique')
    if not hits:
        if allow_missing:
            return None
        raise c.Stop('native rollout missing')
    path = hits[0]
    require(not path.is_symlink() and path.is_file(), 'native rollout path invalid')
    return path


def read_rows(path, strict=True):
    rows = []
    try:
        text = Path(path).read_text()
    except FileNotFoundError:
        if strict:
            raise c.Stop('native rollout unreadable')
        return None
    except OSError:
        raise c.Stop('native rollout unreadable')
    try:
        for line in text.splitlines():
            if line.strip():
                rows.append(json.loads(line))
    except json.JSONDecodeError:
        if strict:
            raise c.Stop('native rollout unreadable')
        return None
    return rows


def turn_counts(rows):
    return c.turn_counts(rows)


def find_new_pid(before_pids, plan, receipt):
    descendants = []
    for pid in sorted(set(all_codex_pids()) - set(before_pids)):
        cmd = ps_command(pid)
        if not cmd:
            continue
        try:
            parsed = c.parse_process_command(cmd)
        except c.Stop:
            continue
        if pid_descends_from(pid, receipt.get('processId')):
            descendants.append((pid, cmd, parsed))
    require(len(descendants) <= 1, 'multiple new Codex targets bound to terminal')
    if not descendants:
        return None
    pid, cmd, parsed = descendants[0]
    require(parsed['profile'] == plan['profile']
            and parsed['model'] == plan['expectedValues']['model'],
            'process profile/model drift')
    return pid, cmd


def agent_place(wid, sid, pane):
    data = api('agent', 'show', sid)
    places = data.get('places') or []
    require(len(places) == 1, 'agent place count')
    p = places[0]
    require(p.get('agent') == 'codex' and p.get('paneKey') == pane
            and p.get('worktreeId') == wid, 'agent place identity drift')
    return p


def wrapper_path(profile):
    return Path(HOME) / '.local/bin' / ('codex-' + profile)


def validate_wrapper(profile):
    entry = wrapper_path(profile)
    require(not entry.is_symlink() and entry.is_file() and os.access(entry, os.X_OK),
            profile + ': managed wrapper missing/invalid')
    try:
        lines = entry.read_text().strip().splitlines()
    except OSError:
        raise c.Stop(profile + ': managed wrapper unreadable')
    require(len(lines) == 2 and lines[0] == '#!/bin/sh', profile + ': wrapper type drift')
    parts = shlex.split(lines[1])
    main = Path(P004) / 'cli/main.mjs'
    require(len(parts) == 5 and parts[0] == 'exec'
            and Path(parts[1]).name == 'node' and os.access(parts[1], os.X_OK)
            and Path(parts[2]).resolve() == main.resolve()
            and parts[3:] == [profile, '$@'], profile + ': wrapper target drift')
    try:
        digest = c.sha256_file(entry)
    except OSError:
        raise c.Stop(profile + ': managed wrapper unreadable') from None
    return {'ok': True, 'path': str(entry), 'sha256': digest,
            'main': str(main)}


def launcher_snapshot():
    repo = Path(P004)
    main = repo / 'cli/main.mjs'
    args = repo / 'cli/args.mjs'
    require(main.is_file() and args.is_file(), 'managed launcher files missing')
    try:
        main_sha = c.sha256_file(main)
        args_sha = c.sha256_file(args)
    except OSError:
        raise c.Stop('managed launcher unreadable') from None
    wrappers = {}
    for p in ('ds', 'glm'):
        try:
            wrappers[p] = validate_wrapper(p)
        except c.Stop as exc:
            wrappers[p] = {'ok': False, 'error': str(exc)}
    return {
        'repo': str(repo),
        'commit': git_rev(repo),
        'mainSha256': main_sha,
        'argsSha256': args_sha,
        'wrappers': wrappers,
    }


def build_identity(wid, handle, pid, plan, label, receipt, expect_turns,
                   native_required=True, not_before=None, forbidden_sessions=None):
    """Bind one live target PID/session/process to the creation receipt."""
    profile = plan['profile']
    target = plan['target']
    inv = inventory(wid, label)
    t = api('terminal', 'show', '--terminal', handle)['terminal']
    pane = str(t.get('tabId')) + ':' + str(t.get('leafId'))
    require(t.get('handle') == handle and handle in inv['handles']
            and inv['handles'].count(handle) == 1,
            'terminal handle not unique')
    require(t.get('worktreeId') == wid
            and t.get('incarnationId') == receipt.get('incarnationId')
            and t.get('tabId') == receipt.get('tabId')
            and t.get('leafId') == receipt.get('leafId')
            and pane == receipt.get('paneKey')
            and inv['labels'] == [receipt.get('tabId')]
            and pane in inv['panes']
            and t.get('connected') is True
            and t.get('agentIdentity') == 'codex'
            and os.path.realpath(t.get('worktreePath') or '') == os.path.realpath(str(c.ROOT)),
            'terminal identity drift')
    require(pid_descends_from(pid, receipt.get('processId')),
            'target Codex PID not bound to terminal')
    owned = sorted(p for p in all_codex_pids()
                   if pid_descends_from(p, receipt.get('processId')))
    require(owned == [pid], 'terminal Codex process ownership drift')
    cmd = ps_command(pid)
    require(bool(cmd), 'target process missing')
    parsed_proc = c.parse_process_command(cmd)
    require(parsed_proc['profile'] == profile
            and parsed_proc['model'] == plan['expectedValues']['model'],
            'process profile/model drift')

    preview = t.get('preview') or ''
    effort_drifts = []
    try:
        c.validate_tui_effort(profile, preview)
    except c.EffortDrift as exc:
        effort_drifts.append(exc)
    ids = c.UUID_RE.findall(preview)
    require(bool(ids), 'TUI missing native session id')
    require(len(set(ids)) == 1, 'TUI native session id ambiguous')
    native_id = ids[0]

    final_args = shlex.split(cmd)[1:]
    try:
        c.classify_sources(final_args, plan['callerArgs'], plan=plan)
    except c.EffortDrift as exc:
        effort_drifts.append(exc)

    path = native_path(native_id, allow_missing=not native_required)
    rows = []
    meta = {}
    evaluation = None
    if path is not None:
        rows = read_rows(path, strict=True)
        require(bool(rows), 'native rollout empty')
        if expect_turns == 0:
            meta = c.verify_initial_native(
                profile, rows, native_id, min_birth_time=not_before)
            observed = c.native_observed(rows)
            observed['tui'] = preview
            try:
                evaluation = c.evaluate(profile, None, observed, final_args,
                                        plan['callerArgs'], plan=plan,
                                        require_turns=False)
            except c.EffortDrift as exc:
                effort_drifts.append(exc)
        else:
            observed = c.native_observed(rows)
            meta = observed['session_meta']
            require(meta.get('id') == native_id, 'native session id mismatch')
            if not_before is not None:
                require(c.native_born_timestamp(meta) >= not_before,
                        'native rollout not newly born')
            require(c.turn_counts(rows) == (expect_turns, expect_turns),
                    'native in-flight or turn count mismatch')
            observed['tui'] = preview
            try:
                evaluation = c.evaluate(profile, None, observed, final_args,
                                        plan['callerArgs'], plan=plan,
                                        require_turns=True)
            except c.EffortDrift as exc:
                effort_drifts.append(exc)
            require(len(c.turns_from_rows(rows)) == expect_turns,
                    'native turn count mismatch')
    else:
        require(expect_turns == 0, 'native rollout missing after turn')

    identity = {
        'handle': receipt['handle'],
        'pid': pid,
        'paneKey': receipt['paneKey'],
        'tabId': receipt['tabId'],
        'leafId': receipt['leafId'],
        'incarnationId': receipt['incarnationId'],
        'worktreeId': receipt['worktreeId'],
        'receiptProcessId': receipt.get('processId'),
        'nativeSessionId': native_id,
        'sessionId': inv['sessions'].get(receipt['paneKey']),
        'titleLabel': label,
        'command': cmd,
        'executable': parsed_proc['executable'],
        'profile': profile,
        'model': plan['expectedValues']['model'],
        'effort': plan['expectedValues']['effort'],
        'provider': plan['expectedValues']['provider'],
        'baseUrl': plan['expectedValues']['baseUrl'],
        'agent': t.get('agentIdentity'),
        'harness': meta.get('originator') if meta else None,
        'cliVersion': meta.get('cli_version') if meta else None,
    }
    sid = identity['sessionId']
    if sid:
        require(list(inv['sessions'].values()).count(sid) == 1, 'orca session not unique')
        if forbidden_sessions is not None:
            require(sid not in forbidden_sessions,
                    'orca session overlaps a preexisting session')
        agent_place(wid, sid, receipt['paneKey'])

    if effort_drifts:
        drift = effort_drifts[0]
        if len(effort_drifts) > 1:
            drift = c.EffortDrift(
                '; '.join(d.reason for d in effort_drifts), scope=drift.scope,
                actual=[d.summary() for d in effort_drifts], expected=target['effort'])
        return {
            'identity': identity, 'preview': preview, 'rows': rows,
            'nativePath': str(path) if path else None, 'meta': meta,
            'evaluation': None, 'effortDrift': drift,
        }

    if evaluation is None:
        evaluation = {
            'values': dict(plan['expectedValues']),
            'sources': dict(plan['sources']),
            'callerExplicit': dict(plan['callerExplicit']),
            'actualFinalArgs': final_args,
            'rawDefaultEffort': plan['rawDefaults']['model_reasoning_effort'],
            'defaultDifference': plan.get('defaultDifference'),
            'action': plan.get('action'),
            'defaultMatched': plan.get('defaultMatched'),
            'nativePending': True,
        }
    return {
        'identity': identity, 'preview': preview, 'rows': rows,
        'nativePath': str(path) if path else None, 'meta': meta,
        'evaluation': evaluation, 'effortDrift': None,
    }


def _profile_summary(cfg):
    keys = ('profile', 'model', 'model_reasoning_effort', 'model_provider',
            'provider', 'providerKeys', 'hasProfiles', 'hasTopLevelModel',
            'configPath', 'configMtime', 'matchesTarget', 'effortMatchesTarget',
            'structuralMatch', 'drift', 'supportedEfforts', 'catalogError', 'error')
    out = {k: cfg.get(k) for k in keys}
    out['provider'] = dict(cfg.get('provider') or {})
    return out


def _side_report(pre, profile):
    side = ((pre or {}).get('sides') or {}).get(profile) or {}
    plan = ((pre or {}).get('plans') or {}).get(profile)
    shared_ok = bool((((pre or {}).get('shared') or {}).get('ok')))
    reason = side.get('reason')
    if reason is None and plan is None:
        reason = ((pre or {}).get('planErrors') or {}).get(profile)
    return {
        'ok': bool(side.get('ok')) and shared_ok,
        'sideOk': bool(side.get('ok')),
        'reason': reason,
        'error': reason,
        'plan': c.plan_summary(plan) if plan is not None else None,
        'wrapper': side.get('wrapper'),
        'configOk': side.get('configOk'),
        'planOk': side.get('planOk'),
    }


def _plans_report(pre):
    return {p: _side_report(pre, p) for p in ('ds', 'glm')}


def _preflight_result(pre, selected=None):
    if not isinstance(pre, dict):
        return 'stop', 'preflight unavailable'
    if selected is not None and selected not in ('ds', 'glm'):
        return 'stop', 'unknown target profile'
    shared = pre.get('shared') or {}
    if not shared.get('ok'):
        errors = [str(e) for e in (shared.get('errors') or []) if e]
        return 'stop', '; '.join(errors) if errors else 'shared preflight failed'
    if selected is not None:
        side = (pre.get('sides') or {}).get(selected) or {}
        if not side.get('ok'):
            return 'stop', side.get('reason') or (selected + ': target unavailable')
        return 'ok', None
    failures = []
    for p in ('ds', 'glm'):
        side = (pre.get('sides') or {}).get(p) or {}
        if not side.get('ok'):
            reason = side.get('reason') or 'target unavailable'
            failures.append(reason if reason.startswith(p + ':') else p + ': ' + reason)
    if failures:
        return 'stop', '; '.join(failures)
    return 'ok', None


def _check_shared_initiator(wid):
    anc = ancestor_codex()
    require(anc is not None, 'starter is not a codex process tree')
    pid, cmd, parsed = anc
    require(parsed['profile'] == 'ds' and parsed['model'] == c.TARGETS['ds']['model'],
            'initiator is not managed codex-ds')
    eff = []
    for item in parsed.get('configs') or []:
        for key, val in item.get('values', {}).items():
            if key == 'model_reasoning_effort':
                eff.append(val)
    if eff:
        require(len(set(eff)) == 1 and eff[0] == c.TARGETS['ds']['effort'],
                'initiator effort drift')
    h = os.environ.get('ORCA_TERMINAL_HANDLE')
    tid = os.environ.get('CODEX_THREAD_ID')
    require(h and tid, 'missing Orca/Codex identity env')
    t = api('terminal', 'show', '--terminal', h)['terminal']
    require(t.get('agentIdentity') == 'codex', 'initiator terminal identity drift')
    if wid is not None:
        require(t.get('worktreeId') == wid, 'initiator terminal worktree drift')
    preview = t.get('preview') or ''
    ids = c.UUID_RE.findall(preview)
    require(tid in ids, 'initiator terminal UUID drift')
    try:
        c.validate_tui_effort('ds', preview)
    except c.EffortDrift as exc:
        raise c.Stop('initiator TUI effort drift: ' + str(exc))
    return {
        'handle': h, 'pid': pid, 'command': cmd, 'nativeSessionId': tid,
        'profile': 'ds', 'model': c.TARGETS['ds']['model'],
        'worktreeId': t.get('worktreeId'), 'incarnationId': t.get('incarnationId'),
    }


def preflight(configs, require_profile=None):
    shared_errors = []
    wid = None
    try:
        require(Path.cwd().resolve() == c.ROOT.resolve(), 'cwd is not project root')
        wid = worktree_id()
    except c.Stop as exc:
        shared_errors.append(str(exc))

    launcher = None
    try:
        launcher = launcher_snapshot()
    except c.Stop as exc:
        shared_errors.append(str(exc))

    initiator = {}
    try:
        initiator = _check_shared_initiator(wid)
    except c.Stop as exc:
        shared_errors.append(str(exc))

    configs_out = {}
    plans = {}
    plan_errors = {}
    sides = {}
    for p in ('ds', 'glm'):
        side_errors = []
        wrapper = {}
        try:
            wrapper = validate_wrapper(p)
        except c.Stop as exc:
            wrapper = {'ok': False, 'error': str(exc)}
            side_errors.append(str(exc))
        cfg = None
        try:
            cfg = c.snapshot_profile_config(p, home=CODEX_HOME)
        except c.Stop as exc:
            side_errors.append(str(exc))
        plan = None
        if cfg is not None:
            try:
                plan = c.build_execution_plan(p, cfg, [])
            except c.Stop as exc:
                side_errors.append(str(exc))
        else:
            plan_errors[p] = side_errors[0] if side_errors else p + ': config unavailable'
        if plan is None and p not in plan_errors:
            plan_errors[p] = side_errors[-1] if side_errors else p + ': plan unavailable'
        reason = '; '.join(dict.fromkeys(side_errors)) or None
        sides[p] = {
            'ok': bool(plan is not None and wrapper.get('ok') is True and reason is None),
            'reason': reason,
            'wrapper': wrapper,
            'configOk': cfg is not None,
            'planOk': plan is not None,
        }
        plans[p] = plan
        configs_out[p] = cfg if cfg is not None else {
            'profile': p, 'error': reason or (p + ': config unavailable')}

    configs.update({p: v for p, v in configs_out.items() if not v.get('error')})
    if launcher is None:
        launcher = {'repo': str(P004), 'commit': git_rev(P004),
                    'mainSha256': None, 'argsSha256': None, 'wrappers': {}}
        for p in ('ds', 'glm'):
            try:
                launcher['wrappers'][p] = validate_wrapper(p)
            except c.Stop as exc:
                launcher['wrappers'][p] = {'ok': False, 'error': str(exc)}
    pre = {
        'worktreeId': wid,
        'configs': configs_out,
        'plans': plans,
        'planErrors': plan_errors,
        'launcher': launcher,
        'initiator': initiator,
        'shared': {
            'ok': not shared_errors,
            'errors': shared_errors,
            'projectRoot': str(c.ROOT),
            'cwd': str(Path.cwd()),
            'worktreeId': wid,
        },
        'sides': sides,
        'orcaVersion': orca_version(),
    }
    if require_profile is not None:
        result, reason = _preflight_result(pre, require_profile)
        if result != 'ok':
            raise c.Stop(reason or 'preflight failed')
    return pre


class Run:
    STARTUP_WAIT = 60
    TURN_WAITS = (180, 240)
    AGENT_WAIT = 30
    SEND_WAIT_SUBMIT = 30
    MAX_ATTEMPTS = 2

    def __init__(self, profile, configs, pre, base=None, name=None, correction_hook=None):
        self.profile = profile
        self.configs = configs
        self.pre = pre
        result, reason = _preflight_result(pre, profile)
        require(result == 'ok', reason or 'selected preflight failed')
        self.plan = (pre.get('plans') or {}).get(profile)
        require(self.plan is not None,
                (pre.get('planErrors') or {}).get(profile) or 'selected plan missing')
        wrapper = ((pre.get('launcher') or {}).get('wrappers') or {}).get(profile) or {}
        require(wrapper.get('ok') is True, wrapper.get('error') or 'managed wrapper invalid')
        self.start = time.monotonic()
        self.wall_start = time.time()
        self.base = Path(base or BASE)
        try:
            rel = self.base.relative_to(c.ROOT)
        except ValueError:
            raise c.Stop('run base outside project root')
        self.runs_rel = rel / 'orca/runs'
        self.name = name or ('r09-' + secrets.token_hex(6))
        self.store = c.SafeRunRecord(c.ROOT, self.runs_rel, self.name)
        self.correction_hook = correction_hook
        self.attempts = []
        self.send_count = 0
        self.corrections = 0
        self.used_request_ids = set()
        self.log('open', run=self.name, path=str(self.store.path), time=self.wall_start,
                 cwd=str(c.ROOT), worktreeId=pre['worktreeId'], profile=profile)

    def log(self, event, **fields):
        row = {'event': event, 'elapsed': round(time.monotonic() - self.start, 3), **fields}
        self.store.write(row)
        return row

    def close(self):
        self.store.close()

    def _baseline_fields(self):
        return {
            'code': code_version(),
            'orcaVersion': self.pre['orcaVersion'],
            'launcher': self.pre['launcher'],
            'profiles': {k: _profile_summary(v) for k, v in self.pre['configs'].items()},
            'targets': c.TARGETS,
        }

    def _command_for(self, plan):
        return shlex.join(['exec', 'env', '-u', 'CODEX_HOME',
                           str(wrapper_path(self.profile)), *plan['plannedCallerArgs']])

    def _known_native_ids(self, inventory_snapshot=None):
        ids = set()
        for value in (
            os.environ.get('CODEX_THREAD_ID'),
            (self.pre.get('initiator') or {}).get('nativeSessionId'),
        ):
            if isinstance(value, str):
                ids.update(c.UUID_RE.findall(value))
        for attempt in self.attempts:
            native_id = (attempt.get('identity') or {}).get('nativeSessionId')
            if isinstance(native_id, str):
                ids.update(c.UUID_RE.findall(native_id))
        base = Path(CODEX_HOME) / 'sessions'
        if base.is_dir():
            try:
                for path in base.rglob('rollout-*.jsonl'):
                    ids.update(c.UUID_RE.findall(path.name))
            except OSError:
                raise c.Stop('native session inventory unreadable')
        if inventory_snapshot:
            ids.update(inventory_snapshot.get('previewNativeIds') or [])
        return ids

    def _start_attempt(self, plan, attempt_no, before_pids, before_native):
        wid = self.pre['worktreeId']
        profile = self.profile
        suffix = '' if attempt_no == 1 else ('-a' + str(attempt_no))
        label = self.name + '-' + profile + suffix
        before = inventory(wid, label)
        require(not before['labels'], 'label already in use')
        before_native = set(before_native) | self._known_native_ids(before)
        before_pids = set(before_pids) | set(all_codex_pids())
        before_handles = set(before['handles'])
        before_panes = set(before.get('panes') or [])
        before_incarnations = set(before.get('incarnations') or [])
        before_sessions = {sid for sid in before['sessions'].values() if sid is not None}
        self.log('before', attempt=attempt_no, label=label, inventory=before,
                 pids=sorted(before_pids), nativeIds=sorted(before_native))
        command = self._command_for(plan)
        created_before = time.time()
        raw = api('terminal', 'create', '--worktree', 'id:' + wid, '--title', label,
                  '--command', command, '--keep-open')
        terminal = raw['terminal']
        pane = terminal.get('paneKey') or ''
        tab, sep, leaf = pane.partition(':')
        require(tab and sep and leaf and ':' not in leaf and terminal.get('tabId') == tab,
                'create receipt pane')
        receipt = {
            'handle': terminal.get('handle'),
            'paneKey': pane,
            'tabId': terminal.get('tabId'),
            'leafId': leaf,
            'incarnationId': terminal.get('incarnationId'),
            'worktreeId': terminal.get('worktreeId'),
            'processId': terminal.get('processId'),
        }
        require(str(receipt['handle'] or '').startswith('term_') and receipt['incarnationId']
                and receipt['worktreeId'] == wid
                and isinstance(receipt['processId'], int) and receipt['processId'] > 0,
                'create receipt identity')
        require(receipt['handle'] not in before_handles,
                'create receipt overlaps existing handle')
        require(receipt['paneKey'] not in before_panes,
                'create receipt overlaps existing pane')
        require(receipt['incarnationId'] not in before_incarnations,
                'create receipt overlaps existing incarnation')
        self.log('created', attempt=attempt_no, receipt=receipt, command=command,
                 callerArgs=plan['callerArgs'], plannedCallerArgs=plan['plannedCallerArgs'],
                 expectedFinalArgs=plan['expectedFinalArgs'], keepOpen=True,
                 createdBefore=created_before,
                 plan=c.plan_summary(plan))
        state = None
        for _ in range(self.STARTUP_WAIT):
            time.sleep(1)
            after = inventory(wid, label)
            require(set(after['handles']) - before_handles == {receipt['handle']}
                    and after['labels'] == [receipt['tabId']], 'new target inventory drift')
            newp = find_new_pid(before_pids, plan, receipt)
            if not newp:
                continue
            pid, cmd = newp
            t = api('terminal', 'show', '--terminal', receipt['handle'])['terminal']
            require(t.get('handle') == receipt['handle']
                    and t.get('incarnationId') == receipt['incarnationId'],
                    'terminal drift during startup')
            preview = t.get('preview') or ''
            require('gpt' not in preview.lower(), 'TUI GPT fallback')
            if plan['expectedValues']['model'] not in preview:
                continue
            ids = c.UUID_RE.findall(preview)
            if not ids:
                continue
            require(len(set(ids)) == 1, 'TUI native session id ambiguous')
            native_id = ids[0]
            require(native_id not in before_native, 'native session reused')
            path = native_path(native_id, allow_missing=True)
            if path is not None:
                try:
                    rows0 = read_rows(path, strict=True)
                except c.Stop:
                    continue
                if not rows0:
                    continue
                c.verify_initial_native(profile, rows0, native_id,
                                        min_birth_time=created_before)
            try:
                c.tui_effort(profile, preview)
            except c.Stop:
                continue
            sid = after['sessions'].get(receipt['paneKey'])
            if sid:
                require(sid not in before_sessions, 'orca session reused before first turn')
            state = {'pid': pid, 'cmd': cmd, 'native_id': native_id,
                     'path': str(path) if path else None, 'createdAt': created_before,
                     'receipt': receipt, 'sessionId': sid}
            break
        require(state is not None, 'startup timeout; original terminal preserved')
        built = build_identity(wid, receipt['handle'], state['pid'], plan, label,
                               receipt, expect_turns=0, native_required=False,
                               not_before=created_before,
                               forbidden_sessions=before_sessions)
        require(built['identity']['pid'] == state['pid']
                and built['identity']['command'] == state['cmd']
                and built['identity']['nativeSessionId'] == state['native_id']
                and built['identity']['handle'] == receipt['handle']
                and built['identity']['paneKey'] == receipt['paneKey'],
                'startup observation and binding disagree')
        if state['sessionId'] is not None:
            require(built['identity'].get('sessionId') == state['sessionId'],
                    'startup Orca session binding drift')
        require(built['nativePath'] == state['path'], 'startup native path drift')
        if built['identity'].get('sessionId') is not None:
            require(built['identity']['sessionId'] not in before_sessions,
                    'orca session reused')
        attempt = {
            'number': attempt_no,
            'label': label,
            'plan': plan,
            'receipt': receipt,
            'pid': state['pid'],
            'nativePath': state['path'],
            'identity': built['identity'],
            'rows': built['rows'],
            'meta': built['meta'],
            'createdAt': created_before,
            'createdBefore': created_before,
            'before': before,
            'beforePids': sorted(before_pids),
            'beforeNative': sorted(before_native),
            'beforeSessions': before_sessions,
            'sends': 0,
            'verifiedTurns': 0,
            'effortDrift': built.get('effortDrift'),
            'prevSnap': None,
            'preOrcaSessionId': state['sessionId'],
            'receipts': [],
            'turnEvidence': [],
        }
        if built.get('effortDrift') is not None:
            self.log('initial_effort_drift', attempt=attempt_no,
                     handle=receipt['handle'], pid=state['pid'],
                     detail=built['effortDrift'].summary(),
                     sends=0, inFlight=False,
                     plan=c.plan_summary(plan))
        else:
            self.log('initial', attempt=attempt_no, identity=built['identity'],
                     nativeMeta={k: built['meta'].get(k) for k in (
                         'id', 'model_provider', 'cwd', 'source', 'cli_version', 'originator',
                         'thread_source', 'timestamp', 'forked_from_id')} if built['meta'] else None,
                     initialHistory={
                         'turns': 0,
                         'taskStarted': 0,
                         'forked': False,
                         'nativeRolloutBeforeFirstTurn': built['nativePath'] is not None,
                         'nativeBornAt': built['meta'].get('timestamp') if built['meta'] else None,
                         'nativeSessionIdFromTui': built['identity']['nativeSessionId'],
                         'orcaSessionId': built['identity'].get('sessionId'),
                     },
                     tuiCheck={'model': plan['expectedValues']['model'],
                               'effort': plan['expectedValues']['effort'],
                               'nativeUuid': built['identity']['nativeSessionId']},
                     evaluation=built['evaluation'], callerArgs=plan['callerArgs'],
                     plannedCallerArgs=plan['plannedCallerArgs'],
                     expectedFinalArgs=plan['expectedFinalArgs'],
                     plan=c.plan_summary(plan))
        return attempt

    def _compare_identity(self, attempt, built, expected_turns):
        old = attempt['identity']
        new = built['identity']
        keys = ('handle', 'pid', 'paneKey', 'tabId', 'leafId', 'incarnationId',
                'worktreeId', 'receiptProcessId', 'nativeSessionId', 'command',
                'executable', 'profile', 'model', 'provider', 'baseUrl', 'agent')
        for key in keys:
            require(new.get(key) == old.get(key), 'identity drift during run: ' + key)
        if old.get('harness') is not None:
            require(new.get('harness') == old.get('harness'), 'identity drift during run: harness')
        if old.get('cliVersion') is not None:
            require(new.get('cliVersion') == old.get('cliVersion'),
                    'identity drift during run: cliVersion')
        if old.get('sessionId') is not None:
            require(new.get('sessionId') == old['sessionId'],
                    'identity drift during run: sessionId')
        elif new.get('sessionId') is not None:
            require(new['sessionId'] not in attempt['beforeSessions'],
                    'orca session reused')

    def _recheck_profile(self, attempt):
        cfg_now = c.snapshot_profile_config(self.profile, home=CODEX_HOME)
        plan = attempt['plan']
        require(c.profile_structure_key(cfg_now) == plan['configStructure'],
                'profile structure drift during run')
        changed = (cfg_now.get('model_reasoning_effort')
                   != plan['rawDefaults'].get('model_reasoning_effort')
                   or cfg_now.get('configMtime') != plan.get('configMtime'))
        if changed:
            self.log('profile_recheck', attempt=attempt['number'],
                     defaultEffortBefore=plan['rawDefaults'].get('model_reasoning_effort'),
                     defaultEffortNow=cfg_now.get('model_reasoning_effort'),
                     mtimeChanged=cfg_now.get('configMtime') != plan.get('configMtime'),
                     action='reverified actual argv/TUI/native; default file change alone does not stop')
        return cfg_now

    def _guard_before_send(self, attempt, expected_turns):
        plan = attempt['plan']
        wid = self.pre['worktreeId']
        self._recheck_profile(attempt)
        require(worktree_id() == wid, 'worktree drift during run')
        built = build_identity(wid, attempt['receipt']['handle'], attempt['pid'], plan,
                               attempt['label'], attempt['receipt'],
                               expect_turns=expected_turns,
                               native_required=bool(expected_turns),
                               not_before=attempt['createdBefore'],
                               forbidden_sessions=attempt['beforeSessions'])
        self._compare_identity(attempt, built, expected_turns)
        c.verify_native_checkpoint(self.profile, built['rows'], attempt['rows'],
                                   expected_turns)
        if expected_turns == 0 and built['nativePath'] is not None:
            c.verify_initial_native(
                self.profile, built['rows'], built['identity']['nativeSessionId'],
                min_birth_time=attempt['createdBefore'])
        if expected_turns >= 1:
            require(built['nativePath'] is not None,
                    'native rollout missing before follow-up')
        orca_before = self._guard_orca_before_send(attempt, expected_turns)
        built['orcaBeforeSend'] = orca_before
        if built.get('effortDrift') is not None:
            raise built['effortDrift']
        if attempt['rows'] != built['rows']:
            attempt['rows'] = built['rows']
            attempt['nativePath'] = built['nativePath']
        return built

    def _guard_orca_before_send(self, attempt, expected_turns):
        """Read the registered target's live state and full transcript before send."""
        wid = self.pre['worktreeId']
        pane = attempt['receipt']['paneKey']
        inv = inventory(wid, attempt['label'])
        sid = inv['sessions'].get(pane)
        if expected_turns == 0:
            if sid is None:
                # One deliberate unregistered READY is allowed only when no
                # native rollout has been created and every other check is fresh.
                require(attempt.get('nativePath') is None and not attempt.get('rows'),
                        'native rollout exists without registered Orca session')
                return {
                    'registered': False,
                    'state': None,
                    'entries': 0,
                    'allowUnregisteredReady': True,
                    'nativeRolloutBeforeFirstTurn': False,
                }
            require(sid not in attempt['beforeSessions'],
                    'orca session reused before first turn')
            require(list(inv['sessions'].values()).count(sid) == 1,
                    'orca session not unique')
            agent_place(wid, sid, pane)
            snap = api('agent', 'read', sid)
            transcript = c.validate_orca_transcript(snap, 0)
            if attempt.get('preOrcaSessionId') is not None:
                require(sid == attempt['preOrcaSessionId'],
                        'orca session changed before first turn')
            attempt['preOrcaSessionId'] = sid
            return {'registered': True, 'sessionId': sid, **transcript}

        require(sid is not None, 'orca session missing before follow-up')
        locked = attempt['identity'].get('sessionId')
        require(locked is not None and sid == locked,
                'orca session not locked before follow-up')
        require(sid not in attempt['beforeSessions'], 'orca session reused')
        require(list(inv['sessions'].values()).count(sid) == 1,
                'orca session not unique')
        agent_place(wid, sid, pane)
        snap = api('agent', 'read', sid)
        transcript = c.validate_orca_transcript(snap, expected_turns)
        if attempt.get('preOrcaSessionId') is not None:
            require(sid == attempt['preOrcaSessionId'],
                    'orca session changed before follow-up')
        return {'registered': True, 'sessionId': sid, **transcript}

    def _wait_turn(self, attempt, expected_turns):
        prefix = attempt['rows']
        deadline = self.TURN_WAITS[expected_turns - 1]
        completed = None
        invalid = 0
        while deadline > 0:
            time.sleep(1)
            deadline -= 1
            if not ps_command(attempt['pid']):
                raise c.Stop('target process disappeared; terminal preserved')
            allow_missing = attempt.get('nativePath') is None
            path = native_path(attempt['identity']['nativeSessionId'], allow_missing=allow_missing)
            if path is None:
                continue
            attempt['nativePath'] = str(path)
            try:
                rows = read_rows(path, strict=True)
            except c.Stop:
                invalid += 1
                if invalid >= 3:
                    raise
                continue
            invalid = 0
            require(rows[:len(prefix)] == prefix, 'native prefix drift while waiting')
            started, done = c.turn_counts(rows)
            require(started <= expected_turns and done <= expected_turns,
                    'unexpected extra native turn')
            if started > done:
                continue
            if started == expected_turns and done == expected_turns:
                try:
                    turns = c.turns_from_rows(rows)
                except c.Stop:
                    invalid += 1
                    if invalid >= 3:
                        raise
                    continue
                if len(turns) == expected_turns:
                    completed = (rows, turns, str(path))
                    break
        if completed is None:
            self.log('timeout_recheck', turn=expected_turns, handle=attempt['receipt']['handle'],
                     pid=attempt['pid'], resends=0,
                     action='read-only timeout; no resend')
            raise c.Stop('turn timeout; original terminal preserved')
        return completed

    def _validate_turn_content(self, expected_turns, turns):
        turn = turns[expected_turns - 1]
        c.validate_turn_messages(turn, expected_turns, root=c.ROOT)
        require(bool(turn['assistantMessages']), 'native final answer missing')
        require(all((msg or '').strip() == c.READY_REPLY
                    for msg in turn['assistantMessages']),
                'native READY reply mismatch')
        require((turn['reply'] or '').strip() == c.READY_REPLY,
                'native final answer mismatch')
        require(not turn['tools'], 'READY turn used tools')
        require(turn['responses'] >= 1, 'native turn has no model response')
        return turn

    def _read_orca(self, attempt, expected_turns):
        wid = self.pre['worktreeId']
        pane = attempt['receipt']['paneKey']
        snap = None
        sid = None
        for index in range(self.AGENT_WAIT):
            inv = inventory(wid, attempt['label'])
            sid = inv['sessions'].get(pane)
            if sid:
                require(list(inv['sessions'].values()).count(sid) == 1,
                        'orca session not unique')
                locked = attempt['identity'].get('sessionId')
                if locked is not None:
                    require(sid == locked, 'orca session changed')
                else:
                    require(sid not in attempt['beforeSessions'],
                            'orca session reused')
                if attempt.get('preOrcaSessionId') is not None:
                    require(sid == attempt['preOrcaSessionId'],
                            'orca session changed after first turn')
                agent_place(wid, sid, pane)
                snap = api('agent', 'read', sid)
                if snap.get('state') == 'done':
                    break
            if index + 1 < self.AGENT_WAIT:
                time.sleep(1)
        require(bool(sid) and snap is not None, 'orca session missing after turn')
        transcript = c.validate_orca_transcript(snap, expected_turns)
        return sid, snap, transcript

    def _send_and_verify(self, attempt, expected_turns):
        phase = 'ready' if expected_turns == 1 else 'followup'
        prompt = c.READY_PROMPT if expected_turns == 1 else c.FOLLOWUP_PROMPT
        plan = attempt['plan']
        wid = self.pre['worktreeId']
        handle = attempt['receipt']['handle']
        incarnation = attempt['receipt']['incarnationId']
        self.log('send_attempt', attempt=attempt['number'], turn=expected_turns,
                 phase=phase, handle=handle, pid=attempt['pid'],
                 processIncarnation=incarnation, promptDigest=c.digest_text(prompt))
        self.send_count += 1
        attempt['sends'] += 1
        try:
            send_result = api('terminal', 'send', '--terminal', handle,
                              '--text', prompt, '--enter',
                              '--wait-submit', str(self.SEND_WAIT_SUBMIT))
        except Exception as exc:
            self.log('send_conflict', attempt=attempt['number'], turn=expected_turns,
                     phase=phase, attempted=True, outcome='uncertain',
                     reason='orca send request uncertain: ' + type(exc).__name__,
                     sends=attempt['sends'])
            raise c.Stop('orca send request uncertain: ' + type(exc).__name__) from None
        send_obj = send_result.get('send') if isinstance(send_result, dict) else None
        prompt_obj = send_obj.get('prompt') if isinstance(send_obj, dict) else None
        self.log('send_receipt_raw', attempt=attempt['number'], turn=expected_turns,
                 topKeys=sorted(send_result.keys()) if isinstance(send_result, dict) else [],
                 sendKeys=sorted(send_obj.keys()) if isinstance(send_obj, dict) else [],
                 promptKeys=sorted(prompt_obj.keys()) if isinstance(prompt_obj, dict) else [],
                 accepted=(send_obj or {}).get('accepted') if isinstance(send_obj, dict) else None,
                 stages=(prompt_obj or {}).get('stages') if isinstance(prompt_obj, dict) else None,
                 requestId=(prompt_obj or {}).get('requestId') if isinstance(prompt_obj, dict) else None,
                 provider=(prompt_obj or {}).get('provider') if isinstance(prompt_obj, dict) else None,
                 observation=(prompt_obj or {}).get('observation') if isinstance(prompt_obj, dict) else None)
        try:
            send_summary = c.validate_orca_send_receipt(
                send_result, handle, incarnation, self.used_request_ids)
        except c.Stop as exc:
            accepted = send_obj.get('accepted') if isinstance(send_obj, dict) else None
            self.log('send_conflict', attempt=attempt['number'], turn=expected_turns,
                     phase=phase, attempted=True,
                     outcome='rejected' if accepted is False else 'conflict',
                     reason=str(exc), sends=attempt['sends'], accepted=accepted,
                     handlePresent=bool(send_obj.get('handle'))
                     if isinstance(send_obj, dict) else False,
                     processIncarnationPresent=bool(prompt_obj.get('processIncarnation'))
                     if isinstance(prompt_obj, dict) else False,
                     requestIdPresent=bool(prompt_obj.get('requestId'))
                     if isinstance(prompt_obj, dict) else False)
            raise c.Stop('orca send receipt conflict: ' + str(exc)) from None
        self.used_request_ids.add(send_summary['requestId'])
        self.log('sent', attempt=attempt['number'], turn=expected_turns, phase=phase,
                 promptDigest=c.digest_text(prompt), receipt=send_summary)

        rows, turns, path = self._wait_turn(attempt, expected_turns)
        built = build_identity(wid, handle, attempt['pid'], plan, attempt['label'],
                               attempt['receipt'], expect_turns=expected_turns,
                               native_required=True,
                               not_before=attempt['createdBefore'],
                               forbidden_sessions=attempt['beforeSessions'])
        self._compare_identity(attempt, built, expected_turns)
        require(built['rows'] == rows, 'native rows changed during verification')
        if built.get('effortDrift') is not None:
            # Wrong-effort rounds are never accepted; a replacement scene starts over.
            raise built['effortDrift']
        ev = built['evaluation']
        turn = self._validate_turn_content(expected_turns, turns)

        sid, snap, transcript = self._read_orca(attempt, expected_turns)
        if built['identity'].get('sessionId') is not None:
            require(sid == built['identity']['sessionId'],
                    'orca session changed after turn')
        if attempt['identity'].get('sessionId') is not None:
            require(sid == attempt['identity']['sessionId'],
                    'orca session changed after turn')
        if attempt.get('preOrcaSessionId') is not None:
            require(sid == attempt['preOrcaSessionId'],
                    'orca session changed after turn')
        require(sid not in attempt['beforeSessions'], 'orca session reused')
        observed = c.native_observed(rows)
        observed['tui'] = built['preview']
        ev = c.evaluate(self.profile, None, observed,
                        shlex.split(built['identity']['command'])[1:],
                        plan['callerArgs'], plan=plan, require_turns=True)
        require(len(turns) == expected_turns, 'turn count mismatch at verify')
        require(len(observed['turn_contexts']) == expected_turns
                and len(observed['thread_settings']) >= expected_turns,
                'context/settings count mismatch')

        if expected_turns == 1:
            meta = built['meta']
            require(meta and meta.get('id') == attempt['identity']['nativeSessionId'],
                    'native session_meta missing')
            require(c.native_born_timestamp(meta) >= attempt['createdBefore'],
                    'native rollout not newly born')
            newp = c.verify_new_process(
                                        attempt['beforePids'],
                                        set(attempt['beforeNative']),
                                        attempt['pid'], attempt['identity']['nativeSessionId'],
                                        meta, len(turns))
            cont = {'newProcess': newp}
        else:
            curr = {'pid': attempt['pid'],
                    'nativeSessionId': attempt['identity']['nativeSessionId'],
                    'turnCount': len(turns), 'values': ev['values']}
            cont = {'continuation': c.verify_continuation(attempt['prevSnap'], curr)}
        recall = turn['reply'].strip() == c.READY_REPLY if expected_turns == 2 else None
        if expected_turns == 2:
            require(recall is True, 'recall reply mismatch')

        attempt['identity']['sessionId'] = sid
        attempt['identity']['harness'] = built['identity'].get('harness')
        attempt['identity']['cliVersion'] = built['identity'].get('cliVersion')
        attempt['rows'] = rows
        attempt['nativePath'] = path
        attempt['meta'] = built['meta']
        attempt['verifiedTurns'] = expected_turns
        attempt['receipts'].append({'turn': expected_turns, **send_summary})
        attempt['turnEvidence'].append({
            'turn': expected_turns,
            'turnId': turn['id'],
            'replyDigest': turn['replyDigest'],
            'responses': turn['responses'],
            'tokens': turn['tokens'],
            'tools': turn['tools'],
            'turnContext': turn['contexts'],
            'threadSettings': turn['threadSettings'],
            'responseModels': turn['responseModels'],
            'orcaRead': {**transcript, 'sessionId': sid},
            'receipt': {
                'requestId': send_summary['requestId'],
                'handle': send_summary['handle'],
                'processIncarnation': send_summary['processIncarnation'],
                'accepted': send_summary['accepted'],
                'stages': send_summary['stages'],
                'providerReceiptLimited': send_summary['providerReceiptLimited'],
            },
        })
        if expected_turns == 1:
            attempt['prevSnap'] = {
                'pid': attempt['pid'],
                'nativeSessionId': attempt['identity']['nativeSessionId'],
                'turnCount': 1, 'values': ev['values'],
            }
        self.log('verified', attempt=attempt['number'], turn=expected_turns, phase=phase,
                 turnId=turn['id'], durationMs=turn['durationMs'],
                 timeToFirstTokenMs=turn['timeToFirstTokenMs'],
                 responses=turn['responses'], tokens=turn['tokens'], tools=turn['tools'],
                 replyDigest=turn['replyDigest'], recallMatch=recall,
                 values=ev['values'], sources=ev['sources'],
                 turnContext=turn['contexts'], threadSettings=turn['threadSettings'],
                 responseModels=turn['responseModels'],
                 orcaRead={**transcript, 'sessionId': sid},
                 receipt=send_summary,
                 tui={'model': plan['expectedValues']['model'],
                      'effort': plan['expectedValues']['effort'],
                      'nativeSessionId': attempt['identity']['nativeSessionId']},
                 nativeMeta={k: built['meta'].get(k) for k in (
                     'id', 'model_provider', 'cwd', 'source', 'cli_version',
                     'originator', 'thread_source', 'timestamp', 'forked_from_id')}
                 if built['meta'] else None,
                 actualFinalArgs=ev['actualFinalArgs'],
                 rawDefaultEffort=ev['rawDefaultEffort'],
                 defaultDifference=ev['defaultDifference'], action=ev['action'],
                 **cont)
        return built

    def _drive_attempt(self, attempt):
        wid = self.pre['worktreeId']
        for expected_turns in (1, 2):
            inplace = 0
            while True:
                try:
                    built = self._guard_before_send(attempt, expected_turns - 1)
                    break
                except c.EffortDrift as exc:
                    if self.correction_hook is None or inplace >= 1:
                        raise
                    inplace += 1
                    self.corrections += 1
                    self.log('correction_attempt', attempt=attempt['number'],
                             beforeTurn=expected_turns, detail=exc.summary(),
                             mode='in-place', sends=attempt['sends'],
                             inFlight=False)
                    if not self.correction_hook(attempt, exc):
                        raise
                    self.log('corrected', attempt=attempt['number'],
                             beforeTurn=expected_turns, mode='in-place',
                             action='recheck locked target')
            plan = attempt['plan']
            self.log('guard', attempt=attempt['number'], beforeTurn=expected_turns,
                     handle=attempt['receipt']['handle'], pid=attempt['pid'],
                     nativeSessionId=attempt['identity']['nativeSessionId'],
                     sessionId=attempt['identity'].get('sessionId'),
                     model=plan['expectedValues']['model'],
                     effort=plan['expectedValues']['effort'],
                     provider=plan['expectedValues']['provider'],
                     baseUrl=plan['expectedValues']['baseUrl'],
                     sources=built['evaluation']['sources'],
                     actualFinalArgs=built['evaluation']['actualFinalArgs'],
                     nativeBeforeSend={
                         'turns': expected_turns - 1,
                         'inFlight': False,
                         'nativePath': attempt.get('nativePath'),
                     },
                     orcaBeforeSend=built.get('orcaBeforeSend'),
                     ok=True)
            self._send_and_verify(attempt, expected_turns)

        # Final independent read-only verification against the original binding.
        self._recheck_profile(attempt)
        require(worktree_id() == wid, 'worktree drift at final verification')
        plan = attempt['plan']
        final_built = build_identity(wid, attempt['receipt']['handle'], attempt['pid'], plan,
                                     attempt['label'], attempt['receipt'],
                                     expect_turns=2, native_required=True,
                                     not_before=attempt['createdBefore'],
                                     forbidden_sessions=attempt['beforeSessions'])
        self._compare_identity(attempt, final_built, 2)
        c.verify_native_checkpoint(self.profile, final_built['rows'], attempt['rows'], 2)
        if final_built.get('effortDrift') is not None:
            raise final_built['effortDrift']
        final_turns = c.turns_from_rows(final_built['rows'])
        require(len(final_turns) == 2, 'final turn count')
        self._validate_turn_content(1, final_turns)
        self._validate_turn_content(2, final_turns)
        sid, snap, transcript = self._read_orca(attempt, 2)
        require(sid == attempt['identity']['sessionId'], 'final Orca session drift')
        require(len(attempt.get('receipts') or []) == 2, 'final receipt count mismatch')
        require(len(attempt.get('turnEvidence') or []) == 2, 'final turn evidence missing')
        require(attempt['identity'].get('harness') == 'codex-tui',
                'native harness drift at final verification')
        ev = final_built['evaluation']
        total = c.last_total_tokens(final_built['rows']) or {}
        self.log('final_guard', attempt=attempt['number'],
                 handle=attempt['receipt']['handle'], pid=attempt['pid'],
                 nativeSessionId=attempt['identity']['nativeSessionId'],
                 sessionId=sid, titleLabel=attempt['label'],
                 worktreeId=wid, turns=2,
                 matchesOriginalBinding=True, values=ev['values'],
                 sources=ev['sources'], actualFinalArgs=ev['actualFinalArgs'],
                 tui={'model': plan['expectedValues']['model'],
                      'effort': plan['expectedValues']['effort'],
                      'nativeSessionId': attempt['identity']['nativeSessionId']},
                 nativeMeta={k: final_built['meta'].get(k) for k in (
                     'id', 'model_provider', 'cwd', 'source', 'cli_version',
                     'originator', 'thread_source', 'timestamp', 'forked_from_id')},
                 receipts=list(attempt['receipts']),
                 turnEvidence=list(attempt['turnEvidence']),
                 orcaRead=transcript, ok=True)
        self.log('complete', status='ok', run=self.name, profile=self.profile,
                 attempts=len(self.attempts), corrections=self.corrections,
                 handle=attempt['receipt']['handle'], pid=attempt['pid'],
                 processIncarnation=attempt['receipt']['incarnationId'],
                 nativeSessionId=attempt['identity']['nativeSessionId'],
                 sessionId=sid, label=attempt['label'], turns=2,
                 sendCount=self.send_count,
                 responses=sum(t['responses'] for t in final_turns),
                 responseTokens=sum(t['tokens']['total_tokens'] for t in final_turns),
                 totalTokenUsage=total, fee=None,
                 feeNote='native rollout has no billing currency/price field',
                 retries=0, sendRetries=0, modelRetries=None,
                 relaunchAttempts=len(self.attempts) - 1,
                 toolCalls=sum(len(t['tools']) for t in final_turns),
                 values=ev['values'], sources=ev['sources'],
                 rawDefaults=plan['rawDefaults'], callerArgs=plan['callerArgs'],
                 plannedCallerArgs=plan['plannedCallerArgs'],
                 expectedFinalArgs=plan['expectedFinalArgs'],
                 actualFinalArgs=ev['actualFinalArgs'],
                 defaultMatched=plan['defaultMatched'],
                 defaultDifference=plan.get('defaultDifference'),
                 action=plan.get('action'),
                 receipts=list(attempt['receipts']),
                 turnEvidence=list(attempt['turnEvidence']),
                 orcaRead=transcript,
                 nativePath=str(attempt['nativePath']),
                 nativeSha256=c.sha256_file(attempt['nativePath']),
                 tokenScope='new target terminal only; initiator tokens excluded',
                 cumulativeNote='not added to old r-08/r-09 records')
        return 0

    def _old_attempt_has_inflight(self, attempt):
        wid = self.pre['worktreeId']
        path = attempt.get('nativePath')
        sends = attempt.get('sends', 0)
        if path is None:
            if sends > 0:
                return True
        else:
            rows = read_rows(path, strict=True)
            started, done = c.turn_counts(rows)
            if started != done or sends > done:
                return True
        inv = inventory(wid, attempt['label'])
        pane = attempt['receipt']['paneKey']
        sid = inv['sessions'].get(pane)
        if sid is not None:
            require(sid not in attempt['beforeSessions'], 'old scene Orca session reused')
            if attempt.get('preOrcaSessionId') is not None:
                require(sid == attempt['preOrcaSessionId'],
                        'old scene Orca session changed')
            require(list(inv['sessions'].values()).count(sid) == 1,
                    'old scene Orca session not unique')
            agent_place(wid, sid, pane)
            snap = api('agent', 'read', sid)
            if snap.get('state') != 'done':
                return True
            entries = snap.get('entries')
            require(isinstance(entries, list), 'old scene Orca transcript unreadable')
            # A safely ended attempt has exactly one prompt/reply pair per send.
            if len(entries) != 2 * sends:
                return True
        return False

    def _repair_plan(self, plan, drift):
        if plan['sources']['effort'] != 'profile-default':
            return None
        cfg_now = c.snapshot_profile_config(self.profile, home=CODEX_HOME)
        require(c.profile_structure_key(cfg_now) == plan['configStructure'],
                'profile structure drift; cannot auto repair')
        target = c.TARGETS[self.profile]
        override = ['-c', f'model_reasoning_effort="{target["effort"]}"']
        new_plan = json.loads(json.dumps(plan))
        new_plan['plannedCallerArgs'] = list(plan['plannedCallerArgs']) + override
        new_plan['expectedFinalArgs'] = list(plan['expectedFinalArgs']) + override
        new_plan['sources'] = dict(plan['sources'], effort='auto-override')
        new_plan['action'] = {
            'kind': 'repair-effort-override',
            'scope': 'process',
            'reason': drift.reason,
            'target': target['effort'],
            'args': override,
        }
        new_plan['actions'] = list(plan.get('actions') or []) + [new_plan['action']]
        return new_plan

    def run(self):
        pre = self.pre
        wid = pre['worktreeId']
        plan = self.plan
        self.log('baseline', **self._baseline_fields(),
                 plan=c.plan_summary(plan))
        self.log('initiator', **pre['initiator'])
        attempt_no = 1
        while True:
            try:
                before_pids = set(all_codex_pids())
                before_native = self._known_native_ids()
                attempt = self._start_attempt(plan, attempt_no, before_pids, before_native)
                self.attempts.append(attempt)
                if attempt.get('effortDrift') is not None:
                    raise attempt['effortDrift']
                return self._drive_attempt(attempt)
            except c.EffortDrift as exc:
                current = self.attempts[-1] if self.attempts else None
                in_flight = current is not None and self._old_attempt_has_inflight(current)
                self.log('effort_drift', attempt=attempt_no,
                         detail=exc.summary(), inFlight=bool(in_flight),
                         sends=self.send_count, corrections=self.corrections,
                         plan=c.plan_summary(plan))
                if in_flight:
                    raise c.Stop('effort drift with in-flight request; preserved for read-only recheck')
                require(attempt_no < self.MAX_ATTEMPTS,
                        'effort correction exhausted; preserved original scene')
                fixed = self._repair_plan(plan, exc)
                require(fixed is not None,
                        'effort correction ineffective; no supported second local method')
                self.log('correction', attempt=attempt_no,
                         oldHandle=(current or {}).get('receipt', {}).get('handle'),
                         oldPid=(current or {}).get('pid'),
                         oldTurns=(current or {}).get('verifiedTurns', 0),
                         inFlight=False, oldScenePreserved=True,
                         action='new exclusive terminal with process-local override',
                         newPlan=c.plan_summary(fixed))
                self.corrections += 1
                plan = fixed
                attempt_no += 1
            except c.Stop:
                raise

    def stop(self, reason, attempt=None):
        attempt = attempt or (self.attempts[-1] if self.attempts else None)
        fields = {
            'status': 'stop', 'run': self.name, 'profile': self.profile,
            'reason': reason, 'sends': self.send_count,
            'corrections': self.corrections,
            'sendRetries': 0, 'modelRetries': None,
            'terminalPreserved': True,
            'recovery': 'preserve scene; read-only recheck original request; '
                        'repair only after no in-flight request and old attempt ended',
        }
        if attempt:
            fields.update({
                'handle': attempt['receipt']['handle'],
                'pid': attempt['pid'],
                'label': attempt['label'],
                'nativeSessionId': attempt['identity'].get('nativeSessionId'),
                'nativePath': attempt.get('nativePath'),
                'turnsVerified': attempt.get('verifiedTurns', 0),
            })
        try:
            self.log('stop', **fields)
        except Exception:
            pass
        return 2


def _open_preflight_store(profile, base=None, name=None):
    base = Path(base or BASE)
    try:
        rel = base.relative_to(c.ROOT)
    except ValueError:
        raise c.Stop('run base outside project root')
    runs_rel = rel / 'orca/runs'
    name = name or ('r09-' + secrets.token_hex(6) + '-preflight'
                    + (('-'+profile) if profile else ''))
    store = c.SafeRunRecord(c.ROOT, runs_rel, name)
    return store, name


def _write_preflight_record(store, name, pre, profile):
    pre = pre or {}
    start = time.time()
    store.write({'event': 'open', 'elapsed': 0.0, 'time': start, 'run': name,
                 'path': str(store.path), 'cwd': str(c.ROOT),
                 'worktreeId': pre.get('worktreeId'), 'profile': profile or 'all',
                 'kind': 'preflight-record'})
    if pre:
        store.write({'event': 'baseline', 'elapsed': 0.0, 'time': 0.0,
                     'code': code_version(),
                     'orcaVersion': pre.get('orcaVersion'),
                     'launcher': pre.get('launcher'),
                     'profiles': {k: _profile_summary(v)
                                  for k, v in (pre.get('configs') or {}).items()},
                     'targets': c.TARGETS})
        store.write({'event': 'initiator', 'elapsed': 0.0, 'time': 0.0,
                     **(pre.get('initiator') or {})})
    result, reason = _preflight_result(pre, profile) if pre else ('stop', 'preflight unavailable')
    store.write({'event': 'preflight', 'elapsed': 0.0, 'time': 0.0,
                 'terminalCreated': False, 'modelCalls': 0,
                 'selectedProfile': profile,
                 'result': result,
                 'blockingReason': reason,
                 'shared': (pre or {}).get('shared'),
                 'sides': _plans_report(pre) if pre else None,
                 'plans': _plans_report(pre) if pre else None})
    if result != 'ok':
        store.write({'event': 'stop', 'elapsed': 0.0, 'time': 0.0,
                     'status': 'stop', 'run': name, 'profile': profile or 'all',
                     'reason': reason, 'terminalCreated': False, 'modelCalls': 0,
                     'recovery': 'repair the reported structural/route/entry condition; '
                                 'effort-only differences are auto-overridden, not blocked'})
    return result, reason


def record_preflight(profile=None, base=None, name=None, pre=None):
    """Write a preflight record through the same safe exclusive path as runs."""
    store, run_name = _open_preflight_store(profile, base=base, name=name)
    try:
        if pre is None:
            try:
                pre = preflight({}, require_profile=None)
            except c.Stop as exc:
                pre = {
                    'worktreeId': None,
                    'configs': {},
                    'plans': {},
                    'planErrors': {},
                    'launcher': {'wrappers': {}},
                    'initiator': {},
                    'orcaVersion': orca_version(),
                    'shared': {'ok': False, 'errors': [str(exc)]},
                    'sides': {},
                }
        result, reason = _write_preflight_record(store, run_name, pre, profile)
        return {
            'status': result,
            'run': run_name,
            'reason': reason,
            'shared': pre.get('shared'),
            'sides': _plans_report(pre),
            'plans': _plans_report(pre),
        }
    finally:
        store.close()


def _preflight_public(pre, profile):
    result, reason = _preflight_result(pre, profile)
    return {
        'status': result,
        'selectedProfile': profile,
        'blockingReason': reason,
        'shared': pre.get('shared'),
        'sides': _plans_report(pre),
        'worktreeId': pre.get('worktreeId'),
        'orcaVersion': pre.get('orcaVersion'),
        'launcher': pre.get('launcher'),
        'initiator': pre.get('initiator') or {},
        'profiles': {k: _profile_summary(v)
                     for k, v in (pre.get('configs') or {}).items()},
        'plans': _plans_report(pre),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=['ds', 'glm'])
    ap.add_argument('--preflight', action='store_true')
    ap.add_argument('--preflight-record', action='store_true')
    args = ap.parse_args()
    if args.preflight and args.preflight_record:
        ap.error('choose either --preflight or --preflight-record')

    if args.preflight_record:
        try:
            out = record_preflight(profile=args.profile)
        except c.Stop as exc:
            print(json.dumps({'status': 'stop', 'stage': 'preflight-record',
                              'reason': str(exc)}, ensure_ascii=False))
            return 2
        print(json.dumps(out, ensure_ascii=False))
        return 0 if out.get('status') == 'ok' else 2

    if args.preflight:
        configs = {}
        try:
            pre = preflight(configs, require_profile=None)
        except c.Stop as exc:
            print(json.dumps({'status': 'stop', 'stage': 'preflight',
                              'reason': str(exc)}, ensure_ascii=False))
            return 2
        out = _preflight_public(pre, args.profile)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0 if out['status'] == 'ok' else 2

    if not args.profile:
        ap.error('--profile is required for execution')
    configs = {}
    try:
        pre = preflight(configs, require_profile=None)
    except c.Stop as exc:
        print(json.dumps({'status': 'stop', 'stage': 'preflight',
                          'reason': str(exc)}, ensure_ascii=False))
        return 2
    result, reason = _preflight_result(pre, args.profile)
    if result != 'ok':
        record_run = None
        record_error = None
        try:
            rec = record_preflight(profile=args.profile, pre=pre)
            record_run = rec.get('run')
            rec_reason = rec.get('reason') or reason
        except c.Stop as exc:
            record_error = str(exc)
            rec_reason = reason
        out = {'status': 'stop', 'stage': 'preflight',
               'profile': args.profile, 'reason': rec_reason}
        if record_run:
            out['run'] = record_run
        if record_error:
            out['recordError'] = record_error
        print(json.dumps(out, ensure_ascii=False))
        return 2
    try:
        run = Run(args.profile, configs, pre)
    except c.Stop as exc:
        print(json.dumps({'status': 'stop', 'stage': 'storage',
                          'profile': args.profile, 'reason': str(exc)},
                         ensure_ascii=False))
        return 2
    try:
        code = run.run()
    except c.Stop as exc:
        code = run.stop(str(exc))
    except Exception as exc:
        code = run.stop(type(exc).__name__ + ': ' + str(exc)[:160])
    finally:
        run.close()
    print(json.dumps({'status': 'ok' if code == 0 else 'stop',
                      'run': run.name, 'profile': args.profile}, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.exit(main())

"""r-09 low-cost config-continuity probe for managed codex-ds / codex-glm.

Creates one exclusive Orca terminal per invocation via the managed profile
entry with *no* caller -m/-c overrides, verifies identity/config before every
send, sends one READY registration and one independent follow-up turn in the
same process/session, and writes a JSONL record under orca/runs/<run>/record.md.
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

ORCA = shutil.which('orca') or '/opt/homebrew/bin/orca'
P004 = Path.home() / 'MyWorkspace/01__Projects/P-004__codex-swtich'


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
    return {
        'handles': [t['handle'] for t in data['terminals']],
        'labels': [t['tabId'] for t in tabs(data.get('visualLayouts')) if t.get('title') == label],
        'sessions': {a['paneKey']: a['orcaSessionId'] for a in agents['agents']
                     if a.get('worktreeId') == wid and a.get('kind') == 'terminal'},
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
        out = subprocess.check_output(['ps', '-p', str(pid), '-o', 'ppid='], text=True).strip()
        pid = int(out) if out else 0
    return None


def native_path(uid):
    hits = sorted((c.HOME_CODEX / 'sessions').glob('**/rollout-*-' + uid + '.jsonl'))
    if not hits:
        hits = sorted((c.HOME_CODEX / 'sessions').glob('**/*' + uid + '*.jsonl'))
    require(len(hits) == 1, 'native rollout lookup not unique')
    return hits[0]


def read_rows(path, strict=True):
    rows = []
    try:
        with Path(path).open() as f:
            for line in f:
                if not line.strip():
                    continue
                rows.append(json.loads(line))
    except (json.JSONDecodeError, FileNotFoundError):
        if strict:
            raise c.Stop('native rollout unreadable')
        return None
    return rows


def turn_counts(rows):
    started = sum(1 for r in rows if r.get('type') == 'event_msg'
                  and (r.get('payload') or {}).get('type') == 'task_started')
    done = sum(1 for r in rows if r.get('type') == 'event_msg'
               and (r.get('payload') or {}).get('type') == 'task_complete')
    return started, done


def find_new_pid(before_pids, profile):
    target = c.TARGETS[profile]
    found = []
    for pid in sorted(all_codex_pids() - set(before_pids)):
        cmd = ps_command(pid)
        try:
            parsed = c.parse_process_command(cmd)
        except c.Stop:
            continue
        if parsed['profile'] == profile and parsed['model'] == target['model']:
            found.append((pid, cmd))
    require(len(found) <= 1, 'multiple new codex targets')
    return found[0] if found else None


def agent_place(wid, sid, pane):
    data = api('agent', 'show', sid)
    places = data.get('places') or []
    require(len(places) == 1, 'agent place count')
    p = places[0]
    require(p.get('agent') == 'codex' and p.get('paneKey') == pane
            and p.get('worktreeId') == wid, 'agent place identity drift')
    return p


def build_identity(wid, handle, pid, profile, label, cfg, expect_turns, native_required=True):
    inv = inventory(wid, label)
    t = api('terminal', 'show', '--terminal', handle)['terminal']
    pane = str(t.get('tabId')) + ':' + str(t.get('leafId'))
    require(handle in inv['handles'] and t.get('handle') == handle
            and t.get('worktreeId') == wid and t.get('incarnationId')
            and inv['labels'] == [t.get('tabId')] and t.get('connected') is True
            and t.get('agentIdentity') == 'codex'
            and os.path.realpath(t.get('worktreePath') or '') == str(c.ROOT), 'terminal identity drift')
    preview = t.get('preview') or ''
    target = c.TARGETS[profile]
    require(f"{target['model']} {target['effort']}" in preview
            and 'gpt' not in preview.lower(), 'TUI config drift')
    ids = c.UUID_RE.findall(preview)
    require(bool(ids), 'TUI missing native session id')
    native_id = ids[-1]
    cmd = ps_command(pid)
    parsed = c.parse_process_command(cmd)
    require(parsed['profile'] == profile and parsed['model'] == target['model'],
            'process profile/model drift')
    final_args = shlex.split(cmd)[1:]
    path = None
    rows = []
    try:
        path = native_path(native_id)
        rows = read_rows(path)
    except c.Stop:
        if native_required:
            raise
    sid = inv['sessions'].get(pane)
    if sid:
        require(list(inv['sessions'].values()).count(sid) == 1, 'orca session not unique')
        agent_place(wid, sid, pane)
    identity = {
        'handle': handle, 'pid': pid, 'sessionId': sid, 'paneKey': pane,
        'tabId': t.get('tabId'), 'leafId': t.get('leafId'),
        'incarnationId': t.get('incarnationId'), 'worktreeId': wid,
        'nativeSessionId': native_id, 'titleLabel': label,
        'command': cmd, 'profile': profile, 'model': target['model'],
        'effort': target['effort'], 'provider': profile,
        'baseUrl': target['baseUrl'], 'agent': t.get('agentIdentity'),
    }
    if path is None:
        # Codex TUI only writes the rollout at the first turn.  Before that we
        # still have process argv, TUI status and the TUI native UUID.
        src = c.classify_sources(final_args, [], cfg, new_session=True)
        ev = {'values': src['values'], 'sources': src['sources'],
              'callerExplicit': src['callerExplicit'], 'nativePending': True}
        return {'identity': identity, 'preview': preview, 'rows': [],
                'nativePath': None, 'meta': {}, 'evaluation': ev}
    observed = c.native_observed(rows)
    observed['tui'] = preview
    ev = c.evaluate(profile, cfg, observed, final_args, [], new_session=True,
                    require_turns=bool(expect_turns))
    return {
        'identity': identity,
        'preview': preview, 'rows': rows, 'nativePath': str(path),
        'meta': observed['session_meta'], 'evaluation': ev,
    }


def preflight(configs, require_profile=None):
    require(Path.cwd().resolve() == c.ROOT.resolve(), 'cwd is not project root')
    wid = worktree_id()
    snaps = {'ds': c.snapshot_profile_config('ds'),
             'glm': c.snapshot_profile_config('glm')}
    configs.update(snaps)
    if require_profile:
        require(require_profile in snaps, 'unknown target profile')
        require(snaps[require_profile]['matchesTarget'],
                require_profile + ': profile default drift: ' + str(snaps[require_profile]['drift']))
    anc = ancestor_codex()
    require(anc is not None, 'starter is not a codex process tree')
    pid, cmd, parsed = anc
    require(parsed['profile'] == 'ds' and parsed['model'] == c.TARGETS['ds']['model'],
            'initiator is not managed codex-ds')
    h = os.environ.get('ORCA_TERMINAL_HANDLE')
    tid = os.environ.get('CODEX_THREAD_ID')
    require(h and tid, 'missing Orca/Codex identity env')
    t = api('terminal', 'show', '--terminal', h)['terminal']
    require(t.get('agentIdentity') == 'codex' and t.get('worktreeId') == wid,
            'initiator terminal identity drift')
    return {
        'worktreeId': wid,
        'configs': snaps,
        'launcher': {
            'repo': str(P004), 'commit': git_rev(P004),
            'mainSha256': c.sha256_file(P004 / 'cli/main.mjs'),
            'argsSha256': c.sha256_file(P004 / 'cli/args.mjs'),
            'wrappers': {n: {'path': str(Path.home() / '.local/bin' / ('codex-' + n)),
                             'sha256': c.sha256_file(Path.home() / '.local/bin' / ('codex-' + n))}
                         for n in ('ds', 'glm')},
        },
        'initiator': {
            'handle': h, 'pid': pid, 'command': cmd, 'nativeSessionId': tid,
            'profile': 'ds', 'model': c.TARGETS['ds']['model'],
            'worktreeId': wid, 'incarnationId': t.get('incarnationId'),
        },
        'orcaVersion': orca_version(),
    }


class Run:
    def __init__(self, profile, configs, pre):
        self.profile = profile
        self.cfg = configs[profile]
        self.pre = pre
        self.start = time.monotonic()
        self.wall_start = time.time()
        self.name = 'r09-' + secrets.token_hex(6)
        self.label = self.name + '-' + profile
        root = BASE / 'orca/runs'
        root.mkdir(parents=True, exist_ok=True)
        self.dir = root / self.name
        os.mkdir(self.dir, 0o700)
        fd = os.open(self.dir / 'record.md', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self.fh = os.fdopen(fd, 'w', encoding='utf-8')

    def log(self, event, **fields):
        row = {'event': event, 'elapsed': round(time.monotonic() - self.start, 3), **fields}
        self.fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        self.fh.flush()
        return row

    def close(self):
        self.fh.close()

    def run(self):
        pre = self.pre
        wid = pre['worktreeId']
        self.log('open', run=self.name, path=str(self.dir), time=self.wall_start,
                 cwd=str(c.ROOT), worktreeId=wid, profile=self.profile)
        self.log('baseline', orcaVersion=pre['orcaVersion'], launcher=pre['launcher'],
                 profiles={k: {kk: v[kk] for kk in ('profile', 'model', 'model_reasoning_effort',
                                                     'model_provider', 'provider', 'providerKeys',
                                                     'hasProfiles', 'configPath')}
                           for k, v in pre['configs'].items()},
                 targets=c.TARGETS)
        self.log('initiator', **pre['initiator'])
        before_pids = all_codex_pids()
        before = inventory(wid, self.label)
        require(not before['labels'], 'label already in use')
        before_sessions = set(before['sessions'].values())
        before_native = {os.environ.get('CODEX_THREAD_ID', '')}
        self.log('before', label=self.label, inventory=before, pids=sorted(before_pids))
        wrapper = str(Path.home() / '.local/bin' / ('codex-' + self.profile))
        command = shlex.join(['exec', 'env', '-u', 'CODEX_HOME', wrapper])
        caller_args = []
        raw = api('terminal', 'create', '--worktree', 'id:' + wid, '--title', self.label,
                  '--command', command, '--keep-open')
        terminal = raw['terminal']
        pane = terminal.get('paneKey') or ''
        tab, sep, leaf = pane.partition(':')
        require(tab and sep and leaf and ':' not in leaf and terminal.get('tabId') == tab,
                'create receipt pane')
        receipt = {'handle': terminal.get('handle'), 'paneKey': pane,
                   'tabId': terminal.get('tabId'), 'leafId': leaf,
                   'incarnationId': terminal.get('incarnationId'),
                   'worktreeId': terminal.get('worktreeId'),
                   'processId': terminal.get('processId')}
        require(str(receipt['handle'] or '').startswith('term_') and receipt['incarnationId']
                and receipt['worktreeId'] == wid, 'create receipt identity')
        self.log('created', receipt=receipt, command=command, callerArgs=caller_args,
                 keepOpen=True)
        created = time.time()
        target = c.TARGETS[self.profile]
        state = None
        for _ in range(60):
            time.sleep(1)
            after = inventory(wid, self.label)
            require(set(after['handles']) - set(before['handles']) == {receipt['handle']}
                    and after['labels'] == [receipt['tabId']], 'new target inventory drift')
            newp = find_new_pid(before_pids, self.profile)
            if not newp:
                continue
            pid, cmd = newp
            t = api('terminal', 'show', '--terminal', receipt['handle'])['terminal']
            if t.get('handle') != receipt['handle'] or t.get('incarnationId') != receipt['incarnationId']:
                raise c.Stop('terminal drift during startup')
            preview = t.get('preview') or ''
            if f"{target['model']} {target['effort']}" not in preview or 'gpt' in preview.lower():
                continue
            ids = c.UUID_RE.findall(preview)
            if not ids:
                continue
            native_id = ids[-1]
            require(native_id not in before_native, 'native session reused')
            sid = after['sessions'].get(receipt['paneKey'])
            if sid:
                require(sid not in before_sessions, 'orca session reused')
            path = None
            try:
                path = native_path(native_id)
            except c.Stop:
                path = None
            if path is not None:
                rows0 = read_rows(path)
                if rows0:
                    observed0 = c.native_observed(rows0)
                    meta0 = observed0['session_meta']
                    started, done = turn_counts(rows0)
                    if started != 0 or done != 0:
                        raise c.Stop('initial history not clean')
                    require(meta0.get('id') == native_id and meta0.get('model_provider') == self.profile
                            and meta0.get('source') == 'cli' and meta0.get('thread_source') == 'user'
                            and meta0.get('originator') == 'codex-tui' and not meta0.get('forked_from_id'),
                            'native initial identity drift')
            state = {'pid': pid, 'cmd': cmd, 'native_id': native_id,
                     'path': str(path) if path else None,
                     'createdAt': created, 'receipt': receipt}
            break
        require(state is not None, 'startup timeout; original terminal preserved')
        built = build_identity(wid, receipt['handle'], state['pid'], self.profile,
                               self.label, self.cfg, expect_turns=False, native_required=False)
        state['identity'] = built['identity']
        state['rows'] = built['rows']
        state['eval'] = built['evaluation']
        state['nativePath'] = built['nativePath']
        m = built['meta']
        self.log('initial', identity=built['identity'],
                 nativeMeta={k: m.get(k) for k in (
                     'id', 'model_provider', 'cwd', 'source', 'cli_version', 'originator',
                     'thread_source', 'timestamp', 'forked_from_id')} if m else None,
                 initialHistory={'turns': 0, 'taskStarted': 0, 'forked': False,
                                 'nativeRolloutBeforeFirstTurn': built['nativePath'] is not None,
                                 'nativeBornAt': m.get('timestamp') if m else None,
                                 'nativeSessionIdFromTui': built['identity']['nativeSessionId'],
                                 'orcaSessionId': built['identity']['sessionId']},
                 tuiCheck={'model': target['model'], 'effort': target['effort'],
                           'nativeUuid': built['identity']['nativeSessionId']},
                 evaluation=built['evaluation'], callerArgs=caller_args)

        def guard(expect_turns):
            # Re-read target profile, worktree, identity, native prefix and TUI.
            cfg_now = c.snapshot_profile_config(self.profile)
            require(cfg_now == pre['configs'][self.profile],
                    'target profile config changed during run')
            require(cfg_now['matchesTarget'], 'target profile drift during run')
            require(worktree_id() == wid, 'worktree drift')
            built_now = build_identity(wid, receipt['handle'], state['pid'], self.profile,
                                       self.label, self.cfg, expect_turns=expect_turns,
                                       native_required=bool(expect_turns))
            for k in ('handle', 'pid', 'paneKey', 'tabId', 'leafId', 'incarnationId',
                      'worktreeId', 'nativeSessionId', 'command', 'sessionId'):
                require(built_now['identity'][k] == state['identity'][k],
                        'identity drift during run: ' + k)
            require(built_now['rows'][:len(state['rows'])] == state['rows'], 'native prefix drift')
            return built_now

        turns_done = 0
        prev_snap = None
        for idx, (phase, prompt) in enumerate((('ready', c.READY_PROMPT),
                                               ('followup', c.FOLLOWUP_PROMPT)), start=1):
            built_now = guard(turns_done)
            require(built_now['evaluation']['sources'] == state['eval']['sources'],
                    'config source drift during run')
            self.log('guard', beforeTurn=idx, handle=receipt['handle'], pid=state['pid'],
                     nativeSessionId=state['native_id'], sessionId=built_now['identity']['sessionId'],
                     model=target['model'], effort=target['effort'], provider=self.profile,
                     sources=built_now['evaluation']['sources'], ok=True)
            send_res = api('terminal', 'send', '--terminal', receipt['handle'],
                           '--text', prompt, '--enter', '--wait-submit', '30')
            summary = {}
            for k in ('requestId', 'accepted', 'submitted', 'turnStarted', 'queued',
                      'truncated', 'warning'):
                if isinstance(send_res, dict) and k in send_res:
                    summary[k] = send_res[k]
            self.log('sent', turn=idx, phase=phase, prompt=prompt,
                     receiptKeys=sorted(send_res.keys()) if isinstance(send_res, dict) else [],
                     receipt=summary)
            prefix = built_now['rows']
            deadline = 180 if idx == 1 else 240
            completed = None
            for _ in range(deadline):
                time.sleep(1)
                if state.get('path') is None:
                    try:
                        state['path'] = str(native_path(state['native_id']))
                    except c.Stop:
                        continue
                rows = read_rows(state['path'], strict=False)
                if rows is None:
                    continue
                require(rows[:len(prefix)] == prefix, 'native prefix drift while waiting')
                started, done = turn_counts(rows)
                if done >= idx and started == idx:
                    try:
                        turns = c.turns_from_rows(rows)
                    except c.Stop:
                        continue
                    if len(turns) == idx:
                        completed = (rows, turns)
                        break
                if not ps_command(state['pid']):
                    raise c.Stop('target process disappeared; terminal preserved')
            require(completed is not None, 'turn timeout; original terminal preserved')
            rows, turns = completed
            state['nativePath'] = state.get('path')
            if built.get('meta') is None or not built.get('meta'):
                # First turn created the rollout; record its session_meta now.
                try:
                    import datetime as dt
                    meta0 = c.native_observed(rows)['session_meta']
                    born_ts = dt.datetime.fromisoformat(
                        (meta0.get('timestamp') or '').replace('Z', '+00:00')).timestamp()
                except Exception:
                    born_ts = 0
                require(born_ts >= created - 2, 'native rollout not newly born')
                require(meta0.get('id') == state['native_id']
                        and meta0.get('model_provider') == self.profile
                        and meta0.get('source') == 'cli'
                        and meta0.get('thread_source') == 'user'
                        and meta0.get('originator') == 'codex-tui'
                        and not meta0.get('forked_from_id'),
                        'native initial identity drift')
                built['meta'] = meta0
                self.log('native_created', turn=idx, nativeMeta={
                    k: meta0.get(k) for k in ('id', 'model_provider', 'cwd', 'source',
                                              'cli_version', 'originator', 'thread_source',
                                              'timestamp', 'forked_from_id')},
                    naturalBornAfterStart=born_ts >= created - 2)
            # Orca read: wait for session + done state, record limited/truncation.
            sid = None
            snap = None
            for _ in range(30):
                inv = inventory(wid, self.label)
                sid = inv['sessions'].get(receipt['paneKey'])
                if sid:
                    agent_place(wid, sid, receipt['paneKey'])
                    snap = api('agent', 'read', sid)
                    if snap.get('state') == 'done':
                        break
                time.sleep(1)
            require(bool(sid) and snap is not None, 'orca session missing after turn')
            require(state['identity']['sessionId'] in (None, sid), 'orca session changed')
            bounded = snap.get('limited')
            entries = snap.get('entries') or []
            texts = [e.get('text') or '' for e in entries]
            require(not any(('… (truncated)' in t) or ('... (truncated)' in t) for t in texts),
                    'orca transcript shows truncation marker')
            require(snap.get('source') == 'transcript' and snap.get('state') == 'done',
                    'orca transcript state/source drift')
            if idx == 1:
                pairs = [(e.get('role'), e.get('text')) for e in entries]
                require(bounded is False and pairs == [('user', c.READY_PROMPT),
                                                       ('assistant', c.READY_REPLY)],
                        'READY baseline mismatch or truncated')
            else:
                require(len(entries) >= 4, 'follow-up entries missing')
                require([(e.get('role'), e.get('text')) for e in entries[:2]]
                        == [('user', c.READY_PROMPT), ('assistant', c.READY_REPLY)],
                        'READY baseline changed')
                require(entries[2].get('role') == 'user' and entries[2].get('text') == c.FOLLOWUP_PROMPT,
                        'follow-up prompt mismatch')
                require(entries[-1].get('role') == 'assistant', 'follow-up final not assistant')
            observed = c.native_observed(rows)
            observed['tui'] = (api('terminal', 'show', '--terminal', receipt['handle'])
                               ['terminal'].get('preview') or '')
            final_args = shlex.split(state['cmd'])[1:]
            ev = c.evaluate(self.profile, self.cfg, observed, final_args, [],
                            new_session=True, require_turns=True)
            require(len(turns) == idx, 'turn count mismatch at verify')
            require(len(observed['turn_contexts']) == idx
                    and len(observed['thread_settings']) >= idx, 'context/settings count mismatch')
            curr_snap = {
                'pid': state['pid'], 'nativeSessionId': state['native_id'],
                'turnCount': len(turns), 'values': ev['values'],
            }
            if idx == 1:
                newp = c.verify_new_process(before_pids, before_native,
                                            state['pid'], state['native_id'],
                                            built['meta'], len(turns))
                cont = {'newProcess': newp}
                # First turn must not contain tool calls (no-file READY registration).
                require(not turns[0]['tools'], 'READY turn unexpectedly used tools')
                require(turns[0]['reply'] == c.READY_REPLY, 'READY reply mismatch')
            else:
                cont = {'continuation': c.verify_continuation(prev_snap, curr_snap)}
                require(not turns[1]['tools'], 'follow-up turn unexpectedly used tools')
                require(bool(turns[1]['reply']), 'follow-up reply empty')
            recall = (turns[idx - 1]['reply'].strip() == c.READY_REPLY) if idx == 2 else None
            state['identity']['sessionId'] = sid
            state['rows'] = rows
            state['eval'] = ev
            prev_snap = curr_snap
            self.log('verified', turn=idx, phase=phase, turnId=turns[idx - 1]['id'],
                     durationMs=turns[idx - 1]['durationMs'],
                     timeToFirstTokenMs=turns[idx - 1]['timeToFirstTokenMs'],
                     responses=turns[idx - 1]['responses'],
                     tokens=turns[idx - 1]['tokens'],
                     tools=turns[idx - 1]['tools'],
                     replyDigest=turns[idx - 1]['replyDigest'],
                     recallMatch=recall,
                     values=ev['values'], sources=ev['sources'],
                     turnContext=turns[idx - 1]['contexts'],
                     threadSettings=turns[idx - 1]['threadSettings'],
                     responseModels=turns[idx - 1]['responseModels'],
                     orcaRead={'sessionId': sid, 'state': snap.get('state'),
                               'source': snap.get('source'), 'limited': bounded,
                               'entries': len(entries)},
                     **cont)

        # Final independent read-only re-verification without touching the target.
        final_rows = read_rows(state['path'])
        require(final_rows == state['rows'], 'final native drift')
        final_turns = c.turns_from_rows(final_rows)
        require(len(final_turns) == 2, 'final turn count')
        observed = c.native_observed(final_rows)
        observed['tui'] = (api('terminal', 'show', '--terminal', receipt['handle'])
                           ['terminal'].get('preview') or '')
        ev = c.evaluate(self.profile, self.cfg, observed,
                        shlex.split(state['cmd'])[1:], [], require_turns=True)
        total = c.last_total_tokens(final_rows) or {}
        self.log('complete', status='ok', run=self.name, profile=self.profile,
                 handle=receipt['handle'], pid=state['pid'],
                 nativeSessionId=state['native_id'], turns=2,
                 responses=sum(t['responses'] for t in final_turns),
                 responseTokens=sum(t['tokens']['total_tokens'] for t in final_turns),
                 totalTokenUsage=total, fee=None, retries=0,
                 toolCalls=sum(len(t['tools']) for t in final_turns),
                 values=ev['values'], sources=ev['sources'],
                 nativePath=state['nativePath'],
                 nativeSha256=c.sha256_file(state['nativePath']))
        return 0

    def stop(self, reason):
        self.log('stop', status='stop', run=self.name, profile=self.profile, reason=reason)
        return 2


def record_preflight_stop():
    """Write an auditable pre-flight stop record; never creates a terminal."""
    pre = preflight({}, require_profile=None)
    name = 'r09-' + secrets.token_hex(6) + '-glm-stop'
    root = BASE / 'orca/runs'
    root.mkdir(parents=True, exist_ok=True)
    run_dir = root / name
    os.mkdir(run_dir, 0o700)
    fh = os.fdopen(os.open(run_dir / 'record.md',
                           os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8')
    start = time.time()

    def log(event, **fields):
        fh.write(json.dumps({'event': event, 'elapsed': 0.0, 'time': round(time.time() - start, 3),
                             **fields}, ensure_ascii=False) + '\n')
        fh.flush()

    log('open', run=name, path=str(run_dir), time=start, cwd=str(c.ROOT),
        worktreeId=pre['worktreeId'], profile='glm', kind='preflight-stop')
    log('baseline', orcaVersion=pre['orcaVersion'], launcher=pre['launcher'],
        profiles={k: {kk: v.get(kk) for kk in (
            'profile', 'model', 'model_reasoning_effort', 'model_provider', 'provider',
            'providerKeys', 'hasProfiles', 'configPath', 'configMtime', 'matchesTarget', 'drift')}
            for k, v in pre['configs'].items()},
        targets=c.TARGETS)
    log('initiator', **pre['initiator'])
    log('preflight', terminalCreated=False, modelCalls=0,
        target='glm', result='stop',
        reason='glm profile default effort is max, target is high; omission would not pre-lock target',
        config=pre['configs']['glm'])
    log('stop', status='stop', run=name, profile='glm',
        reason='profile default drift: glm model_reasoning_effort=max (target high); no terminal created',
        recovery='authorized owner restores ~/.codex/glm.config.toml model_reasoning_effort=high (or confirms a new target), then re-run preflight and default probe')
    fh.close()
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=['ds', 'glm'])
    ap.add_argument('--preflight', action='store_true')
    ap.add_argument('--preflight-record', action='store_true')
    args = ap.parse_args()
    configs = {}
    if args.preflight_record:
        try:
            name = record_preflight_stop()
            print(json.dumps({'status': 'stop-recorded', 'run': name}, ensure_ascii=False))
            return 2
        except c.Stop as exc:
            print(json.dumps({'status': 'stop', 'stage': 'preflight-record',
                              'reason': str(exc)}, ensure_ascii=False))
            return 2
    if not args.profile and not args.preflight:
        ap.error('--profile is required unless --preflight')
    try:
        pre = preflight(configs, require_profile=args.profile if not args.preflight else None)
    except c.Stop as exc:
        print(json.dumps({'status': 'stop', 'stage': 'preflight', 'reason': str(exc)},
                         ensure_ascii=False))
        return 2
    if args.preflight:
        print(json.dumps({'preflight': 'ok', 'worktreeId': pre['worktreeId'],
                          'orcaVersion': pre['orcaVersion'],
                          'launcher': pre['launcher'],
                          'initiator': pre['initiator'],
                          'configs': {k: {kk: v.get(kk) for kk in (
                              'profile', 'model', 'model_reasoning_effort', 'model_provider',
                              'providerKeys', 'hasProfiles', 'matchesTarget', 'drift',
                              'configMtime')}
                              for k, v in pre['configs'].items()}}, ensure_ascii=False, indent=1))
        return 0
    run = Run(args.profile, configs, pre)
    try:
        code = run.run()
    except c.Stop as exc:
        code = run.stop(str(exc))
    except Exception as exc:  # keep the scene and a minimal, non-sensitive reason
        code = run.stop(type(exc).__name__ + ': ' + str(exc)[:160])
    finally:
        run.close()
    print(json.dumps({'status': 'ok' if code == 0 else 'stop', 'run': run.name,
                      'profile': args.profile}, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.exit(main())

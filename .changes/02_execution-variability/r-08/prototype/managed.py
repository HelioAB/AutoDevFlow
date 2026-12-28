"""Local-only Orca adapter. No credentials or raw CLI output in diagnostics."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[3]
HOME = Path.home() / '.codex'
spec = importlib.util.spec_from_file_location('r07', BASE.parents[1] / 'r-07/prototype/dispatch.py')
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


class Stop(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def overrides(name):
    target = old.PROFILES[name]
    return ['-m', target['model'], '-c', f'model_reasoning_effort="{target["effort"]}"']


def effective(name, config, models):
    target = old.PROFILES[name]
    selected, = [item for item in models if item['slug'] == target['model']]
    require(any(level['effort'] == target['effort']
                for level in selected['supported_reasoning_levels']), 'unsupported effort')
    planned = dict(config, model=target['model'], model_reasoning_effort=target['effort'])
    result = old.validate_profile_data(name, planned, [item['slug'] for item in models])
    return dict(result, defaultModel=config.get('model'),
                defaultEffort=config.get('model_reasoning_effort'), argv=overrides(name))


def profiles():
    result = {}
    for name in ('ds', 'glm'):
        entry = Path.home() / '.local/bin' / ('codex-' + name)
        shebang, invocation = entry.read_text().strip().splitlines()
        require(shebang == '#!/bin/sh' and not entry.is_symlink(), 'wrapper type')
        parts = shlex.split(invocation)
        main = Path.home() / 'MyWorkspace/01__Projects/P-004__codex-swtich/cli/main.mjs'
        require(os.access(entry, os.X_OK) and len(parts) == 5 and parts[0] == 'exec'
                and Path(parts[1]).name == 'node' and os.access(parts[1], os.X_OK)
                and parts[2:] == [str(main), name, '$@'] and main.is_file(), 'wrapper')
        try:
            path = HOME / (name + '.config.toml')
            config = old.tomllib.loads(path.read_text())
            require(config['model_catalog_json'] == str(HOME / 'codex-switch' / (name+'.json')),
                    'catalog')
            models = json.loads(Path(config['model_catalog_json']).read_text())['models']
            result[name] = effective(name, config, models)
        except Exception:
            raise Stop(name + ' profile') from None
    return result


def api(*args):
    p = subprocess.run([old.ORCA, *args, '--environment', 'local', '--json'],
                       capture_output=True, timeout=40)
    data = json.loads(p.stdout)
    require(p.returncode == 0 and data.get('ok'), 'orca ' + ' '.join(args[:2]))
    return data['result']


def workspace():
    def listing(*args):
        result = api(*args, '--limit', '10000')
        require(result['truncated'] is False, 'workspace list incomplete')
        return result
    return old.check_worktree_unique(ROOT, listing)


def native(uid, profile):
    path = old.find_rollout(uid, HOME)
    with path.open() as f:
        rows = [json.loads(line) for line in f]
    meta, = [r['payload'] for r in rows if r['type'] == 'session_meta']
    require(meta['id'] == uid and meta['cwd'] == str(ROOT) and meta['source'] == 'cli'
            and meta['model_provider'] == profile and not meta.get('forked_from_id')
            and meta.get('thread_source') == 'user', 'native identity')
    contexts = [r['payload'] for r in rows if r['type'] == 'turn_context']
    require(contexts and all(c['model'] == old.PROFILES[profile]['model']
            and c['effort'] == 'high' and c['cwd'] == str(ROOT) for c in contexts),
            'native context')
    require(all(r['payload']['model'] == old.PROFILES[profile]['model']
                for r in rows if r['type'] == 'token_usage_record'), 'response model')
    return rows


def tabs(node):
    if isinstance(node, list):
        for child in node:
            yield from tabs(child)
    elif isinstance(node, dict):
        yield from node.get('tabs', [])
        for key, child in node.items():
            if key != 'tabs':
                yield from tabs(child)


def inventory(wid, label):
    data = api('terminal', 'list', '--worktree', 'id:' + wid, '--include-visual-layouts')
    agents = api('agent', 'list')
    require(not data['truncated'] and not agents['truncated'], 'inventory incomplete')
    return dict(handles=[t['handle'] for t in data['terminals']],
                labels=[t['tabId'] for t in tabs(data['visualLayouts']) if t.get('title') == label],
                sessions={a['paneKey']: a['orcaSessionId'] for a in agents['agents']
                          if a['worktreeId'] == wid and a['kind'] == 'terminal'})


def processes():
    rows = subprocess.check_output(['ps', '-axo', 'pid=,comm='], text=True)
    return {int(line.split()[0]) for line in rows.splitlines()
            if line.strip() and Path(line.split(None, 1)[1]).name == 'codex'}


def identity(handle, pid, wid, profile, label=None):
    inv = inventory(wid, label)
    t = api('terminal', 'show', '--terminal', handle)['terminal']
    pane = t['tabId'] + ':' + t['leafId']
    require(handle in inv['handles'] and t['handle'] == handle and t['worktreeId'] == wid
            and t['incarnationId'] and (not label or inv['labels'] == [t['tabId']]), 'target')
    sid = inv['sessions'][pane]
    require(sid and list(inv['sessions'].values()).count(sid) == 1, 'session')
    ep = dict(handle=handle, pid=pid, sessionId=sid)
    live = old.live_identity(ep, profile, ROOT, profile, api_fn=api,
                             config_loader=lambda p: profiles()[p])
    expected = '/opt/homebrew/bin/codex -p ' + profile + ' ' + ' '.join(overrides(profile))
    if label:
        expected += ' ' + old.READY_USER
    require(live['command'] == expected and live['worktreeId'] == wid
            and live['paneKey'] == pane and live['incarnationId'] == t['incarnationId']
            and live['nativeSessionId'] == old.extract_native_session_id(t['preview']), 'live drift')
    return live


def usage(rows):
    counts = [r['payload'] for r in rows if r['payload'].get('type') == 'token_count']
    totals = (counts[-1].get('info') or {}).get('total_token_usage') if counts else None
    records = [r['payload'] for r in rows if r['type'] == 'token_usage_record']
    return dict(tokenEvents=len(counts), tokens=totals, fee=None,
                responses=len(records), responseTokens=sum(
                    r['usage']['total_tokens'] for r in records) if records else None)


class Managed:
    def __init__(self, log):
        self.log = log
        require(Path.cwd() == ROOT, 'cwd')
        self.config = profiles()
        self.wid = workspace()
        self.ds = self.initiator()
        log('initiator', identity=self.ds, config=self.config)

    def initiator(self):
        tree = old.verify_ds_process_tree({})
        ds = identity(os.environ['ORCA_TERMINAL_HANDLE'], tree['pid'], self.wid, 'ds')
        require(ds['nativeSessionId'] == os.environ['CODEX_THREAD_ID'], 'DS thread')
        rows = native(ds['nativeSessionId'], 'ds')
        self.log('DS usage', **usage(rows))
        return ds

    def guard(self):
        require(self.config == profiles() and self.wid == workspace()
                and self.ds == self.initiator(), 'initiator drift')

    def launch(self, label):
        self.guard()
        before = inventory(self.wid, label)
        require(not before['labels'], 'duplicate label')
        pids = processes()
        self.log('before', label=label, inventory=before, dsPid=self.ds['pid'],
                 controllerPid=os.getpid())
        start = time.time()
        command = shlex.join(['exec', 'env', '-u', 'CODEX_HOME',
                              str(Path.home() / '.local/bin/codex-glm'), *overrides('glm'), old.READY_USER])
        raw = api('terminal', 'create', '--worktree', 'id:' + self.wid,
                  '--title', label, '--command', command)
        terminal = raw['terminal']
        # Orca create provides paneKey, while show reports tabId and leafId.
        tab, sep, leaf = (terminal.get('paneKey') or '').partition(':')
        require(tab and sep and leaf and ':' not in leaf and tab == terminal.get('tabId'),
                'receipt pane')
        normalized = {'terminal': {'leafId': leaf, **terminal}}
        receipt, err = old.verify_terminal_receipt(normalized, ROOT)
        require(not err and receipt['worktreeId'] == self.wid, 'create receipt')
        self.log('created', receipt=receipt, prompt=old.READY_USER)
        h = receipt['handle']
        require(h not in before['handles'] and receipt['paneKey'] not in before['sessions'], 'old pane')
        for _ in range(60):
            time.sleep(2)
            after = inventory(self.wid, label)
            require(set(after['handles']) - set(before['handles']) == {h}
                    and after['labels'] == [raw['terminal']['tabId']], 'new target')
            sid = after['sessions'].get(receipt['paneKey'])
            if not sid:
                continue
            require(sid not in before['sessions'].values(), 'old session')
            snap = api('agent', 'read', sid)
            if snap.get('state') == 'working':
                continue
            old.check_baseline(snap['entries'], snap['state'])
            require(snap['source'] == 'transcript', 'READY source')
            pid, = [p for p in processes() - pids if ' -p glm ' in old.ps_command(p)]
            self.guard()
            live = identity(h, pid, self.wid, 'glm', label)
            require(live['sessionId'] == sid and all(live[k] == receipt[k]
                    for k in ('handle', 'paneKey', 'incarnationId', 'worktreeId')), 'receipt drift')
            rows = native(live['nativeSessionId'], 'glm')
            born = datetime.datetime.fromisoformat(rows[0]['payload']['timestamp']).timestamp()
            require(born >= start - .01, 'old rollout')
            self.log('after', inventory=after, identity=live, limited=snap.get('limited'))
            return live, snap, rows
        raise Stop('READY timeout; inspect original terminal only')

    def read(self, label, target):
        self.guard()
        require(identity(target['handle'], target['pid'], self.wid, 'glm', label) == target,
                'worker drift')
        return api('agent', 'read', target['sessionId']), native(target['nativeSessionId'], 'glm')

    def send(self, target, subject, body):
        return old.send_task(api, target['handle'], subject, body)

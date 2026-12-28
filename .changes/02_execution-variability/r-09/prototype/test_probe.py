"""Isolated end-to-end fakes for probe.py (no Orca, no network, no real agents)."""
from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import continuity as c
import probe


INIT_UID = '11111111-1111-7111-8111-111111111111'
WID = 'fake-repo::/tmp/fake-worktree'


def write_profile(home: Path, profile: str, effort: str):
    codex_home = home / '.codex'
    catalog_dir = codex_home / 'codex-switch'
    catalog_dir.mkdir(parents=True, exist_ok=True)
    target = c.TARGETS[profile]
    catalog_path = catalog_dir / (profile + '.json')
    catalog_path.write_text(json.dumps({'models': [{
        'slug': target['model'],
        'supported_reasoning_levels': [
            {'effort': 'low'}, {'effort': 'high'}, {'effort': 'max'}],
    }]}))
    cfg = f'''model = "{target['model']}"
model_provider = "{profile}"
model_reasoning_effort = "{effort}"
model_catalog_json = "{catalog_path}"

[model_providers.{profile}]
name = "{profile}"
base_url = "{target['baseUrl']}"
env_key = "{target['envKey']}"
wire_api = "{target['wireApi']}"
'''
    path = codex_home / (profile + '.config.toml')
    path.write_text(cfg)
    return path


def write_p004(home: Path):
    p004 = home / 'fake-p004'
    (p004 / 'cli').mkdir(parents=True)
    (p004 / 'cli/main.mjs').write_text('// fake launcher\n')
    (p004 / 'cli/args.mjs').write_text('// fake args\n')
    node = home / 'bin/node'
    node.parent.mkdir(parents=True)
    node.write_text('#!/bin/sh\n')
    node.chmod(0o755)
    bin_dir = home / '.local/bin'
    bin_dir.mkdir(parents=True)
    for profile in ('ds', 'glm'):
        wrapper = bin_dir / ('codex-' + profile)
        wrapper.write_text(
            '#!/bin/sh\n' + 'exec ' + shlex.quote(str(node)) + ' '
            + shlex.quote(str(p004 / 'cli/main.mjs')) + ' ' + profile + ' "$@"\n')
        wrapper.chmod(0o700)
    return p004


class FakeOrca:
    def __init__(self, root: Path, codex_home: Path, default_efforts: dict):
        self.root = root
        self.codex_home = codex_home
        self.default_efforts = dict(default_efforts)
        self.wid = WID
        self.processes = {999: '/opt/homebrew/bin/codex -p ds -m deepseek-flash'}
        self.ppids = {999: 1}
        self.terminals = {
            'term_init': {
                'handle': 'term_init', 'tabId': 'tab_init', 'leafId': 'leaf_init',
                'incarnationId': 'inc_init', 'worktreeId': WID, 'connected': True,
                'agentIdentity': 'codex', 'worktreePath': str(root),
                'preview': f'deepseek-flash high · main · {INIT_UID}',
                'label': 'initiator',
            },
        }
        self.agents = {
            'sid_init': {'paneKey': 'tab_init:leaf_init', 'orcaSessionId': 'sid_init',
                         'worktreeId': WID, 'kind': 'terminal'},
        }
        self.specs = {}
        self.next_pid = 5000
        self.next_term = 1
        self.send_counts = {}
        self.create_commands = []
        self.force_wrong_without_override = False
        self.force_wrong_always = False
        self.recall_reply = 'READY'
        self.ignore_turn = False
        self.drop_process_after_turn = None
        self.bad_orca_read_turn = None
        self.bad_orca_read_mode = None

    def ps_command(self, pid):
        return self.processes.get(int(pid), '')

    def ps_ppid(self, pid):
        return self.ppids.get(int(pid), 0)

    def _preview(self, term):
        model = c.TARGETS[term['profile']]['model']
        return f'{model} {term["actual_effort"]} · main · {term["native_id"]}'

    def _native_file(self, term):
        return (self.codex_home / 'sessions' / 'fake'
                / ('rollout-test-' + term['native_id'] + '.jsonl'))

    def _ensure_native_file(self, term):
        path = self._native_file(term)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            meta = {
                'type': 'session_meta', 'payload': {
                    'id': term['native_id'], 'cwd': str(self.root), 'source': 'cli',
                    'model_provider': term['profile'], 'originator': 'codex-tui',
                    'thread_source': 'user', 'cli_version': '0.177.1', 'forked_from_id': None,
                    'timestamp': datetime.datetime.now(datetime.timezone.utc)
                    .isoformat().replace('+00:00', 'Z'),
                },
            }
            path.write_text(json.dumps(meta, ensure_ascii=False) + '\n')
            term['native_path'] = path
        return path

    def _turn_rows(self, term, prompt, reply):
        turn_id = str(uuid.uuid4())
        model = c.TARGETS[term['profile']]['model']
        return [
            {'type': 'event_msg', 'payload': {
                'type': 'task_started', 'turn_id': turn_id, 'root_turn_id': turn_id,
                'started_at': int(datetime.datetime.now().timestamp())}},
            {'type': 'turn_context', 'payload': {
                'model': model, 'effort': term['actual_effort'],
                'cwd': str(self.root), 'turn_id': turn_id}},
            {'type': 'event_msg', 'payload': {
                'type': 'thread_settings_applied', 'thread_settings': {
                    'model': model, 'model_provider_id': term['profile'],
                    'reasoning_effort': term['actual_effort']}}},
            {'type': 'response_item', 'payload': {
                'type': 'message', 'role': 'user',
                'content': [{'text': prompt}]}},
            {'type': 'response_item', 'payload': {
                'type': 'message', 'role': 'assistant',
                'content': [{'text': reply}]}},
            {'type': 'token_usage_record', 'payload': {
                'model': model, 'turn_id': turn_id, 'usage': {
                    'input_tokens': 10, 'cached_input_tokens': 0,
                    'cache_write_input_tokens': 0, 'output_tokens': 2,
                    'reasoning_output_tokens': 0, 'total_tokens': 12}}},
            {'type': 'event_msg', 'payload': {
                'type': 'token_count', 'info': {'total_token_usage': {'total_tokens': 12}}}},
            {'type': 'event_msg', 'payload': {
                'type': 'task_complete', 'turn_id': turn_id, 'root_turn_id': turn_id,
                'duration_ms': 10, 'time_to_first_token_ms': 5,
                'last_agent_message': reply}},
        ]

    def append_turn(self, native_id, prompt, reply):
        term = next(t for t in self.specs.values() if t['native_id'] == native_id)
        path = self._ensure_native_file(term)
        with path.open('a', encoding='utf-8') as fh:
            for row in self._turn_rows(term, prompt, reply):
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        term['messages'].extend([('user', prompt), ('assistant', reply)])
        return path

    def inject_turn(self, native_id, prompt='injected', reply='HI'):
        return self.append_turn(native_id, prompt, reply)

    def duplicate_native(self, native_id):
        term = next(t for t in self.specs.values() if t['native_id'] == native_id)
        src = self._native_file(term)
        dup = self.codex_home / 'sessions' / 'dup' / ('rollout-dup-' + native_id + '.jsonl')
        dup.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            dup.write_text(src.read_text())
        else:
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_text('')
            dup.write_text('')
        return dup

    def swap_incarnation(self, handle):
        self.terminals[handle]['incarnationId'] = 'swapped-incarnation'

    def _actual_effort(self, profile, caller_args):
        parsed = c.parse_cli_args(caller_args)
        effs = c._effort_overrides(parsed['configs'])
        if self.force_wrong_always:
            return 'max'
        if effs:
            return effs[-1]
        if self.force_wrong_without_override:
            return 'max'
        return self.default_efforts[profile]

    def create_terminal(self, label, command):
        self.create_commands.append(command)
        parts = shlex.split(command)
        wrapper_token = parts[4]
        profile = Path(wrapper_token).name.split('-', 1)[1]
        caller_args = parts[5:]
        target = c.TARGETS[profile]
        actual_effort = self._actual_effort(profile, caller_args)
        seq = self.next_term
        self.next_term += 1
        proc_id = self.next_pid
        codex_pid = proc_id + 1
        self.next_pid += 2
        native_id = str(uuid.uuid4())
        tab = 'tab-' + str(seq)
        leaf = 'leaf-' + str(seq)
        pane = tab + ':' + leaf
        handle = 'term_' + str(uuid.uuid4())
        incarnation = str(uuid.uuid4())
        proc_cmd = shlex.join(['/opt/homebrew/bin/codex', '-p', profile,
                               '-m', target['model'], *caller_args])
        self.processes[codex_pid] = proc_cmd
        self.ppids[codex_pid] = proc_id
        self.ppids[proc_id] = 1
        term = {
            'handle': handle, 'tabId': tab, 'leafId': leaf, 'paneKey': pane,
            'incarnationId': incarnation, 'worktreeId': self.wid, 'connected': True,
            'agentIdentity': 'codex', 'worktreePath': str(self.root),
            'label': label, 'profile': profile, 'actual_effort': actual_effort,
            'native_id': native_id, 'pid': codex_pid, 'process_id': proc_id,
            'messages': [], 'sid': None, 'native_path': None,
        }
        self.terminals[handle] = dict(term, preview=f'{target["model"]} {actual_effort} · main · {native_id}')
        self.specs[handle] = term
        return {
            'terminal': {
                'handle': handle, 'paneKey': pane, 'tabId': tab, 'leafId': leaf,
                'incarnationId': incarnation, 'worktreeId': self.wid,
                'processId': proc_id,
            }
        }

    def _find_term(self, handle):
        return self.specs[handle]

    def _tabs(self):
        out = [{'tabId': 'tab_init', 'title': 'initiator'}]
        for handle, term in self.terminals.items():
            if handle == 'term_init':
                continue
            out.append({'tabId': term['tabId'], 'title': term.get('label')})
        return out

    def api(self, *args):
        if args[:2] == ('terminal', 'list'):
            return {
                'truncated': False,
                'terminals': [{'handle': h} for h in self.terminals],
                'visualLayouts': {'tabs': self._tabs()},
            }
        if args[:2] == ('agent', 'list'):
            agents = list(self.agents.values())
            for handle in self.specs:
                term = self.specs[handle]
                if term.get('sid'):
                    agents.append({'paneKey': term['paneKey'],
                                   'orcaSessionId': term['sid'],
                                   'worktreeId': self.wid, 'kind': 'terminal'})
            return {'truncated': False, 'agents': agents}
        if args[:2] == ('terminal', 'show'):
            handle = args[args.index('--terminal') + 1]
            t = self.terminals[handle]
            out = {k: t.get(k) for k in (
                'handle', 'tabId', 'leafId', 'incarnationId', 'worktreeId',
                'connected', 'agentIdentity', 'worktreePath', 'preview')}
            return {'terminal': out}
        if args[:2] == ('terminal', 'create'):
            label = args[args.index('--title') + 1]
            command = args[args.index('--command') + 1]
            return self.create_terminal(label, command)
        if args[:2] == ('terminal', 'send'):
            handle = args[args.index('--terminal') + 1]
            prompt = args[args.index('--text') + 1]
            term = self._find_term(handle)
            self.send_counts[handle] = self.send_counts.get(handle, 0) + 1
            turn_no = self.send_counts[handle]
            reply = self.recall_reply if turn_no == 2 else 'READY'
            if not self.ignore_turn:
                self.append_turn(term['native_id'], prompt, reply)
                self._ensure_native_file(term)
                if term.get('sid') is None:
                    term['sid'] = 'sid-' + str(uuid.uuid4())
                self.terminals[handle]['preview'] = self._preview(term)
                if self.drop_process_after_turn == turn_no:
                    self.processes.pop(term['pid'], None)
            return {'mutation': {'ok': True}, 'send': {
                'accepted': True, 'handle': handle, 'bytesWritten': len(prompt.encode()),
                'prompt': {'requestId': 'req-' + str(turn_no),
                           'stages': ['input_accepted', 'turn_started'],
                           'provider': 'codex', 'observation': 'observed',
                           'processIncarnation': term['incarnationId'],
                           'generation': 1, 'baselineWorkingSequence': 0}},
                'warnings': []}
        if args[:2] == ('agent', 'show'):
            sid = args[2]
            if sid == 'sid_init':
                return {'places': [{'agent': 'codex', 'paneKey': 'tab_init:leaf_init',
                                    'worktreeId': self.wid}]}
            term = next(t for t in self.specs.values() if t.get('sid') == sid)
            return {'places': [{'agent': 'codex', 'paneKey': term['paneKey'],
                                'worktreeId': self.wid}]}
        if args[:2] == ('agent', 'read'):
            sid = args[2]
            if sid == 'sid_init':
                return {'state': 'done', 'source': 'transcript', 'limited': False,
                        'entries': []}
            term = next(t for t in self.specs.values() if t.get('sid') == sid)
            entries = [{'role': role, 'text': text} for role, text in term['messages']]
            limited = False
            if self.bad_orca_read_turn == len(entries) // 2:
                if self.bad_orca_read_mode == 'missing':
                    entries = entries[:-1]
                elif self.bad_orca_read_mode == 'truncated':
                    entries[-1]['text'] = 'READY … (truncated)'
                elif self.bad_orca_read_mode == 'limited':
                    limited = True
            return {'state': 'done', 'source': 'transcript',
                    'limited': limited, 'entries': entries}
        if args[:2] == ('worktree', 'list'):
            return {'truncated': False,
                    'worktrees': [{'id': self.wid, 'path': str(self.root)}]}
        raise AssertionError('unexpected fake api args: ' + repr(args))


@contextlib.contextmanager
def fake_env(default_efforts=None):
    default_efforts = default_efforts or {'ds': 'high', 'glm': 'high'}
    tmp = Path(tempfile.mkdtemp(prefix='r09-probe-')).resolve()
    root = tmp / 'root'
    root.mkdir()
    base = root / '.changes/02_execution-variability/r-09/prototype'
    base.mkdir(parents=True)
    home = tmp / 'home'
    (home / '.codex').mkdir(parents=True)
    for profile in ('ds', 'glm'):
        write_profile(home, profile, default_efforts[profile])
    p004 = write_p004(home)
    fake = FakeOrca(root, home / '.codex', default_efforts)
    old_cwd = os.getcwd()
    os.chdir(root)
    parsed = c.parse_process_command('/opt/homebrew/bin/codex -p ds -m deepseek-flash')
    env = {'ORCA_TERMINAL_HANDLE': 'term_init', 'CODEX_THREAD_ID': INIT_UID}
    patches = [
        patch.object(c, 'ROOT', root),
        patch.object(probe, 'BASE', base),
        patch.object(probe, 'HOME', home),
        patch.object(probe, 'CODEX_HOME', home / '.codex'),
        patch.object(probe, 'P004', p004),
        patch.object(probe, 'api', fake.api),
        patch.object(probe, 'worktree_id', lambda: WID),
        patch.object(probe, 'ancestor_codex',
                     lambda: (999, '/opt/homebrew/bin/codex -p ds -m deepseek-flash', parsed)),
        patch.object(probe, 'all_codex_pids', lambda: set(fake.processes)),
        patch.object(probe, 'ps_command', fake.ps_command),
        patch.object(probe, 'ps_ppid', fake.ps_ppid),
        patch.object(probe, 'orca_version', lambda: 'fake-orca 1.0'),
        patch.object(probe, 'git_rev', lambda path: 'fakerev'),
        patch.object(probe.time, 'sleep', lambda _: None),
        patch.object(probe.Run, 'STARTUP_WAIT', 3),
        patch.object(probe.Run, 'TURN_WAITS', (4, 4)),
        patch.object(probe.Run, 'AGENT_WAIT', 3),
        patch.dict(os.environ, env, clear=False),
    ]
    for p in patches:
        p.start()
    try:
        yield {'tmp': tmp, 'root': root, 'base': base, 'home': home,
               'codex_home': home / '.codex', 'fake': fake, 'p004': p004}
    finally:
        for p in reversed(patches):
            p.stop()
        os.chdir(old_cwd)


def events_for(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class ProbeEndToEndTests(unittest.TestCase):
    def test_normal_two_turns_for_both_targets(self):
        for profile in ('ds', 'glm'):
            with self.subTest(profile=profile), fake_env() as env:
                cfg_path = env['codex_home'] / (profile + '.config.toml')
                before_cfg = cfg_path.read_bytes()
                pre = probe.preflight({})
                self.assertTrue(pre['plans'][profile]['defaultMatched'])
                self.assertEqual(pre['plans'][profile]['plannedCallerArgs'], [])
                run = probe.Run(profile, {}, pre, base=env['base'],
                                name='r09-normal-' + profile)
                code = run.run()
                run.close()
                self.assertEqual(code, 0)
                fake = env['fake']
                self.assertEqual(sum(fake.send_counts.values()), 2)
                self.assertEqual(len(fake.attempts if hasattr(fake, 'attempts') else []), 0)
                target_handles = [h for h in fake.specs]
                self.assertEqual(len(target_handles), 1)
                self.assertEqual(fake.send_counts[target_handles[0]], 2)
                path = env['base'] / 'orca/runs' / ('r09-normal-' + profile) / 'record.md'
                events = events_for(path)
                complete = [e for e in events if e.get('event') == 'complete'][0]
                self.assertEqual(complete['status'], 'ok')
                self.assertEqual(complete['turns'], 2)
                self.assertEqual(complete['sources']['effort'], 'profile-default')
                self.assertIsNone(complete['defaultDifference'])
                self.assertEqual(complete['attempts'], 1)
                self.assertEqual(complete['corrections'], 0)
                self.assertFalse(any(e.get('event') in ('effort_drift', 'correction')
                                     for e in events))
                self.assertEqual(cfg_path.read_bytes(), before_cfg)

    def test_default_max_auto_overrides_without_config_change(self):
        with fake_env({'ds': 'high', 'glm': 'max'}) as env:
            cfg_path = env['codex_home'] / 'glm.config.toml'
            before_cfg = cfg_path.read_bytes()
            pre = probe.preflight({})
            plan = pre['plans']['glm']
            self.assertEqual(plan['rawDefaults']['model_reasoning_effort'], 'max')
            self.assertEqual(plan['defaultDifference']['default'], 'max')
            self.assertEqual(plan['sources']['effort'], 'auto-override')
            self.assertEqual(plan['plannedCallerArgs'],
                             ['-c', 'model_reasoning_effort="high"'])
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-max-auto')
            code = run.run()
            run.close()
            self.assertEqual(code, 0)
            fake = env['fake']
            self.assertIn("-c 'model_reasoning_effort=\"high\"'", fake.create_commands[0])
            self.assertEqual(sum(fake.send_counts.values()), 2)
            path = env['base'] / 'orca/runs/r09-max-auto/record.md'
            events = events_for(path)
            complete = [e for e in events if e.get('event') == 'complete'][0]
            self.assertEqual(complete['values']['effort'], 'high')
            self.assertEqual(complete['sources']['effort'], 'auto-override')
            self.assertEqual(complete['rawDefaults']['model_reasoning_effort'], 'max')
            self.assertEqual(complete['defaultDifference']['default'], 'max')
            self.assertIn('model_reasoning_effort="high"', ' '.join(complete['actualFinalArgs']))
            self.assertFalse(any(e.get('event') == 'effort_drift' for e in events))
            self.assertEqual(cfg_path.read_bytes(), before_cfg)

    def test_runtime_effort_mismatch_auto_relaunches_and_continues(self):
        with fake_env({'ds': 'high', 'glm': 'high'}) as env:
            fake = env['fake']
            fake.force_wrong_without_override = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-runtime-fix')
            code = run.run()
            run.close()
            self.assertEqual(code, 0)
            self.assertEqual(len(fake.specs), 2)
            handles = list(fake.specs)
            self.assertEqual(fake.send_counts.get(handles[0], 0), 0)
            self.assertEqual(fake.send_counts.get(handles[1], 0), 2)
            path = env['base'] / 'orca/runs/r09-runtime-fix/record.md'
            events = events_for(path)
            self.assertTrue(any(e.get('event') == 'effort_drift' for e in events))
            corr = [e for e in events if e.get('event') == 'correction'][0]
            self.assertTrue(corr['oldScenePreserved'])
            self.assertFalse(corr['inFlight'])
            complete = [e for e in events if e.get('event') == 'complete'][0]
            self.assertEqual(complete['status'], 'ok')
            self.assertEqual(complete['attempts'], 2)
            self.assertEqual(complete['corrections'], 1)
            self.assertEqual(complete['sources']['effort'], 'auto-override')

    def test_ineffective_correction_never_sends(self):
        with fake_env({'ds': 'high', 'glm': 'high'}) as env:
            fake = env['fake']
            fake.force_wrong_always = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-no-send')
            with self.assertRaises(c.Stop):
                run.run()
            code = run.stop('correction ineffective')
            run.close()
            self.assertEqual(code, 2)
            self.assertEqual(sum(fake.send_counts.values()), 0)
            path = env['base'] / 'orca/runs/r09-no-send/record.md'
            events = events_for(path)
            self.assertFalse(any(e.get('event') == 'complete' for e in events))
            self.assertTrue(any(e.get('event') == 'stop' for e in events))

    def test_bad_route_with_effort_difference_never_starts(self):
        with fake_env({'ds': 'high', 'glm': 'max'}) as env:
            cfg = env['codex_home'] / 'glm.config.toml'
            cfg.write_text(cfg.read_text().replace(
                'https://open.bigmodel.cn/api/v1', 'https://evil.example'))
            with self.assertRaises(c.Stop):
                probe.preflight({}, require_profile='glm')
            self.assertEqual(env['fake'].create_commands, [])

    def test_wrapper_entry_drift_blocks_before_terminal(self):
        with fake_env() as env:
            wrapper = env['home'] / '.local/bin/codex-glm'
            wrapper.write_text('#!/bin/sh\nexec /bin/true\n')
            pre = probe.preflight({})
            result, reason = probe._preflight_result(pre, 'glm')
            self.assertEqual(result, 'stop')
            self.assertIn('wrapper', reason)
            with self.assertRaises(c.Stop):
                probe.Run('glm', {}, pre, base=env['base'])
            self.assertEqual(env['fake'].create_commands, [])

    def test_conflicting_run_directory_is_not_overwritten(self):
        with fake_env() as env:
            existing = env['base'] / 'orca/runs/r09-conflict'
            existing.mkdir(parents=True)
            record = existing / 'record.md'
            record.write_text('sentinel\n')
            pre = probe.preflight({})
            with self.assertRaises(c.Stop):
                probe.Run('glm', {}, pre, base=env['base'], name='r09-conflict')
            self.assertEqual(record.read_text(), 'sentinel\n')
            self.assertEqual(env['fake'].create_commands, [])

    def test_runtime_identity_swap_insertions_and_duplicate_native_block_sends(self):
        # Terminal incarnation swap after creation: turn-1 send must be zero.
        with fake_env() as env:
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-swap')
            orig = run._start_attempt
            def wrapped(plan, no, bp, bn):
                attempt = orig(plan, no, bp, bn)
                env['fake'].swap_incarnation(attempt['receipt']['handle'])
                return attempt
            run._start_attempt = wrapped
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('terminal incarnation drift')
            run.close()
            self.assertEqual(sum(env['fake'].send_counts.values()), 0)

        # Conversation inserted before the first send: zero sends.
        with fake_env() as env:
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-insert1')
            orig = run._start_attempt
            def wrapped(plan, no, bp, bn):
                attempt = orig(plan, no, bp, bn)
                env['fake'].inject_turn(attempt['identity']['nativeSessionId'])
                return attempt
            run._start_attempt = wrapped
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('inserted native conversation before first send')
            run.close()
            self.assertEqual(sum(env['fake'].send_counts.values()), 0)

        # Conversation inserted before the second send: only the first turn sent.
        with fake_env() as env:
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-insert2')
            orig = run._send_and_verify
            def wrapped(attempt, expected_turns, bp, bn):
                built = orig(attempt, expected_turns, bp, bn)
                if expected_turns == 1:
                    env['fake'].inject_turn(attempt['identity']['nativeSessionId'])
                return built
            run._send_and_verify = wrapped
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('inserted native conversation before second send')
            run.close()
            self.assertEqual(sum(env['fake'].send_counts.values()), 1)

        # Same native UUID in two rollout files: zero sends.
        with fake_env() as env:
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-dup')
            orig = run._start_attempt
            def wrapped(plan, no, bp, bn):
                attempt = orig(plan, no, bp, bn)
                env['fake'].duplicate_native(attempt['identity']['nativeSessionId'])
                return attempt
            run._start_attempt = wrapped
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('duplicate native rollout')
            run.close()
            self.assertEqual(sum(env['fake'].send_counts.values()), 0)

    def test_timeout_rechecks_without_resend(self):
        with fake_env() as env:
            env['fake'].ignore_turn = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-timeout')
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('timeout')
            run.close()
            self.assertEqual(sum(env['fake'].send_counts.values()), 1)
            events = events_for(env['base'] / 'orca/runs/r09-timeout/record.md')
            self.assertTrue(any(e.get('event') == 'timeout_recheck' for e in events))
            self.assertFalse(any(e.get('event') == 'complete' for e in events))

    def test_wrong_recall_disappeared_process_and_bad_orca_never_succeed(self):
        # WRONG recall answer.
        with fake_env() as env:
            env['fake'].recall_reply = 'WRONG'
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-wrong')
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('recall mismatch')
            run.close()
            events = events_for(env['base'] / 'orca/runs/r09-wrong/record.md')
            self.assertFalse(any(e.get('event') == 'complete' for e in events))

        # Target process disappears after final turn.
        with fake_env() as env:
            env['fake'].drop_process_after_turn = 2
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-gone')
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('process disappeared')
            run.close()
            events = events_for(env['base'] / 'orca/runs/r09-gone/record.md')
            self.assertFalse(any(e.get('event') == 'complete' for e in events))

        # Orca final answer missing / truncated / limited.
        for mode in ('missing', 'truncated', 'limited'):
            with self.subTest(mode=mode), fake_env() as env:
                env['fake'].bad_orca_read_turn = 2
                env['fake'].bad_orca_read_mode = mode
                pre = probe.preflight({})
                run = probe.Run('glm', {}, pre, base=env['base'],
                                name='r09-orca-' + mode)
                with self.assertRaises(c.Stop):
                    run.run()
                run.stop('orca transcript invalid')
                run.close()
                events = events_for(env['base'] / 'orca/runs'
                                    / ('r09-orca-' + mode) / 'record.md')
                self.assertFalse(any(e.get('event') == 'complete' for e in events))

    def test_preflight_record_reports_actual_plan_and_safe_paths(self):
        with fake_env({'ds': 'high', 'glm': 'max'}) as env:
            out = probe.record_preflight(profile='glm', base=env['base'],
                                         name='r09-preflight-max')
            self.assertEqual(out['status'], 'ok')
            self.assertEqual(env['fake'].create_commands, [])
            events = events_for(env['base'] / 'orca/runs/r09-preflight-max/record.md')
            pre = [e for e in events if e.get('event') == 'preflight'][0]
            self.assertEqual(pre['terminalCreated'], False)
            self.assertEqual(pre['modelCalls'], 0)
            self.assertEqual(pre['result'], 'ok')
            plan = pre['plans']['glm']['plan']
            self.assertEqual(plan['defaultDifference']['default'], 'max')
            self.assertEqual(plan['sources']['effort'], 'auto-override')
            self.assertFalse(any(e.get('event') == 'stop' for e in events))

    def test_cli_preflight_and_preflight_record_wiring(self):
        with fake_env() as env:
            out = io.StringIO()
            with patch.object(sys, 'argv', ['probe.py', '--preflight', '--profile', 'glm']), \
                    contextlib.redirect_stdout(out):
                rc = probe.main()
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload['status'], 'ok')
            self.assertEqual(payload['plans']['glm']['plan']['rawDefaults']['model_reasoning_effort'], 'high')
            self.assertEqual(env['fake'].create_commands, [])

            out = io.StringIO()
            with patch.object(sys, 'argv', ['probe.py', '--preflight-record', '--profile', 'glm']), \
                    contextlib.redirect_stdout(out):
                rc = probe.main()
            self.assertEqual(rc, 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result['status'], 'ok')
            self.assertTrue((env['base'] / 'orca/runs' / result['run'] / 'record.md').exists())
            self.assertEqual(env['fake'].create_commands, [])

    def test_symlink_runs_rejected_for_run_and_preflight_record(self):
        with fake_env() as env:
            runs = env['base'] / 'orca/runs'
            runs.parent.mkdir(parents=True, exist_ok=True)
            outside = env['tmp'] / 'outside'
            outside.mkdir()
            sentinel = outside / 'keep.txt'
            sentinel.write_text('unchanged')
            runs.symlink_to(outside, target_is_directory=True)

            with self.assertRaises(c.Stop):
                probe.record_preflight(profile='glm', base=env['base'])
            self.assertEqual([p.name for p in outside.iterdir()], ['keep.txt'])
            self.assertEqual(sentinel.read_text(), 'unchanged')
            self.assertEqual(env['fake'].create_commands, [])

            pre = probe.preflight({})
            with self.assertRaises(c.Stop):
                probe.Run('glm', {}, pre, base=env['base'])
            self.assertEqual(env['fake'].create_commands, [])


if __name__ == '__main__':
    unittest.main()

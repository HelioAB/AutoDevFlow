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
                         'worktreeId': WID, 'kind': 'terminal', 'agent': 'codex',
                         'state': 'done'},
        }
        self.extra_agents = []
        self.specs = {}
        self.next_pid = 5000
        self.next_term = 1
        self.next_request = 1
        self.request_ids = {}
        self.send_counts = {}
        self.create_commands = []
        self.legacy_limited_receipt = False
        self.bad_send_handle_turn = None
        self.bad_send_incarnation_turn = None
        self.reject_send_turn = None
        self.reuse_request_id_turn = None
        self.include_startup_context = False
        self.inject_native_other_before_ready = False
        self.native_reply_override = {}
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
        turn_no = len(term['messages']) // 2 + 1
        rows = [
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
        ]
        if turn_no == 1 and self.include_startup_context:
            rows.extend([
                self._message_row('developer', [
                    '<skills_instructions>\n## Skills\nTest startup context\n'
                    '</skills_instructions>',
                    '<permissions instructions>\nTest permissions\n'
                    '</permissions instructions>',
                    '<apps_instructions>\nTest apps\n</apps_instructions>',
                ]),
                self._message_row('user', [
                    f'# AGENTS.md instructions for {self.root}\n\n'
                    '<INSTRUCTIONS>\nTest project instructions\n</INSTRUCTIONS>',
                    '<environment_context>\n'
                    f'  <cwd>{self.root}</cwd>\n'
                    '  <shell>zsh</shell>\n'
                    '  <current_date>2026-12-28</current_date>\n'
                    '  <timezone>Asia/Shanghai</timezone>\n'
                    '</environment_context>',
                ]),
            ])
        if turn_no == 1 and self.inject_native_other_before_ready:
            rows.append(self._message_row('user', ['OTHER TASK']))
        rows.extend([
            {'type': 'response_item', 'payload': {
                'type': 'message', 'role': 'user',
                'content': [{'text': prompt}]}},
            {'type': 'response_item', 'payload': {
                'type': 'message', 'role': 'assistant',
                'content': [{'text': reply or ''}]}},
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
        ])
        return rows

    @staticmethod
    def _message_row(role, blocks):
        block_type = 'output_text' if role == 'assistant' else 'input_text'
        return {'type': 'response_item', 'payload': {
            'type': 'message', 'role': role,
            'content': [{'type': block_type, 'text': text} for text in blocks],
        }}

    def append_turn(self, native_id, prompt, reply):
        term = next(t for t in self.specs.values() if t['native_id'] == native_id)
        path = self._ensure_native_file(term)
        turn_no = len(term['messages']) // 2 + 1
        native_reply = self.native_reply_override.get(turn_no, reply)
        with path.open('a', encoding='utf-8') as fh:
            for row in self._turn_rows(term, prompt, native_reply):
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        term['messages'].extend([('user', prompt), ('assistant', reply)])
        term['state'] = 'done'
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

    def set_orca_session(self, handle, sid='sid-preset', state='working', messages=None):
        term = self._find_term(handle)
        term['sid'] = sid
        term['state'] = state
        term['messages'] = list(messages or [])
        return term

    def append_orca_only(self, handle, role, text, state='done'):
        term = self._find_term(handle)
        term['messages'].append((role, text))
        term['state'] = state
        return term

    def write_old_native_meta(self, handle, timestamp='2020-01-01T00:00:00Z'):
        term = self._find_term(handle)
        path = self._ensure_native_file(term)
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        rows[0]['payload']['timestamp'] = timestamp
        path.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n')
        return path

    def add_duplicate_agent_mapping(self, handle, sid='sid-duplicate'):
        term = self._find_term(handle)
        self.extra_agents.append({
            'paneKey': term['paneKey'],
            'orcaSessionId': sid,
            'worktreeId': self.wid,
            'kind': 'terminal',
            'agent': 'codex',
            'state': 'done',
        })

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
            'messages': [], 'sid': None, 'native_path': None, 'state': 'done',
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
                'terminals': [dict(self.terminals[h]) for h in self.terminals],
                'visualLayouts': {'tabs': self._tabs()},
            }
        if args[:2] == ('agent', 'list'):
            agents = list(self.agents.values()) + list(self.extra_agents)
            for handle in self.specs:
                term = self.specs[handle]
                if term.get('sid'):
                    agents.append({'paneKey': term['paneKey'],
                                   'orcaSessionId': term['sid'],
                                   'worktreeId': self.wid, 'kind': 'terminal',
                                   'agent': 'codex',
                                   'state': term.get('state', 'done')})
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
            req_ids = self.request_ids.setdefault(handle, [])
            if self.reuse_request_id_turn == turn_no and req_ids:
                request_id = req_ids[0]
            else:
                request_id = 'req-' + str(self.next_request)
                self.next_request += 1
                req_ids.append(request_id)
            if not self.ignore_turn:
                self.append_turn(term['native_id'], prompt, reply)
                self._ensure_native_file(term)
                if term.get('sid') is None:
                    term['sid'] = 'sid-' + str(uuid.uuid4())
                term['state'] = 'done'
                self.terminals[handle]['preview'] = self._preview(term)
                if self.drop_process_after_turn == turn_no:
                    self.processes.pop(term['pid'], None)
            send_handle = (handle if self.bad_send_handle_turn != turn_no
                           else 'term_other_target')
            incarnation = (term['incarnationId']
                           if self.bad_send_incarnation_turn != turn_no
                           else 'other-process-incarnation')
            if self.legacy_limited_receipt:
                stages = ['input_accepted']
                provider = 'unsupported'
                observation = 'unsupported'
            else:
                stages = ['input_accepted', 'turn_started']
                provider = 'codex'
                observation = 'observed'
            return {'mutation': {'ok': True}, 'send': {
                'accepted': self.reject_send_turn != turn_no, 'handle': send_handle,
                'bytesWritten': len(prompt.encode()),
                'prompt': {'requestId': request_id,
                           'stages': stages,
                           'provider': provider, 'observation': observation,
                           'processIncarnation': incarnation,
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
                elif self.bad_orca_read_mode == 'empty':
                    entries[-1]['text'] = ''
            return {'state': term.get('state', 'done'), 'source': 'transcript',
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


def run_cli(args):
    out = io.StringIO()
    with patch.object(sys, 'argv', ['probe.py', *args]), contextlib.redirect_stdout(out):
        rc = probe.main()
    return rc, json.loads(out.getvalue())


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
                verified = [e for e in events if e.get('event') == 'verified']
                final_index = next(i for i, e in enumerate(events)
                                   if e.get('event') == 'final_guard')
                complete_index = next(i for i, e in enumerate(events)
                                      if e.get('event') == 'complete')
                verified_indexes = [i for i, e in enumerate(events)
                                    if e.get('event') == 'verified']
                self.assertEqual(len(verified), 2)
                self.assertEqual(len(verified_indexes), 2)
                self.assertLess(verified_indexes[0], verified_indexes[1])
                self.assertLess(verified_indexes[1], final_index)
                self.assertLess(final_index, complete_index)
                self.assertEqual(verified[0]['orcaRead']['entries'], 2)
                self.assertEqual(verified[1]['orcaRead']['entries'], 4)
                self.assertEqual(len(complete['receipts']), 2)
                self.assertEqual(len({r['requestId'] for r in complete['receipts']}), 2)
                self.assertEqual([t['turn'] for t in complete['turnEvidence']], [1, 2])
                self.assertEqual(len(fake.specs[target_handles[0]]['messages']), 4)
                before = [e for e in events if e.get('event') == 'before'][0]
                self.assertTrue(before['inventory']['handles'])
                self.assertIn('panes', before['inventory'])
                self.assertIn('sessions', before['inventory'])
                self.assertTrue(before['pids'])
                self.assertTrue(before['nativeIds'])
                created = [e for e in events if e.get('event') == 'created'][0]
                self.assertIn('createdBefore', created)
                for receipt in complete['receipts']:
                    self.assertEqual(receipt['handle'], target_handles[0])
                    self.assertEqual(receipt['processIncarnation'],
                                     created['receipt']['incarnationId'])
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

    def test_completed_turn_effort_drift_requires_clean_history(self):
        for turn in (1, 2):
            for fault in ('extra_input', 'wrong_reply', 'limited', 'orca_wrong',
                          'late_conflict', 'clean'):
                if fault == 'extra_input' and turn != 1:
                    continue
                with self.subTest(turn=turn, fault=fault), fake_env() as env:
                    fake = env['fake']
                    original_rows = fake._turn_rows
                    original_append = fake.append_turn

                    def drift_rows(term, prompt, reply):
                        rows = original_rows(term, prompt, reply)
                        if sum(fake.send_counts.values()) == turn:
                            for row in rows:
                                payload = row['payload']
                                if row['type'] == 'turn_context':
                                    payload['effort'] = 'max'
                                if payload.get('type') == 'thread_settings_applied':
                                    payload['thread_settings']['reasoning_effort'] = 'max'
                            if fault == 'extra_input':
                                rows.insert(3, fake._message_row('user', ['OTHER TASK']))
                        return rows

                    def append(uid, prompt, reply):
                        if fault == 'wrong_reply' and sum(fake.send_counts.values()) == turn:
                            reply = 'WRONG'
                        return original_append(uid, prompt, reply)

                    reads = 0

                    def api(*args):
                        nonlocal reads
                        result = fake.api(*args)
                        if args[:2] == ('agent', 'read') and sum(fake.send_counts.values()) == turn:
                            reads += 1
                            if fault == 'limited' or (fault == 'late_conflict' and reads == 2):
                                result['limited'] = True
                            if fault == 'orca_wrong':
                                result['entries'][-1]['text'] = 'WRONG'
                        return result

                    fake._turn_rows = drift_rows
                    fake.append_turn = append
                    run = probe.Run('glm', {}, probe.preflight({}), base=env['base'],
                                    name='r09-mixed-drift')
                    try:
                        with patch.object(probe, 'api', api):
                            if fault == 'clean':
                                self.assertEqual(run.run(), 0)
                            else:
                                with self.assertRaises(c.Stop) as caught:
                                    run.run()
                                self.assertNotIsInstance(caught.exception, c.EffortDrift)
                                run.stop(str(caught.exception))
                    finally:
                        run.close()
                    events = events_for(env['base'] / 'orca/runs/r09-mixed-drift/record.md')
                    self.assertEqual([fake.send_counts.get(h, 0) for h in fake.specs],
                                     [turn, 2] if fault == 'clean' else [turn])
                    self.assertEqual(run.attempts[0]['verifiedTurns'], turn - 1)
                    self.assertEqual([e['event'] for e in events if e['event'] in
                                      ('correction', 'final_guard', 'complete', 'stop')],
                                     ['correction', 'final_guard', 'complete']
                                     if fault == 'clean' else ['stop'])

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
            def wrapped(attempt, expected_turns):
                built = orig(attempt, expected_turns)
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
        for mode in ('missing', 'truncated', 'limited', 'empty'):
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

    def test_preflight_entry_failure_isolated_between_sides_and_cli_exit_codes(self):
        with fake_env() as env:
            wrapper = env['home'] / '.local/bin/codex-glm'
            wrapper.unlink()
            fake = env['fake']

            rc, out = run_cli(['--preflight'])
            self.assertEqual(rc, 2)
            self.assertEqual(out['status'], 'stop')
            self.assertIn('glm', out['blockingReason'])
            self.assertIn('wrapper', out['blockingReason'])
            self.assertTrue(out['plans']['ds']['ok'])
            self.assertFalse(out['plans']['glm']['ok'])

            rc, out = run_cli(['--preflight', '--profile', 'glm'])
            self.assertEqual(rc, 2)
            self.assertEqual(out['status'], 'stop')
            self.assertIn('wrapper', out['blockingReason'])

            rc, out = run_cli(['--preflight', '--profile', 'ds'])
            self.assertEqual(rc, 0)
            self.assertEqual(out['status'], 'ok')
            self.assertTrue(out['plans']['ds']['ok'])
            self.assertFalse(out['plans']['glm']['ok'])

            for args in (['--preflight-record'], ['--preflight-record', '--profile', 'glm']):
                rc, out = run_cli(args)
                self.assertEqual(rc, 2)
                self.assertEqual(out['status'], 'stop')
                record = env['base'] / 'orca/runs' / out['run'] / 'record.md'
                pre = [e for e in events_for(record) if e.get('event') == 'preflight'][0]
                self.assertEqual(pre['blockingReason'], out['reason'])
                self.assertEqual(pre['result'], 'stop')
                self.assertFalse(pre['terminalCreated'])
                self.assertEqual(pre['modelCalls'], 0)

            rc, out = run_cli(['--preflight-record', '--profile', 'ds'])
            self.assertEqual(rc, 0)
            self.assertEqual(out['status'], 'ok')
            record = env['base'] / 'orca/runs' / out['run'] / 'record.md'
            events = events_for(record)
            pre = [e for e in events if e.get('event') == 'preflight'][0]
            self.assertEqual(pre['result'], 'ok')
            self.assertFalse(any(e.get('event') == 'stop' for e in events))
            self.assertEqual(fake.create_commands, [])
            self.assertEqual(sum(fake.send_counts.values()), 0)

    def test_missing_or_invalid_config_isolates_ds_from_glm(self):
        for mode in ('missing', 'invalid'):
            with self.subTest(mode=mode), fake_env() as env:
                cfg_path = env['codex_home'] / 'glm.config.toml'
                if mode == 'missing':
                    cfg_path.unlink()
                else:
                    cfg_path.write_text('model = [broken toml\n')
                pre = probe.preflight({})
                self.assertEqual(probe._preflight_result(pre, 'ds')[0], 'ok')
                self.assertEqual(probe._preflight_result(pre, 'glm')[0], 'stop')
                self.assertEqual(probe._preflight_result(pre, None)[0], 'stop')
                self.assertTrue(pre['sides']['ds']['ok'])
                self.assertFalse(pre['sides']['glm']['ok'])
                self.assertIn('glm: config', pre['sides']['glm']['reason'])

                ds_run = probe.Run('ds', {}, pre, base=env['base'],
                                   name='r09-ds-isolated-' + mode)
                self.assertEqual(ds_run.run(), 0)
                ds_run.close()
                self.assertEqual(sum(env['fake'].send_counts.values()), 2)
                self.assertEqual(len(env['fake'].create_commands), 1)

                fake = env['fake']
                before_creates = len(fake.create_commands)
                before_sends = sum(fake.send_counts.values())
                rc, out = run_cli(['--profile', 'glm'])
                self.assertEqual(rc, 2)
                self.assertEqual(out['status'], 'stop')
                self.assertIn('glm: config', out['reason'])
                record = env['base'] / 'orca/runs' / out['run'] / 'record.md'
                record_pre = [e for e in events_for(record)
                              if e.get('event') == 'preflight'][0]
                self.assertEqual(record_pre['blockingReason'], out['reason'])
                self.assertEqual(len(fake.create_commands), before_creates)
                self.assertEqual(sum(fake.send_counts.values()), before_sends)

    def test_shared_initiator_error_blocks_both_sides_and_matches_record(self):
        with fake_env() as env:
            fake = env['fake']
            wrong = c.parse_process_command('/opt/homebrew/bin/codex -p glm -m glm-5.3')
            with patch.object(probe, 'ancestor_codex',
                              lambda: (999, '/opt/homebrew/bin/codex -p glm -m glm-5.3', wrong)):
                pre = probe.preflight({})
                for selected in (None, 'ds', 'glm'):
                    result, reason = probe._preflight_result(pre, selected)
                    self.assertEqual(result, 'stop')
                    self.assertIn('initiator', reason)
                with self.assertRaises(c.Stop):
                    probe.preflight({}, require_profile='ds')
                rc, out = run_cli(['--preflight', '--profile', 'ds'])
                self.assertEqual(rc, 2)
                self.assertIn('initiator', out['blockingReason'])
                rc, out = run_cli(['--preflight-record', '--profile', 'ds'])
                self.assertEqual(rc, 2)
                record = env['base'] / 'orca/runs' / out['run'] / 'record.md'
                record_pre = [e for e in events_for(record)
                              if e.get('event') == 'preflight'][0]
                self.assertEqual(record_pre['blockingReason'], out['reason'])
                self.assertIn('initiator', record_pre['blockingReason'])
                self.assertEqual(fake.create_commands, [])

    def test_normal_run_preflight_failure_records_same_snapshot(self):
        with fake_env() as env:
            (env['codex_home'] / 'glm.config.toml').unlink()
            original = probe.preflight
            calls = []

            def once(*args, **kwargs):
                if calls:
                    raise AssertionError('preflight was rerun for the failure record')
                calls.append(1)
                return original(*args, **kwargs)

            with patch.object(probe, 'preflight', once):
                rc, out = run_cli(['--profile', 'glm'])
            self.assertEqual(rc, 2)
            self.assertEqual(len(calls), 1)
            record = env['base'] / 'orca/runs' / out['run'] / 'record.md'
            record_pre = [e for e in events_for(record)
                          if e.get('event') == 'preflight'][0]
            self.assertEqual(record_pre['blockingReason'], out['reason'])
            self.assertEqual(env['fake'].create_commands, [])

    def test_working_orca_session_and_old_native_metadata_block_first_send(self):
        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'], name='r09-working-orca')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                fake.set_orca_session(
                    attempt['receipt']['handle'], sid='sid-working',
                    state='working', messages=[('user', 'OTHER TASK')])
                return attempt

            run._start_attempt = started
            with self.assertRaises(c.Stop):
                run.run()
            self.assertEqual(run.stop('working Orca session'), 2)
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 0)
            events = events_for(env['base'] / 'orca/runs/r09-working-orca/record.md')
            self.assertFalse(any(e.get('event') in ('complete', 'final_guard')
                                 for e in events))

        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-new-idle-empty-orca')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                fake.set_orca_session(
                    attempt['receipt']['handle'], sid='sid-new-idle',
                    state='done', messages=[])
                return attempt

            run._start_attempt = started
            self.assertEqual(run.run(), 0)
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 2)
            events = events_for(
                env['base'] / 'orca/runs/r09-new-idle-empty-orca/record.md')
            self.assertTrue(any(e.get('event') == 'complete' for e in events))

        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-old-timestamp')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                fake.write_old_native_meta(
                    attempt['receipt']['handle'], '2020-01-01T00:00:00Z')
                return attempt

            run._start_attempt = started
            with self.assertRaises(c.Stop):
                run.run()
            self.assertEqual(run.stop('old native metadata'), 2)
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 0)
            events = events_for(env['base'] / 'orca/runs/r09-old-timestamp/record.md')
            self.assertFalse(any(e.get('event') == 'complete' for e in events))

        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-empty-native-shell')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                term = fake._find_term(attempt['receipt']['handle'])
                path = fake._native_file(term)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('')
                return attempt

            run._start_attempt = started
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('empty native shell')
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 0)

    def test_orca_only_pending_input_after_first_verified_blocks_followup(self):
        for state in ('done', 'working'):
            with self.subTest(state=state), fake_env() as env:
                fake = env['fake']
                pre = probe.preflight({})
                run = probe.Run('glm', {}, pre, base=env['base'],
                                name='r09-orca-only-' + state)
                original = run._send_and_verify

                def wrapped(attempt, expected_turns):
                    built = original(attempt, expected_turns)
                    if expected_turns == 1:
                        fake.append_orca_only(
                            attempt['receipt']['handle'], 'user', 'PENDING TASK',
                            state=state)
                    return built

                run._send_and_verify = wrapped
                with self.assertRaises(c.Stop):
                    run.run()
                run.stop('Orca pending input after first turn')
                run.close()
                self.assertEqual(sum(fake.send_counts.values()), 1)
                handle = next(iter(fake.specs))
                messages = [text for _, text in fake.specs[handle]['messages']]
                self.assertIn('PENDING TASK', messages)
                self.assertNotIn(c.FOLLOWUP_PROMPT, messages)
                events = events_for(
                    env['base'] / 'orca/runs' / ('r09-orca-only-' + state) / 'record.md')
                self.assertFalse(any(e.get('event') == 'complete' for e in events))
                self.assertFalse(any(e.get('event') == 'final_guard' for e in events))
                self.assertEqual(len([e for e in events if e.get('event') == 'verified']), 1)

    def test_send_receipt_conflicts_stop_without_resend_or_success(self):
        cases = (
            ('handle', lambda fake: setattr(fake, 'bad_send_handle_turn', 1), 1),
            ('incarnation', lambda fake: setattr(
                fake, 'bad_send_incarnation_turn', 1), 1),
            ('request-id', lambda fake: setattr(fake, 'reuse_request_id_turn', 2), 2),
            ('rejected', lambda fake: setattr(fake, 'reject_send_turn', 1), 1),
        )
        for name, configure, expected_sends in cases:
            with self.subTest(case=name), fake_env() as env:
                fake = env['fake']
                configure(fake)
                pre = probe.preflight({})
                run = probe.Run('glm', {}, pre, base=env['base'],
                                name='r09-receipt-' + name)
                with self.assertRaises(c.Stop):
                    run.run()
                self.assertEqual(run.stop('send receipt conflict'), 2)
                run.close()
                self.assertEqual(sum(fake.send_counts.values()), expected_sends)
                self.assertEqual(len(fake.specs), 1)
                events = events_for(
                    env['base'] / 'orca/runs' / ('r09-receipt-' + name) / 'record.md')
                self.assertFalse(any(e.get('event') in ('complete', 'final_guard')
                                     for e in events))
                conflicts = [e for e in events if e.get('event') == 'send_conflict']
                self.assertTrue(conflicts)
                self.assertTrue(conflicts[-1]['attempted'])
                self.assertIn(conflicts[-1]['outcome'],
                              ('conflict', 'rejected', 'uncertain'))

    def test_legacy_limited_receipt_is_positive_only_with_full_cross_evidence(self):
        with fake_env() as env:
            fake = env['fake']
            fake.legacy_limited_receipt = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-legacy-limited')
            self.assertEqual(run.run(), 0)
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 2)
            events = events_for(
                env['base'] / 'orca/runs/r09-legacy-limited/record.md')
            complete = [e for e in events if e.get('event') == 'complete'][0]
            self.assertEqual(complete['status'], 'ok')
            for receipt in complete['receipts']:
                self.assertEqual(receipt['stages'], ['input_accepted'])
                self.assertTrue(receipt['providerReceiptLimited'])
            self.assertEqual(len([e for e in events if e.get('event') == 'verified']), 2)
            self.assertTrue(any(e.get('event') == 'final_guard' for e in events))
            self.assertFalse(any(e.get('event') == 'send_conflict' for e in events))

    def test_extra_native_user_input_blocks_but_verified_startup_context_passes(self):
        with fake_env() as env:
            fake = env['fake']
            fake.inject_native_other_before_ready = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-native-other')
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('native extra user input')
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 1)
            record_path = env['base'] / 'orca/runs/r09-native-other/record.md'
            events = events_for(record_path)
            self.assertFalse(any(e.get('event') in ('complete', 'final_guard')
                                 for e in events))
            self.assertNotIn('OTHER TASK', record_path.read_text())

        with fake_env() as env:
            fake = env['fake']
            fake.include_startup_context = True
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-startup-context')
            self.assertEqual(run.run(), 0)
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 2)
            complete = [e for e in events_for(
                env['base'] / 'orca/runs/r09-startup-context/record.md')
                if e.get('event') == 'complete'][0]
            self.assertEqual(complete['status'], 'ok')

    def test_native_final_answer_empty_or_truncated_never_succeeds(self):
        for label, reply in (('empty', ''), ('truncated', 'READY … (truncated)')):
            with self.subTest(label=label), fake_env() as env:
                fake = env['fake']
                fake.native_reply_override = {2: reply}
                pre = probe.preflight({})
                run = probe.Run('glm', {}, pre, base=env['base'],
                                name='r09-native-answer-' + label)
                with self.assertRaises(c.Stop):
                    run.run()
                run.stop('native final answer invalid')
                run.close()
                self.assertEqual(sum(fake.send_counts.values()), 2)
                events = events_for(
                    env['base'] / 'orca/runs' / ('r09-native-answer-' + label) / 'record.md')
                self.assertFalse(any(e.get('event') == 'complete' for e in events))

    def test_duplicate_orca_mapping_and_preexisting_session_overlap_block(self):
        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-dup-orca-map')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                fake.set_orca_session(
                    attempt['receipt']['handle'], sid='sid-one',
                    state='done', messages=[])
                fake.add_duplicate_agent_mapping(attempt['receipt']['handle'])
                return attempt

            run._start_attempt = started
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('duplicate Orca mapping')
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 0)

        with fake_env() as env:
            fake = env['fake']
            pre = probe.preflight({})
            run = probe.Run('glm', {}, pre, base=env['base'],
                            name='r09-preexisting-session')
            original = run._start_attempt

            def started(plan, no, bp, bn):
                attempt = original(plan, no, bp, bn)
                fake.set_orca_session(
                    attempt['receipt']['handle'], sid='sid_init',
                    state='done', messages=[])
                return attempt

            run._start_attempt = started
            with self.assertRaises(c.Stop):
                run.run()
            run.stop('preexisting Orca session reused')
            run.close()
            self.assertEqual(sum(fake.send_counts.values()), 0)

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

import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import evidence
import managed as m
from materials import command
from steps import Trial


def message(role, *parts):
    return dict(type='message', role=role, content=[dict(text=p) for p in parts])


def turn(uid, items, answer):
    ids = dict(turn_id=uid, root_turn_id=uid)
    return [
        dict(type='event_msg', payload=dict(type='task_started', **ids)),
        dict(type='turn_context', payload=ids),
        *[dict(type='response_item', payload=p) for p in items + [message('assistant', answer)]],
        dict(type='event_msg', payload=dict(type='task_complete', last_agent_message=answer, **ids))
    ]


def pair(uid, cmd, data):
    return [dict(type='function_call', name='exec_command', call_id=uid,
                 arguments=json.dumps(dict(cmd=cmd))),
            dict(type='function_call_output', call_id=uid,
                 output='Process exited with code 0\nOutput:\n' + data)]


class Fake:
    ds = dict(handle='term_DS', pid=1)

    def __init__(self, log):
        self.state = {}
        self.sent = []

    def launch(self, label):
        target = {k: k + label for k in ('handle', 'pid', 'nativeSessionId', 'sessionId',
                                          'paneKey', 'incarnationId')}
        dev = message('developer', *[f'<{k}></{k}>' for k in
                      ('skills_instructions', 'permissions instructions', 'apps_instructions')])
        project = message('user', f'# AGENTS.md instructions for {m.ROOT}\n\n<INSTRUCTIONS>\n'
                          + (m.ROOT/'AGENTS.md').read_text().rstrip() + '\n\n</INSTRUCTIONS>',
                          f'<environment_context><cwd>{m.ROOT}</cwd></environment_context>')
        rows = turn(label, [dev, project, message('user', m.old.READY_USER)], 'READY')
        snap = dict(state='done', source='transcript', limited=True,
                    entries=[dict(role='user', text=m.old.READY_USER),
                             dict(role='assistant', text='READY')])
        self.state[label] = copy.deepcopy((target, snap, rows))
        return target, snap, rows

    def read(self, label, target):
        actual, snap, rows = self.state[label]
        m.require(actual == target, 'drift')
        return copy.deepcopy((snap, rows))

    def send(self, target, subject, body):
        def capture(*args):
            assert args[:4] == ('orchestration', 'send', '--type', 'dispatch')
            self.sent.append(args)
            return dict(messageId='msg_' + str(len(self.sent)), to=args[5], subject=args[7])
        return m.old.send_task(capture, target['handle'], subject, body)


class Flow(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('managed.api', side_effect=AssertionError('real API')))
        self.enterContext(patch.object(m.old, 'api', side_effect=AssertionError('real API')))
        path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.t = Trial(path, Fake, 1, 0)
        self.addCleanup(self.t.close)
        self.go('launch impl')

    def go(self, *lines):
        for line in lines:
            result = self.t.step(line)
            self.assertEqual(result['status'], 'ok', result)

    def reject(self, line):
        self.assertEqual(self.t.step(line)['status'], 'stop')
        count = len(self.t.io.sent)
        self.assertEqual(self.t.step('send impl')['status'], 'stop')
        self.assertEqual(count, len(self.t.io.sent))

    def deliver(self, phase='impl', suffix=''):
        t = self.t
        self.go('send ' + phase)
        target, snap, rows = t.io.state[t.worker[1]]
        h = target['handle']
        a, c = t.values
        cmd = command(t.directory, phase, a)
        self.assertIn(cmd, t.request['body'].replace('VALUE', a))
        data = subprocess.check_output(shlex.split(cmd), text=True)
        answer = {'impl': a+'\n'+c, 'review': a+'\nFIX', 'fix': 'FIX\n'+c}[phase] + suffix
        wake = evidence.notification(h)
        mail = f"{t.request['id']} dispatch from term_DS\n  {t.request['subject']}\n  {t.request['body']}\n"
        items = [message('user', wake), *pair('1', 'orca orchestration check --terminal '+h, mail),
                 *pair('2', cmd, data)]
        rows.extend(turn(phase, items, answer))
        snap['entries'].extend([dict(role='user', text=wake), dict(role='assistant', text=answer)])
        return snap, rows

    def finish(self):
        self.go('wait', 'fetch', 'verify')

    def test_trial(self):
        self.deliver(suffix='\n')
        self.finish()
        self.go('launch review')
        self.deliver('review')
        self.finish()
        self.deliver('fix')
        self.finish()
        t = self.t
        self.assertEqual(t.next, 'complete')
        self.assertEqual(len(t.ids), 3)
        self.assertEqual(len(t.turn_ids), 5)
        for args in t.io.sent[1:]:
            for v in t.values:
                self.assertNotIn(v, args[-1])
        log = (t.run.path/'record.md').read_text()
        self.assertIn('"limited": true', log)
        for v in t.values:
            self.assertNotIn(v, log)
        self.assertEqual([json.loads(l)['baseline'] for l in log.splitlines()
                          if '"baseline"' in l], [2, 2, 4])

    def test_timeout_resume(self):
        snap, _ = self.deliver()
        snap['state'] = 'working'
        self.assertEqual(self.t.step('wait')['status'], 'pending')
        snap['state'] = 'done'
        self.finish()
        self.assertEqual(len(self.t.io.sent), 1)

    def test_warning_needs_consumption(self):
        with patch.object(self.t.io, 'send', return_value=dict(messageId='msg_1', warnings=['notice'])):
            self.go('send impl')
        self.assertEqual(self.t.step('wait')['status'], 'pending')

    def test_json_mail(self):
        _, rows = self.deliver()
        t = evidence.turns(rows)[-1]
        a, c = self.t.values
        h = self.t.worker[0]['handle']
        args = (t, self.t.request, 'term_DS', h, command(self.t.directory, 'impl', a),
                t['reply'], a, c)
        item = dict(self.t.request, type='dispatch', **{'from':'term_DS'})
        del item['phase']
        for messages in ([item], [item, item], [dict(item, body='wrong')]):
            t['items'][1:3] = pair('s', 'orca orchestration check --terminal '+h+' --json',
                                  json.dumps(dict(ok=True,result=dict(messages=messages))))
            if messages == [item]:
                evidence.verify(*args)
            else:
                with self.assertRaises(m.Stop):
                    evidence.verify(*args)

    def test_setup(self):
        _, rows = self.deliver()
        t = evidence.turns(rows)[-1]
        t['items'][1:1] = pair('s', 'orca skills get orca-cli', 'guide')
        a, c = self.t.values
        args = (t, self.t.request, 'term_DS', self.t.worker[0]['handle'],
                command(self.t.directory, 'impl', a), t['reply'], a, c)
        evidence.verify(*args)
        t['items'][1:3] = pair('s', 'cat history', 'guide')
        with self.assertRaises(m.Stop):
            evidence.verify(*args)

    def test_mail_target(self):
        with patch.object(self.t.io, 'send', return_value=dict(messageId='msg_1', to='other')):
            self.reject('send impl')

    def test_no_overwrite(self):
        self.go('send impl')
        d = self.t.directory
        p = d.path/'a.txt'
        p.write_bytes(b'existing')
        proc = subprocess.run(shlex.split(command(d, 'impl', self.t.values[0])),
                              capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(p.read_bytes(), b'existing')

    def test_fix_extra_read(self):
        self.deliver()
        self.finish()
        self.go('launch review')
        self.deliver('review')
        self.finish()
        _, rows = self.deliver('fix')
        rows[-2:-2] = [dict(type='response_item', payload=item)
                       for item in pair('3', 'cat a.txt', 'bad')]
        self.go('wait', 'fetch')
        self.reject('verify')

    def test_duplicate_mail(self):
        self.deliver()
        self.finish()
        self.go('launch review')
        with patch.object(self.t.io, 'send', return_value=dict(messageId='msg_1')):
            self.reject('send review')

    def test_pending(self):
        self.go('send impl')
        for _ in range(2):
            self.assertEqual(self.t.step('wait')['status'], 'pending')
        self.reject('send impl')
        self.assertEqual(len(self.t.io.sent), 1)

    def test_lost_receipt(self):
        with patch.object(self.t.io, 'send', return_value={}):
            self.reject('send impl')
        self.assertIn('"intent"', (self.t.run.path/'record.md').read_text())

    def test_drift(self):
        self.t.io.state[self.t.name+'-impl'][0]['pid'] = 'changed'
        self.reject('send impl')
        self.assertFalse(self.t.io.sent)

    def test_shared(self):
        snap, _ = self.deliver()
        snap['entries'].append(snap['entries'][-2])
        self.reject('wait')

    def test_stale(self):
        snap, _ = self.deliver()
        snap['entries'].pop(-2)
        self.reject('wait')

    def test_wrong_mail(self):
        _, rows = self.deliver()
        rows[-5]['payload']['output'] = 'unrelated'
        self.go('wait', 'fetch')
        self.reject('verify')

    def test_wrong_bytes(self):
        self.deliver(suffix='\n\n')
        self.go('wait', 'fetch')
        self.reject('verify')

    def test_review_extra_read(self):
        self.deliver()
        self.finish()
        self.go('launch review')
        _, rows = self.deliver('review')
        rows[-4]['payload']['arguments'] = '{"cmd":"cat other"}'
        self.go('wait', 'fetch')
        self.reject('verify')

    def test_truncation(self):
        for marker in ('… (truncated)', '... (truncated)'):
            with self.assertRaises(m.Stop):
                evidence.clean(marker)

    def test_hidden_history(self):
        _, snap, rows = self.t.io.state[self.t.name+'-impl']
        with self.assertRaises(m.Stop):
            evidence.ready(snap, rows, ['skills_instructions'])
        rows.insert(2, dict(type='response_item', payload=message('user', 'history')))
        with self.assertRaises((m.Stop, ValueError)):
            evidence.ready(snap, rows, [])

    def test_files(self):
        self.deliver()
        d = self.t.directory
        p = d.path/'a.txt'
        p.write_bytes(b'bad')
        with self.assertRaises(m.Stop):
            self.t.artifact('impl')
        p.write_text(self.t.values[0]+'\n')
        self.t.artifact('impl')
        outside = self.t.run.path/'other'
        os.link(p, outside)
        with self.assertRaises(m.Stop):
            self.t.artifact('impl')
        p.unlink()
        p.symlink_to(outside)
        with self.assertRaises(OSError):
            self.t.artifact('impl')
        p.unlink()
        p.touch()
        (d.path/'extra').touch()
        with self.assertRaises(m.Stop):
            d.check(['a.txt'])
        d.path.rename(d.path.with_suffix('.old'))
        d.path.mkdir()
        with self.assertRaises(m.Stop):
            d.check([])


class Launch(unittest.TestCase):
    def setUp(self):
        self.io = object.__new__(m.Managed)
        self.io.wid = 'test::'+str(m.ROOT)
        self.io.ds = Fake.ds
        self.io.log = lambda *a, **kw: None
        self.io.guard = lambda: None
        self.api = self.enterContext(patch('managed.api'))
        self.enterContext(patch('managed.time.sleep'))
        self.inv = self.enterContext(patch('managed.inventory'))
        self.before = dict(handles=[], labels=[], sessions={})
        self.after = dict(handles=['term_w'], labels=['tab'], sessions={'tab:leaf':'sid'})
        self.inv.side_effect = [self.before] + [self.after]*60
        self.terminal = dict(handle='term_w', tabId='tab', leafId='leaf', paneKey='tab:leaf',
                             incarnationId='one', worktreeId=self.io.wid)
        self.api.side_effect = [dict(terminal=self.terminal)] + [dict(state='working')]*60

    @patch('managed.processes', return_value=set())
    def test_no_ready(self, _):
        with self.assertRaisesRegex(m.Stop, 'READY timeout'):
            self.io.launch('worker')
        self.assertEqual(sum(c.args[1]=='create' for c in self.api.call_args_list), 1)

    def test_launch_receipt_to_ready(self):
        del self.terminal['leafId']
        snap = Fake(None).launch('worker')[1]
        self.api.side_effect = [dict(terminal=self.terminal), snap]
        live = dict(self.terminal, paneKey='tab:leaf', sessionId='sid', nativeSessionId='new')
        rows = [dict(payload=dict(timestamp='2026-12-28T00:00:00Z'))]
        with (patch('managed.processes', side_effect=[{1}, {1,2}]),
              patch.object(m.old, 'ps_command', return_value='codex -p glm -m glm-5.3'),
              patch('managed.time.time', return_value=1798416000),
              patch('managed.identity', return_value=live),
              patch('managed.native', return_value=rows)):
            self.assertEqual(self.io.launch('worker'), (live, snap, rows))
        cmd = self.api.call_args_list[0].args[-1]
        self.assertEqual(shlex.split(cmd), ['exec', 'env', '-u', 'CODEX_HOME',
                         str(Path.home()/'.local/bin/codex-glm'), '-m', 'glm-5.3',
                         '-c', 'model_reasoning_effort="high"', m.old.READY_USER])

    def test_override(self):
        self.assertEqual(m.overrides('ds'), ['-m', 'deepseek-flash', '-c',
                                             'model_reasoning_effort="high"'])
        data = dict(model='glm-5.4', model_reasoning_effort='low', model_provider='glm',
                    model_providers=dict(glm=dict(name='glm', wire_api='responses',
                        base_url=m.old.PROFILES['glm']['baseUrl'], env_key=m.old.PROFILES['glm']['envKey'])))
        models = [dict(slug='glm-5.3', supported_reasoning_levels=[dict(effort='high')])]
        plan = m.effective('glm', data, models)
        self.assertEqual((plan['model'], plan['effort']), ('glm-5.3', 'high'))
        self.assertEqual((data['model'], data['model_reasoning_effort']), ('glm-5.4', 'low'))
        with self.assertRaises(ValueError):
            m.effective('glm', dict(data, model_provider='ds'), models)
        models[0]['supported_reasoning_levels'].clear()
        with self.assertRaises(m.Stop):
            m.effective('glm', data, models)

    def test_duplicate(self):
        self.before['labels'] = ['taken']
        with self.assertRaises(m.Stop):
            self.io.launch('worker')
        self.api.assert_not_called()

    @patch('managed.processes', return_value=set())
    def test_reused(self, _):
        self.before['sessions']['old'] = 'sid'
        with self.assertRaisesRegex(m.Stop, 'old session'):
            self.io.launch('worker')

    @patch('managed.processes', return_value=set())
    def test_wrong_receipt(self, _):
        self.terminal['worktreeId'] = 'other::/tmp'
        with self.assertRaisesRegex(m.Stop, 'receipt'):
            self.io.launch('worker')

    def test_conflicting_leaf(self):
        self.terminal['leafId'] = 'other'
        with self.assertRaisesRegex(m.Stop, 'receipt'):
            self.io.launch('worker')

    def test_forged(self):
        with self.assertRaises(ValueError):
            m.old.verify_ds_process_tree({}, lambda _: 'codex -p glm -m glm-5.3', lambda _: 0)

    def test_config(self):
        e = m.old.PROFILES['glm']
        conn = dict(name='glm', base_url=e['baseUrl'], env_key=e['envKey'], wire_api='responses')
        data = dict(model=e['model'], model_provider='glm', model_reasoning_effort='high',
                    model_providers=dict(glm=conn))
        m.old.validate_profile_data('glm', data, [e['model']])
        for obj, field, value in [(data,'model_reasoning_effort','low'), (conn,'base_url','wrong'),
                                  (data,'model','glm-5.4')]:
            with patch.dict(obj, {field:value}), self.assertRaises(ValueError):
                m.old.validate_profile_data('glm', data, [e['model']])

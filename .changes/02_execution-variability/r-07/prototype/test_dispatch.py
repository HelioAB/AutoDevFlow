"""Local stub tests for r-07 dispatch.py (no network, no real Orca or agents)."""
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dispatch  # noqa: E402

BASELINE = [
    {'role': 'user', 'text': dispatch.READY_USER},
    {'role': 'assistant', 'text': dispatch.READY_ASSISTANT},
]
SAMPLE_A = '112233445566778899aabbcc'
SAMPLE_C = 'ddeeff001122334455667788'
MSG_ID = 'msg_test0001'


def make_identity(incarnation='inc-1', model='glm-5.3', effort='high'):
    return {
        'incarnationId': incarnation,
        'paneKey': 'tab-1:leaf-1',
        'worktreeId': 'wt-1',
        'sessionId': 'sess-w',
        'handle': 'term_w',
        'pid': 999,
        'command': '/opt/homebrew/bin/codex -p glm -m glm-5.3',
        'nativeSessionId': '01a2ad52-b249-72b1-b457-2f432cdec16f',
        'profile': 'glm',
        'model': model,
        'effort': effort,
        'provider': 'glm',
        'baseUrl': 'https://open.bigmodel.cn/api/v1',
    }


def make_snap(state, reply_text, limited=False, extra_users=1, baseline=None, source='transcript', extra_entries=None):
    entries = list(BASELINE if baseline is None else baseline)
    if extra_entries:
        entries.extend(extra_entries)
    for idx in range(extra_users):
        entries.append({'role': 'user', 'text': f'check mail {idx}'})
    if reply_text is not None:
        entries.append({'role': 'assistant', 'text': reply_text})
    return {
        'source': source,
        'state': state,
        'limited': limited,
        'entries': entries,
    }


class TestR07Dispatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.task = pathlib.Path(self.tmp.name).resolve() / 'task'
        self.task.mkdir()
        self.ino = os.lstat(self.task).st_ino
        self.before_id = make_identity('inc-1')

    def tearDown(self):
        self.tmp.cleanup()

    def write_a(self, content):
        p = self.task / 'a.txt'
        p.write_bytes(content)
        return p

    def assert_no_plaintext_leak(self, obj):
        dumped = json.dumps(obj, ensure_ascii=False)
        self.assertNotIn(SAMPLE_A, dumped)
        self.assertNotIn(SAMPLE_C, dumped)

    def run_poll(self, snaps, **overrides):
        kwargs = dict(
            read_fn=lambda: next(snaps),
            verify_w_fn=lambda: make_identity('inc-1'),
            baseline_entries=BASELINE,
            before_w_identity=self.before_id,
            expected_msg_id=MSG_ID,
            expected_a=SAMPLE_A,
            expected_c=SAMPLE_C,
            task_path=self.task,
            expected_ino=self.ino,
            sleep_fn=lambda _: None,
        )
        kwargs.update(overrides)
        return dispatch.poll_until_terminal(**kwargs)

    # --- success paths ---

    def test_success_limited_false_no_trailing_lf(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([
            make_snap('working', None, limited=False),
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False),
        ])
        res = self.run_poll(snaps)
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(res['evidence']['limited_observed'], [False, False])
        self.assertIs(res['evidence']['final_limited'], False)
        self.assertTrue(res['evidence']['replyMatch'])
        self.assertTrue(res['evidence']['fileMatch'])
        self.assert_no_plaintext_leak(res)

    def test_success_with_trailing_lf_both_reply_and_file(self):
        self.write_a((SAMPLE_A + '\n').encode('ascii'))
        snaps = iter([make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}\n', limited=False)])
        res = self.run_poll(snaps)
        self.assertEqual(res['status'], 'succeeded')
        self.assertTrue(res['evidence']['actualReply'][2])
        self.assertTrue(res['evidence']['file']['actual'][2])
        self.assert_no_plaintext_leak(res)

    def test_success_while_limited_true_throughout(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([
            make_snap('working', None, limited=True),
            make_snap('working', None, limited=True),
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=True),
        ])
        res = self.run_poll(snaps)
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(res['evidence']['limited_observed'], [True, True, True])
        self.assertIs(res['evidence']['final_limited'], True)
        self.assertEqual(res['evidence']['pollCount'], 3)

    # --- receipts ---

    def test_mail_receipt_valid_and_invalid(self):
        msg_id, err = dispatch.verify_mail_receipt(
            {'messageId': 'msg_abc123', 'to': 'term_w', 'subject': 'r07'}, 'term_w', 'r07'
        )
        self.assertEqual(msg_id, 'msg_abc123')
        self.assertIsNone(err)

        _, err_bad = dispatch.verify_mail_receipt(
            {'messageId': 'msg_abc123', 'to': 'term_other'}, 'term_w', 'r07'
        )
        self.assertIn('target mismatch', err_bad)

        _, err_subj = dispatch.verify_mail_receipt(
            {'messageId': 'msg_abc123', 'subject': 'other'}, 'term_w', 'r07'
        )
        self.assertIn('subject mismatch', err_subj)

        _, err_missing = dispatch.verify_mail_receipt({'warnings': []}, 'term_w', 'r07')
        self.assertIn('missing msg_', err_missing)

        _, err_multi = dispatch.verify_mail_receipt(
            {'messageId': 'msg_one', 'nested': {'x': 'msg_two'}}, 'term_w', 'r07'
        )
        self.assertIn('multiple message ids', err_multi)

    def test_launch_receipt_valid_and_invalid(self):
        good = {
            'launch': {
                'outcome': {'kind': 'terminal', 'handle': 'term_abc'},
                'prompt': {'outcome': 'handed-to-terminal'},
                'operationId': 'op_1',
            }
        }
        info, err = dispatch.verify_launch_receipt(good, 'term_abc', 'op_1')
        self.assertIsNone(err)
        self.assertEqual(info['handle'], 'term_abc')
        self.assertEqual(info['promptOutcome'], 'handed-to-terminal')

        journaled = {
            'launch': {
                'outcome': {'kind': 'terminal', 'handle': 'term_abc'},
                'prompt': {'outcome': 'journaled'},
                'operationId': 'op_1',
            }
        }
        info2, err2 = dispatch.verify_launch_receipt(journaled)
        self.assertIsNone(err2)
        self.assertEqual(info2['promptOutcome'], 'journaled')

        bad_kind = {
            'launch': {
                'outcome': {'kind': 'structured', 'handle': 'term_abc'},
                'prompt': {'outcome': 'journaled'},
            }
        }
        _, err3 = dispatch.verify_launch_receipt(bad_kind)
        self.assertIn('not terminal', err3)

        bad_handle = {
            'launch': {
                'outcome': {'kind': 'terminal', 'handle': 'term_abc'},
                'prompt': {'outcome': 'journaled'},
            }
        }
        _, err4 = dispatch.verify_launch_receipt(bad_handle, expected_handle='term_other')
        self.assertIn('handle mismatch', err4)

        bad_prompt = {
            'launch': {
                'outcome': {'kind': 'terminal', 'handle': 'term_abc'},
                'prompt': {'outcome': 'draft-only'},
                'operationId': 'op_1',
            }
        }
        _, err5 = dispatch.verify_launch_receipt(bad_prompt)
        self.assertIn('prompt not delivered', err5)

        _, err6 = dispatch.verify_launch_receipt(good, expected_operation_id='op_other')
        self.assertIn('operationId mismatch', err6)

    def test_send_task_uses_dispatch_type_exactly_once(self):
        calls = []

        def fake_api(*args):
            calls.append(args)
            return {'messageId': 'msg_dispatch01'}

        receipt = dispatch.send_task(fake_api, 'term_w', 'r07-run', 'task body')
        self.assertEqual(receipt['messageId'], 'msg_dispatch01')
        self.assertEqual(calls, [(
            'orchestration', 'send', '--type', 'dispatch',
            '--to', 'term_w', '--subject', 'r07-run', '--body', 'task body',
        )])

    def test_terminal_create_receipt_valid_and_invalid(self):
        good = {
            'terminal': {
                'handle': 'term_abc',
                'tabId': 'tab1',
                'leafId': 'leaf1',
                'paneKey': 'tab1:leaf1',
                'incarnationId': 'inc1',
                'worktreeId': 'repo::/path',
                'processId': 123,
            }
        }
        info, err = dispatch.verify_terminal_receipt(good)
        self.assertIsNone(err)
        self.assertEqual(info['paneKey'], 'tab1:leaf1')
        self.assertEqual(info['processId'], 123)

        bad = {'terminal': {'handle': 'term_abc', 'tabId': 'tab1', 'leafId': 'leaf1', 'paneKey': 'wrong', 'incarnationId': 'inc1'}}
        _, err2 = dispatch.verify_terminal_receipt(bad)
        self.assertIn('paneKey mismatch', err2)

        _, err3 = dispatch.verify_terminal_receipt({'terminal': {'tabId': 'tab1', 'leafId': 'leaf1', 'paneKey': 'tab1:leaf1'}})
        self.assertIn('missing handle', err3)

        _, err4 = dispatch.verify_terminal_receipt(good, expected_root='/different/root')
        self.assertIn('worktree mismatch', err4)

    # --- failure and drift paths ---

    def test_fail_truncated_marker_unicode_and_ascii(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        for marker in ('… (truncated)', '... (truncated)'):
            with self.subTest(marker=marker):
                snaps = iter([make_snap('done', f'{SAMPLE_A}\n{marker}', limited=True)])
                res = self.run_poll(snaps)
                self.assertEqual(res['status'], 'failed')
                self.assertEqual(res['reason'], 'final_reply_truncated')
                self.assert_no_plaintext_leak(res)

    def test_fail_reply_bytes_mismatch(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}x', limited=False)])
        res = self.run_poll(snaps)
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'reply_bytes_mismatch')
        self.assert_no_plaintext_leak(res)

    def test_fail_file_mismatch_missing_extra_and_links(self):
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)

        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertIn('unexpected_dir_entries', res['reason'])

        a_path = self.write_a(b'deadbeef' * 3)
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'file_bytes_mismatch')

        a_path.write_bytes(SAMPLE_A.encode('ascii'))
        extra = self.task / 'b.txt'
        extra.write_bytes(b'x')
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertIn('unexpected_dir_entries', res['reason'])
        extra.unlink()

        hardlink = pathlib.Path(self.tmp.name) / 'a_link.txt'
        os.link(a_path, hardlink)
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'file_not_regular_single_link')
        hardlink.unlink()

        a_path.unlink()
        target = pathlib.Path(self.tmp.name) / 'outside.txt'
        target.write_bytes(SAMPLE_A.encode('ascii'))
        os.symlink(target, a_path)
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertIn('file_open_refused', res['reason'])

    def test_fail_task_dir_symlink_and_inode_drift(self):
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)
        self.write_a(SAMPLE_A.encode('ascii'))
        res = self.run_poll(iter([snap]), expected_ino=self.ino + 1)
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'task_dir_inode_mismatch')

        link = pathlib.Path(self.tmp.name) / 'task-link'
        os.symlink(self.task, link)
        res = self.run_poll(iter([snap]), task_path=link)
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'task_path_symlink_or_changed')

    def test_fail_identity_changed(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)
        res = self.run_poll(iter([snap]), verify_w_fn=lambda: make_identity('inc-2'))
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'identity_or_config_changed')

    def test_fail_config_drift_in_live_identity(self):
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)
        self.write_a(SAMPLE_A.encode('ascii'))
        res = self.run_poll(
            iter([snap]),
            verify_w_fn=lambda: make_identity('inc-1', model='glm-5.4', effort='low'),
        )
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'identity_or_config_changed')

    def test_fail_baseline_tampered(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        tampered = [{'role': 'user', 'text': 'other'}, {'role': 'assistant', 'text': 'READY'}]
        snap = make_snap('working', None, limited=False, baseline=tampered)
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'baseline_mismatch')

    def test_fail_user_count_not_one_and_duplicate_turns(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        for count in (0, 2):
            with self.subTest(user_count=count):
                snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False, extra_users=count)
                res = self.run_poll(iter([snap]))
                self.assertEqual(res['status'], 'failed')
                self.assertEqual(res['reason'], f'unexpected_user_count:{count}')

    def test_fail_old_answer_before_new_user(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snap = make_snap(
            'done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False,
            extra_entries=[{'role': 'assistant', 'text': 'stale old answer'}],
        )
        res = self.run_poll(iter([snap]))
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'stale_reply_before_new_user')

    def test_fail_old_baseline_answer_does_not_succeed(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        stale = make_snap('done', None, limited=False, extra_users=0)
        res = self.run_poll(iter([stale, stale]), max_polls=2)
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'poll_timeout_do_not_resend')

    # --- config and process helpers ---

    def test_profile_config_accepts_expected_and_rejects_drift_and_gpt(self):
        expected_ds = {
            'model': 'deepseek-flash',
            'model_reasoning_effort': 'high',
            'model_provider': 'ds',
            'model_providers': {
                'ds': {
                    'name': 'ds',
                    'base_url': 'https://api.deepseek.com',
                    'env_key': 'CODEX_SWITCH_DS_KEY',
                    'wire_api': 'responses',
                }
            },
        }
        info = dispatch.validate_profile_data('ds', expected_ds, ['deepseek-flash', 'deepseek-v4-pro'])
        self.assertEqual(info['model'], 'deepseek-flash')
        self.assertEqual(info['effort'], 'high')

        bad = json.loads(json.dumps(expected_ds))
        bad['model_reasoning_effort'] = 'low'
        with self.assertRaisesRegex(ValueError, 'effort drift'):
            dispatch.validate_profile_data('ds', bad, ['deepseek-flash'])

        bad = json.loads(json.dumps(expected_ds))
        bad['model'] = 'gpt-6.3-astra'
        with self.assertRaisesRegex(ValueError, 'model drift'):
            dispatch.validate_profile_data('ds', bad, ['deepseek-flash'])

        bad = json.loads(json.dumps(expected_ds))
        bad['model_providers']['ds']['base_url'] = 'https://api.openai.com/v1'
        with self.assertRaisesRegex(ValueError, 'base_url drift'):
            dispatch.validate_profile_data('ds', bad, ['deepseek-flash'])

        bad = json.loads(json.dumps(expected_ds))
        bad['model_providers']['openai'] = {'name': 'openai'}
        with self.assertRaisesRegex(ValueError, 'unexpected model providers'):
            dispatch.validate_profile_data('ds', bad, ['deepseek-flash'])

        with self.assertRaisesRegex(ValueError, 'GPT fallback'):
            dispatch.validate_profile_data('ds', expected_ds, ['deepseek-flash', 'gpt-6.3-astra'])

    def test_parse_codex_command_and_tui_preview(self):
        self.assertEqual(
            dispatch.parse_codex_command('/opt/homebrew/bin/codex -p glm -m glm-5.3'),
            {'profile': 'glm', 'model': 'glm-5.3'},
        )
        with self.assertRaisesRegex(ValueError, 'GPT fallback'):
            dispatch.parse_codex_command('/opt/homebrew/bin/codex -p glm -m gpt-6.3-astra')
        with self.assertRaises(ValueError):
            dispatch.parse_codex_command('/usr/bin/python3 -p glm -m glm-5.3')

        preview = 'glm-5.3 high · Context 0% used · main · 01a2ad52-b249-72b1-b457-2f432cdec16f'
        self.assertEqual(dispatch.validate_tui_preview(preview, 'glm')['model'], 'glm-5.3')
        self.assertEqual(dispatch.extract_native_session_id(preview), '01a2ad52-b249-72b1-b457-2f432cdec16f')
        with self.assertRaisesRegex(ValueError, 'TUI does not show'):
            dispatch.validate_tui_preview('glm-5.4 low · Context 0% used', 'glm')

    def test_live_identity_rejects_ps_or_config_drift(self):
        root = pathlib.Path(self.tmp.name).resolve()
        endpoint = {
            'handle': 'term_w',
            'sessionId': 'sess-w',
            'pid': 999,
            'command': '/opt/homebrew/bin/codex -p glm -m glm-5.3',
        }

        def api_fn(*args):
            if args[:2] == ('terminal', 'show'):
                return {'terminal': {
                    'handle': 'term_w', 'incarnationId': 'inc-1', 'worktreeId': 'wt-1',
                    'worktreePath': str(root), 'connected': True, 'agentIdentity': 'codex',
                    'tabId': 'tab-1', 'leafId': 'leaf-1',
                    'preview': 'glm-5.3 high · Context 0% used · main · 01a2ad52-b249-72b1-b457-2f432cdec16f',
                }}
            if args[:2] == ('agent', 'show'):
                return {'places': [{
                    'agent': 'codex', 'paneKey': 'tab-1:leaf-1', 'worktreeId': 'wt-1',
                }]}
            raise AssertionError(args)

        cfg = {
            'profile': 'glm', 'model': 'glm-5.3', 'effort': 'high', 'provider': 'glm',
            'baseUrl': 'https://open.bigmodel.cn/api/v1',
        }
        info = dispatch.live_identity(
            endpoint, 'W', root, 'glm', api_fn=api_fn,
            ps_fn=lambda pid: '/opt/homebrew/bin/codex -p glm -m glm-5.3',
            config_loader=lambda profile: dict(cfg),
        )
        self.assertEqual(info['model'], 'glm-5.3')

        with self.assertRaisesRegex(ValueError, 'process profile/model drift'):
            dispatch.live_identity(
                endpoint, 'W', root, 'glm', api_fn=api_fn,
                ps_fn=lambda pid: '/opt/homebrew/bin/codex -p glm -m glm-5.4',
                config_loader=lambda profile: dict(cfg),
            )
        bad_cfg = dict(cfg, effort='low')
        with self.assertRaisesRegex(ValueError, 'profile config drift'):
            dispatch.live_identity(
                endpoint, 'W', root, 'glm', api_fn=api_fn,
                ps_fn=lambda pid: '/opt/homebrew/bin/codex -p glm -m glm-5.3',
                config_loader=lambda profile: bad_cfg,
            )

    def test_verify_initiator_process_tree_supports_reverse_pairing(self):
        me = os.getpid()
        cmds = {me: '/bin/zsh -c test', 111: '/opt/homebrew/bin/codex -p glm -m glm-5.3'}
        ppids = {me: 111, 111: 1}

        def ps_cmd(pid):
            return cmds.get(pid, '')

        def ps_pp(pid):
            return ppids.get(pid, 0)

        endpoint = {'pid': 111, 'command': '/opt/homebrew/bin/codex -p glm -m glm-5.3'}
        found = dispatch.verify_initiator_process_tree(
            endpoint, 'glm', ps_cmd_fn=ps_cmd, ps_pp_fn=ps_pp
        )
        self.assertEqual(found['pid'], 111)
        self.assertEqual(found['command'], cmds[111])

        wrong_profile_endpoint = {'pid': 111, 'command': cmds[111]}
        with self.assertRaisesRegex(ValueError, 'not running inside a codex-ds'):
            dispatch.verify_initiator_process_tree(
                wrong_profile_endpoint, 'ds', ps_cmd_fn=ps_cmd, ps_pp_fn=ps_pp
            )

    def test_verify_ds_process_tree(self):
        me = os.getpid()
        cmds = {me: '/bin/zsh -c test', 111: '/opt/homebrew/bin/codex -p ds -m deepseek-flash'}
        ppids = {me: 111, 111: 1}

        def ps_cmd(pid):
            return cmds.get(pid, '')

        def ps_pp(pid):
            return ppids.get(pid, 0)

        endpoint = {'pid': 111, 'command': '/opt/homebrew/bin/codex -p ds -m deepseek-flash'}
        found = dispatch.verify_ds_process_tree(endpoint, ps_cmd_fn=ps_cmd, ps_pp_fn=ps_pp)
        self.assertEqual(found['pid'], 111)

        bad_endpoint = {'pid': 222, 'command': '/opt/homebrew/bin/codex -p ds -m deepseek-flash'}
        with self.assertRaisesRegex(ValueError, 'PID does not match'):
            dispatch.verify_ds_process_tree(bad_endpoint, ps_cmd_fn=ps_cmd, ps_pp_fn=ps_pp)

    def test_check_baseline_rejects_old_history(self):
        dispatch.check_baseline(BASELINE, 'done', 'W')
        with self.assertRaisesRegex(ValueError, 'unexpected READY baseline'):
            dispatch.check_baseline(BASELINE + [{'role': 'assistant', 'text': 'old'}], 'done', 'W')
        with self.assertRaisesRegex(ValueError, 'unexpected READY baseline'):
            dispatch.check_baseline(BASELINE, 'working', 'W')


if __name__ == '__main__':
    unittest.main(verbosity=2)

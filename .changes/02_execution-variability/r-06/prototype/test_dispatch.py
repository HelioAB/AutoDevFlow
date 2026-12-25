"""Local stub tests for r-06 dispatch.py (no network, no real Orca or agents)."""
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dispatch  # noqa: E402


BASELINE = [
    {'role': 'user', 'text': '只回复 READY，不操作文件'},
    {'role': 'assistant', 'text': 'READY'},
]

SAMPLE_A = '112233445566778899aabbcc'
SAMPLE_C = 'ddeeff001122334455667788'
MSG_ID = 'msg_test0001'


def make_identity(incarnation='inc-1'):
    return {
        'incarnationId': incarnation,
        'paneKey': 'tab-1:leaf-1',
        'worktreeId': 'wt-1',
        'sessionId': 'sess-w',
        'handle': 'term_w',
        'command': 'codex -p glm',
    }


def make_snap(state, reply_text, limited=False, extra_users=1, baseline=None, source='transcript'):
    entries = list(BASELINE if baseline is None else baseline)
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


class TestR06Dispatch(unittest.TestCase):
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

    def test_success_limited_false_no_trailing_lf(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([
            make_snap('working', None, limited=False),
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False),
        ])
        res = dispatch.poll_until_terminal(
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
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(res['evidence']['limited_observed'], [False, False])
        self.assertIs(res['evidence']['final_limited'], False)
        self.assertTrue(res['evidence']['replyMatch'])
        self.assertTrue(res['evidence']['fileMatch'])
        self.assert_no_plaintext_leak(res)

    def test_success_with_trailing_lf_both_reply_and_file(self):
        self.write_a((SAMPLE_A + '\n').encode('ascii'))
        snaps = iter([
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}\n', limited=False),
        ])
        res = dispatch.poll_until_terminal(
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
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(res['evidence']['actualReply'][2], True)
        self.assertEqual(res['evidence']['file']['actual'][2], True)
        self.assert_no_plaintext_leak(res)

    def test_success_while_limited_true_throughout(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([
            make_snap('working', None, limited=True),
            make_snap('working', None, limited=True),
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=True),
        ])
        res = dispatch.poll_until_terminal(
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
        self.assertEqual(res['status'], 'succeeded')
        self.assertEqual(res['evidence']['limited_observed'], [True, True, True])
        self.assertIs(res['evidence']['final_limited'], True)
        self.assertEqual(res['evidence']['pollCount'], 3)
        self.assertTrue(res['evidence']['replyMatch'])
        self.assertTrue(res['evidence']['fileMatch'])
        self.assert_no_plaintext_leak(res)

    def test_fail_truncated_marker_unicode_and_ascii(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        for marker in ('… (truncated)', '... (truncated)'):
            with self.subTest(marker=marker):
                snaps = iter([
                    make_snap('done', f'{SAMPLE_A}\n{marker}', limited=True),
                ])
                res = dispatch.poll_until_terminal(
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
                self.assertEqual(res['status'], 'failed')
                self.assertEqual(res['reason'], 'final_reply_truncated')
                self.assert_no_plaintext_leak(res)

    def test_fail_reply_bytes_mismatch(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snaps = iter([
            make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}x', limited=False),
        ])
        res = dispatch.poll_until_terminal(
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
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'reply_bytes_mismatch')
        self.assert_no_plaintext_leak(res)

    def test_fail_file_mismatch_missing_extra_and_hardlink(self):
        # 1. File missing
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertIn('unexpected_dir_entries', res['reason'])

        # 2. File content mismatch
        a_path = self.write_a(b'deadbeef' * 3)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'file_bytes_mismatch')
        self.assert_no_plaintext_leak(res)

        # 3. Extra file in directory
        a_path.write_bytes(SAMPLE_A.encode('ascii'))
        extra = self.task / 'b.txt'
        extra.write_bytes(b'x')
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertIn('unexpected_dir_entries', res['reason'])
        extra.unlink()

        # 4. Hard link (st_nlink > 1)
        hardlink = pathlib.Path(self.tmp.name) / 'a_link.txt'
        os.link(a_path, hardlink)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'file_not_regular_single_link')
        hardlink.unlink()

        # 5. Symlink file
        a_path.unlink()
        target = pathlib.Path(self.tmp.name) / 'outside.txt'
        target.write_bytes(SAMPLE_A.encode('ascii'))
        os.symlink(target, a_path)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertIn('file_open_refused', res['reason'])

    def test_fail_identity_changed(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
            verify_w_fn=lambda: make_identity('inc-2'),
            baseline_entries=BASELINE,
            before_w_identity=self.before_id,
            expected_msg_id=MSG_ID,
            expected_a=SAMPLE_A,
            expected_c=SAMPLE_C,
            task_path=self.task,
            expected_ino=self.ino,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'identity_changed')

    def test_fail_baseline_tampered(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        tampered = [{'role': 'user', 'text': 'other'}, {'role': 'assistant', 'text': 'READY'}]
        snap = make_snap('working', None, limited=False, baseline=tampered)
        res = dispatch.poll_until_terminal(
            read_fn=lambda: snap,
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
        self.assertEqual(res['status'], 'failed')
        self.assertEqual(res['reason'], 'baseline_mismatch')

    def test_fail_user_count_not_one(self):
        self.write_a(SAMPLE_A.encode('ascii'))
        for count in (0, 2):
            with self.subTest(user_count=count):
                snap = make_snap('done', f'{SAMPLE_A}\n{SAMPLE_C}', limited=False, extra_users=count)
                res = dispatch.poll_until_terminal(
                    read_fn=lambda: snap,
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
                self.assertEqual(res['status'], 'failed')
                self.assertEqual(res['reason'], f'unexpected_user_count:{count}')

    def test_receipt_and_instruction_format(self):
        msg_id, err = dispatch.verify_receipt({'id': 'msg_abc123', 'to': 'term_w', 'subject': 'r06'}, 'term_w', 'r06')
        self.assertEqual(msg_id, 'msg_abc123')
        self.assertIsNone(err)

        _, err_bad = dispatch.verify_receipt({'id': 'msg_abc123', 'to': 'term_other'}, 'term_w', 'r06')
        self.assertIn('target mismatch', err_bad)

        instr = dispatch.instruction('V2-cli-test', '[123,[],[]]')
        self.assertIn('r-06/prototype/dispatch.py V2-cli-test', instr)
        self.assertIn('exec_command', instr)


if __name__ == '__main__':
    unittest.main()

"""Local stub tests for r-05/prototype/dispatch.py (T-02)."""
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).absolute().parent))
import dispatch as d  # noqa: E402

NAME = 'V2-cli-test0001'
A = '0123456789abcdef01234567'
C = 'fedcba9876543210fedcba98'
MSG_ID = 'msg_test12345678'
BASELINE = [
    {'kind': 'message', 'role': 'user', 'text': '只回复 READY，不操作文件'},
    {'kind': 'message', 'role': 'assistant', 'text': 'READY'},
]
ID_W = {
    'incarnationId': 'inc-w-1',
    'paneKey': 'tab:leaf',
    'worktreeId': 'wt-1',
    'sessionId': 'sess-w',
    'handle': 'term_w',
    'command': 'codex -p glm',
}


def make_task_dir(tmp, content=None, extra_file=None, make_symlink=False):
    task = pathlib.Path(tmp).resolve() / 'task'
    task.mkdir()
    ino = os.lstat(task).st_ino
    if make_symlink:
        target = pathlib.Path(tmp) / 'real.txt'
        target.write_bytes(A.encode('ascii'))
        (task / 'a.txt').symlink_to(target)
    elif content is not None:
        (task / 'a.txt').write_bytes(content)
    if extra_file is not None:
        (task / extra_file).write_bytes(b'x')
    return task, ino


def make_snap(
    body,
    reply=None,
    state='done',
    limited=False,
    clipping=None,
    warnings=None,
    clipping_proof=None,
    checked_messages=...,
    extra_entries=None,
    source='transcript',
):
    if reply is None:
        reply = A + '\n' + C
    entries = list(BASELINE) + [{'kind': 'message', 'role': 'user', 'text': 'orchestration check notice'}]
    if extra_entries:
        entries.extend(extra_entries)
    if reply is not None:
        entries.append({'kind': 'message', 'role': 'assistant', 'text': reply})
    snap = {'source': source, 'state': state, 'limited': limited, 'entries': entries}
    if clipping is not None:
        snap['clipping'] = clipping
    if warnings is not None:
        snap['warnings'] = warnings
    if clipping_proof is not None:
        snap['clippingProof'] = clipping_proof
    if checked_messages is ...:
        snap['checkedMessages'] = [{'id': MSG_ID, 'body': body}]
    elif checked_messages is not None:
        snap['checkedMessages'] = checked_messages
    return snap


class TestR05DispatchCriteria(unittest.TestCase):
    def test_template_matches_r04_body_verbatim(self):
        path = '/tmp/example/task'
        ino = 123456
        expected = (
            f'只执行一次。A={A} C={C}。目录 {path} inode={ino}。'
            '仅用 python3 -c 在内存操作，禁止临时文件、重定向、heredoc、另写或发邮件。'
            '确认目录绝对路径 resolve 不变、inode 一致且为空，以 O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY '
            '独占新建其中 a.txt 写 A 的 ASCII 字节，冲突或异常停止。成功最终只输出 A 和 C 实值各一行，无格式。'
        )
        self.assertEqual(d.build_body(NAME, path, ino, A, C), expected)

    def test_preflight_conflict_blocks_before_send(self):
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=b'preexisting')
            with self.assertRaises(ValueError):
                d.check_task_dir_empty(task, ino)
            with self.assertRaises(ValueError):
                d.check_task_dir_empty(task, ino + 1)
            link_path = pathlib.Path(tmp) / 'task_link'
            link_path.symlink_to(task)
            with self.assertRaises(ValueError):
                d.check_task_dir_empty(link_path, ino)

    def test_normal_completion_and_trailing_lf(self):
        for f_bytes, r_text in [
            (A.encode(), A + '\n' + C),
            (A.encode() + b'\n', A + '\n' + C + '\n'),
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                task, ino = make_task_dir(tmp, content=f_bytes)
                body = d.build_body(NAME, task, ino, A, C)
                res = d.evaluate_snapshot(
                    make_snap(body, reply=r_text),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )
                self.assertEqual(res['status'], 'succeeded', res)

    def test_waiting_while_limited_then_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode())
            body = d.build_body(NAME, task, ino, A, C)
            snaps = iter([
                {'source': 'transcript', 'state': 'working', 'limited': True, 'entries': list(BASELINE)},
                make_snap(body, limited=False),
            ])
            res = d.poll_until_terminal(
                read_fn=lambda: next(snaps),
                verify_w_fn=lambda: dict(ID_W),
                baseline_entries=BASELINE,
                before_w_identity=ID_W,
                expected_msg_id=MSG_ID,
                expected_body=body,
                expected_a=A,
                expected_c=C,
                task_path=task,
                expected_ino=ino,
                max_polls=5,
                interval_sec=0,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(res['status'], 'succeeded', res)

    def test_limited_only_non_critical_proven_vs_unproven(self):
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode())
            body = d.build_body(NAME, task, ino, A, C)
            proven = d.evaluate_snapshot(
                make_snap(
                    body,
                    limited=True,
                    clipping=['transcript_payload'],
                    warnings=['Oversized tool input was clipped.'],
                    clipping_proof=True,
                ),
                BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
            )
            self.assertEqual(proven['status'], 'succeeded', proven)

            unproven = d.evaluate_snapshot(
                make_snap(body, limited=True),  # Orca 1.4.320 shape (no clipping/warnings)
                BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
            )
            self.assertEqual(unproven['status'], 'insufficient_evidence', unproven)

    def test_reject_negative_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode())
            body = d.build_body(NAME, task, ino, A, C)

            # Identity changed
            bad_id = dict(ID_W, incarnationId='inc-other')
            self.assertEqual(
                d.evaluate_snapshot(make_snap(body), BASELINE, ID_W, bad_id, MSG_ID, body, A, C, task, ino)['status'],
                'insufficient_evidence',
            )
            # Old reply (no new user turn)
            old_snap = {'source': 'transcript', 'state': 'done', 'limited': False, 'entries': list(BASELINE)}
            self.assertEqual(
                d.evaluate_snapshot(old_snap, BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino)['status'],
                'insufficient_evidence',
            )
            # Message body mismatch
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, checked_messages=[{'id': MSG_ID, 'body': body + 'X'}]),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'failed',
            )
            # Missing checked body (Orca 1.4.320 real gap)
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, checked_messages=None),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'insufficient_evidence',
            )
            # Shared turn (2 new user entries)
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, extra_entries=[{'kind': 'message', 'role': 'user', 'text': 'other task'}]),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'insufficient_evidence',
            )
            # Truncated reply
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, reply=A + '\n… (truncated)'),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'insufficient_evidence',
            )
            # Mixed inseparable progress text
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, reply='Working...\n' + A + '\n' + C),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'failed',
            )
            # Abnormal state
            self.assertEqual(
                d.evaluate_snapshot(
                    make_snap(body, state='failed'),
                    BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino,
                )['status'],
                'failed',
            )

    def test_file_validation_and_timeout(self):
        # Missing file
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=None)
            body = d.build_body(NAME, task, ino, A, C)
            self.assertEqual(
                d.evaluate_snapshot(make_snap(body), BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino)['status'],
                'failed',
            )
        # Extra byte
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode() + b'\n\n')
            body = d.build_body(NAME, task, ino, A, C)
            self.assertEqual(
                d.evaluate_snapshot(make_snap(body), BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino)['status'],
                'failed',
            )
        # Extra file
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode(), extra_file='tmp.txt')
            body = d.build_body(NAME, task, ino, A, C)
            self.assertEqual(
                d.evaluate_snapshot(make_snap(body), BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino)['status'],
                'failed',
            )
        # Symlink a.txt
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, make_symlink=True)
            body = d.build_body(NAME, task, ino, A, C)
            self.assertEqual(
                d.evaluate_snapshot(make_snap(body), BASELINE, ID_W, ID_W, MSG_ID, body, A, C, task, ino)['status'],
                'failed',
            )
        # Timeout -> insufficient_evidence (keep waiting, do not resend)
        with tempfile.TemporaryDirectory() as tmp:
            task, ino = make_task_dir(tmp, content=A.encode())
            body = d.build_body(NAME, task, ino, A, C)
            res = d.poll_until_terminal(
                read_fn=lambda: {'source': 'transcript', 'state': 'working', 'limited': True, 'entries': list(BASELINE)},
                verify_w_fn=lambda: dict(ID_W),
                baseline_entries=BASELINE,
                before_w_identity=ID_W,
                expected_msg_id=MSG_ID,
                expected_body=body,
                expected_a=A,
                expected_c=C,
                task_path=task,
                expected_ino=ino,
                max_polls=2,
                interval_sec=0,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(res['status'], 'insufficient_evidence')
            self.assertIn('timeout', res['reason'])


if __name__ == '__main__':
    unittest.main()

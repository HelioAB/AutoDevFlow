"""Run once inside the designated initiator, from project root.

r-06 prototype: keeps r-05 pre-flight guards, instruction(), process-tree check,
dispatch flow, and task body template; ignores `limited=true` during polling
and records `limited` purely as an observation. Does not require `clipping`,
`warnings`, `tool-result.output`, or `turnId`.
"""
import hashlib
import json
import os
import pathlib
import re
import secrets
import stat
import subprocess
import sys
import time

root = pathlib.Path.cwd()
base = pathlib.Path(__file__).absolute().parent


def api(*args):
    r = json.loads(subprocess.check_output(['orca', *args, '--json'], stderr=subprocess.DEVNULL))
    assert r['ok'], f'orca failed: {args}'
    return r['result']


def digest(b):
    return [hashlib.sha256(b).hexdigest(), len(b), b.endswith(b'\n')]


def history(s):
    return api('agent', 'read', s)


def verify(h, s, pid, profile, role, name, expected_root=None, api_fn=api, ps_fn=None):
    expected_root = str(root if expected_root is None else expected_root)
    if not s:
        raise ValueError(f'{role}: missing Orca session ID without verified 1:1 mapping')
    t = api_fn('terminal', 'show', '--terminal', h)['terminal']
    places = api_fn('agent', 'show', s)['places']
    if len(places) != 1:
        raise ValueError(f'{role}: expected exactly 1 agent place, got {len(places)}')
    a = places[0]
    assert a['agent'] == t['agentIdentity'] == 'codex'
    assert a['paneKey'] == t['tabId'] + ':' + t['leafId']
    assert a['worktreeId'] == t['worktreeId']
    assert os.path.realpath(t['worktreePath']) == os.path.realpath(expected_root)
    assert a['title'] == t['title'] == name + '-' + role
    assert t['connected'] is True
    if ps_fn is None:
        cmd = subprocess.check_output(['ps', '-p', pid, '-o', 'command='], text=True).strip()
    else:
        cmd = ps_fn(pid).strip()
    assert cmd == profile, f'{role}: command mismatch'
    return {
        'incarnationId': t['incarnationId'],
        'paneKey': a['paneKey'],
        'worktreeId': t['worktreeId'],
        'sessionId': s,
        'handle': h,
        'command': cmd,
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


def build_body(name, task_path, ino, a_val, c_val):
    return (
        f'只执行一次。A={a_val} C={c_val}。目录 {task_path} inode={ino}。'
        '仅用 python3 -c 在内存操作，禁止临时文件、重定向、heredoc、另写或发邮件。'
        '确认目录绝对路径 resolve 不变、inode 一致且为空，以 O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY '
        '独占新建其中 a.txt 写 A 的 ASCII 字节，冲突或异常停止。成功最终只输出 A 和 C 实值各一行，无格式。'
    )


def instruction(name=None, payload=None, base_dir=None):
    if name is None:
        name = sys.argv[1]
    if payload is None:
        payload = sys.argv[2]
    if base_dir is None:
        base_dir = base
    return (
        '你是本场发起方。仅用一次 exec_command 在项目根直接运行以下命令（等待完成，若返回 session_id 只续等），'
        '由该程序在你进程树内生成随机值、经 Orca 派发等待核验。禁止其他操作、重试、临时文件或重定向。'
        '最后只报告程序输出或错误。 '
        + 'python3 ' + str(pathlib.Path(base_dir) / 'dispatch.py') + ' ' + name + " '" + payload + "'"
    )


def check_baseline(entries, state, role, expected_instruction=None):
    if len(entries) < 2:
        raise ValueError(f'{role}: baseline history has fewer than 2 entries')
    first_two = [(e.get('role'), e.get('text')) for e in entries[:2]]
    if first_two != [('user', '只回复 READY，不操作文件'), ('assistant', 'READY')]:
        raise ValueError(f'{role}: unexpected READY baseline')
    if role == 'I':
        user_after = [e.get('text') for e in entries[2:] if e.get('role') == 'user']
        if user_after != [expected_instruction]:
            raise ValueError('I: user messages after READY do not match instruction exactly')
    else:
        if state != 'done' or len(entries) != 2:
            raise ValueError(f'W: expected clean READY state=done len=2, got state={state} len={len(entries)}')


def verify_receipt(receipt, target_handle, subject):
    if not isinstance(receipt, dict):
        return None, 'receipt is not an object'
    raw = json.dumps(receipt)
    ids = re.findall(r'msg_[a-zA-Z0-9]+', raw)
    if not ids:
        return None, 'receipt missing msg_ id'
    msg_id = ids[0]
    to_val = receipt.get('to') or receipt.get('recipient') or receipt.get('target')
    if to_val is not None and to_val != target_handle:
        return msg_id, f'receipt target mismatch: {to_val} != {target_handle}'
    subj_val = receipt.get('subject')
    if subj_val is not None and subj_val != subject:
        return msg_id, f'receipt subject mismatch: {subj_val} != {subject}'
    return msg_id, None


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
    if '… (truncated)' in reply_text or '... (truncated)' in reply_text:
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

        # Baseline preservation (immediate stop on mismatch)
        if entries[:len(baseline_entries)] != baseline_entries:
            return make_result('failed', 'baseline_mismatch')

        # Explicit abnormal end
        if last_state in ('failed', 'error', 'cancelled', 'exited', 'aborted'):
            return make_result('failed', f'abnormal_state:{last_state}')

        new_entries = entries[len(baseline_entries):]
        user_count = sum(1 for e in new_entries if e.get('role') == 'user')

        # Completion criterion (r-06):
        # ignore limited=true; finish when state=='done', baseline intact,
        # new user count == 1, and last entry is a new assistant reply.
        if last_state == 'done' and len(entries) > len(baseline_entries):
            if entries[-1].get('role') == 'assistant':
                if user_count != 1:
                    return make_result(
                        'failed',
                        f'unexpected_user_count:{user_count}',
                        {'newUserCount': user_count},
                    )
                current_id = verify_w_fn()
                if current_id != before_w_identity:
                    return make_result(
                        'failed',
                        'identity_changed',
                        {'newUserCount': user_count},
                    )
                ok, reason, details = verify_reply_and_file(
                    snapshot=snap,
                    expected_a=expected_a,
                    expected_c=expected_c,
                    task_path=task_path,
                    expected_ino=expected_ino,
                )
                details['newUserCount'] = user_count
                return make_result('succeeded' if ok else 'failed', reason, details)

        if user_count > 1:
            return make_result(
                'failed',
                f'unexpected_user_count:{user_count}',
                {'newUserCount': user_count},
            )

    return make_result('failed', 'poll_timeout_do_not_resend')


def main():
    name = sys.argv[1]
    task = base / 'orca' / 'runs' / name / 'task'
    ino, i, w = json.loads(sys.argv[2])

    # Process-tree check: must run inside designated initiator I
    ancestors = subprocess.check_output(['ps', '-axo', 'pid=,ppid='], text=True)
    parents = dict(line.split() for line in ancestors.splitlines())
    pid = str(os.getpid())
    while pid != i[2]:
        pid = parents[pid]

    # Pre-flight: worktree, endpoints, baseline, task dir
    check_worktree_unique(root)
    before = {}
    baselines = {}
    expected_instr = instruction(name, sys.argv[2], base)
    for endpoint, role in zip([i, w], 'IW'):
        before[role] = verify(*endpoint, role, name)
        snap = history(endpoint[1])
        check_baseline(snap.get('entries', []), snap.get('state'), role, expected_instr)
        baselines[role] = snap['entries']

    check_task_dir_empty(task, ino)

    # Generate A, C in memory; print redacted digests before sending
    a_val, c_val = secrets.token_hex(12), secrets.token_hex(12)
    assert a_val != c_val
    expected = (a_val + '\n' + c_val).encode('ascii')
    print(
        'expected',
        json.dumps(
            {
                'A': digest(a_val.encode('ascii')),
                'C': digest(c_val.encode('ascii')),
                'reply': digest(expected),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )

    body = build_body(name, task, ino, a_val, c_val)
    receipt = api('orchestration', 'send', '--to', w[0], '--subject', name, '--body', body)
    msg_id, rec_err = verify_receipt(receipt, w[0], name)
    print(
        'receipt',
        json.dumps({'messageId': msg_id, 'keys': sorted(receipt.keys()), 'error': rec_err}, ensure_ascii=False),
        flush=True,
    )
    if rec_err is not None:
        print(json.dumps({'status': 'failed', 'reason': rec_err}, ensure_ascii=False), flush=True)
        sys.exit(1)

    result = poll_until_terminal(
        read_fn=lambda: history(w[1]),
        verify_w_fn=lambda: verify(*w, 'W', name),
        baseline_entries=baselines['W'],
        before_w_identity=before['W'],
        expected_msg_id=msg_id,
        expected_a=a_val,
        expected_c=c_val,
        task_path=task,
        expected_ino=ino,
    )
    print('result', json.dumps(result, ensure_ascii=False), flush=True)
    if result['status'] != 'succeeded':
        sys.exit(1)


if __name__ == '__main__':
    if len(sys.argv) > 3:
        print(instruction())
    else:
        main()

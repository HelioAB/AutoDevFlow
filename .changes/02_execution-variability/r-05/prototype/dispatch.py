"""Run once inside the designated initiator, from project root.

r-05 prototype: keeps r-04 instruction(), process-tree check, dispatch flow,
and task body template; updates retrieval/verification criteria per T-01/T-02.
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
    r = api('agent', 'read', s)
    return r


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


NON_CRITICAL_CLIP_WARNINGS = {
    'Oversized tool input was clipped.',
}


def prove_limited_harmless(snapshot):
    """Return (harmless: bool, reason: str).

    Orca 1.4.320 `agent read` strips `clipping` and `warnings` from CLI JSON.
    Without explicit proof that ONLY non-critical tool content was clipped,
    `limited=True` MUST NOT be accepted as safe.
    """
    if not snapshot.get('limited'):
        return True, 'not_limited'
    clipping = snapshot.get('clipping')
    warnings = snapshot.get('warnings')
    non_critical_proof = snapshot.get('clippingProof')
    if not isinstance(clipping, list) or not isinstance(warnings, list):
        return False, 'limited_without_clipping_or_warnings'
    if 'message_limit_or_scan_window' in clipping:
        return False, 'message_window_limited'
    if not warnings:
        return False, 'limited_without_specific_warnings'
    if any(w not in NON_CRITICAL_CLIP_WARNINGS for w in warnings):
        return False, 'potentially_critical_clipping:' + ';'.join(sorted(set(warnings)))
    if non_critical_proof is not True:
        return False, 'non_critical_clipping_not_proven'
    return True, 'only_non_critical_tool_content_clipped'


def extract_final_reply(new_entries):
    """Return (reply_text, err) from entries after baseline.

    Only excludes clearly distinguishable progress/tool records (entries whose
    role is 'tool'/'reasoning', or entries marked kind in ('progress','tool'),
    or tool-only assistant entries with empty text).
    """
    if not new_entries:
        return None, 'no_new_entries'
    # Last entry must be the final assistant reply
    candidates = []
    for e in new_entries:
        role = e.get('role')
        kind = e.get('kind', 'message')
        if role in ('tool', 'reasoning') or kind in ('tool', 'reasoning', 'progress'):
            continue
        if role == 'assistant':
            text = e.get('text', '')
            tools = e.get('tools') or []
            if text == '' and tools:
                continue
            if kind != 'message':
                return None, 'ambiguous_assistant_entry_kind'
            candidates.append(e)
    if not candidates:
        return None, 'no_assistant_reply'
    final_entry = candidates[-1]
    text = final_entry.get('text')
    if not isinstance(text, str) or not text:
        return None, 'empty_final_reply'
    if '… (truncated)' in text or '... (truncated)' in text:
        return None, 'final_reply_truncated'
    # If there are multiple assistant text entries in the same turn, check
    # whether earlier ones are clearly separable progress notes.
    if len(candidates) > 1:
        for prev in candidates[:-1]:
            if prev.get('progress') is not True and not prev.get('tools'):
                return None, 'ambiguous_multiple_assistant_texts'
    return text, None


def verify_checked_body(snapshot, new_entries, expected_msg_id, expected_body):
    """Check whether worker's actual checked message body matches what was sent.

    Orca 1.4.320 `agent read` omits `tool-result` outputs, so this returns
    (False, 'missing_checked_body_in_snapshot') unless the snapshot actually
    exposes a verifiable checked-message payload.
    """
    checked = snapshot.get('checkedMessages')
    if checked is None:
        return False, 'missing_checked_body_in_snapshot'
    if not isinstance(checked, list):
        return False, 'invalid_checked_messages_format'
    matching = [m for m in checked if m.get('id') == expected_msg_id]
    if len(matching) != 1:
        return False, f'checked_message_id_count={len(matching)}'
    if matching[0].get('body') != expected_body:
        return False, 'checked_message_body_mismatch'
    return True, 'checked_body_matched'


def evaluate_snapshot(
    snapshot,
    baseline_entries,
    before_identity,
    current_identity,
    expected_msg_id,
    expected_body,
    expected_a,
    expected_c,
    task_path,
    expected_ino,
    check_file_when_done=True,
):
    """Pure state classifier for a single poll snapshot.

    Returns dict with:
      status: 'waiting' | 'succeeded' | 'failed' | 'insufficient_evidence'
      reason: str
      evidence: dict (redacted; never contains raw A or C)
    """
    evidence = {
        'messageId': expected_msg_id,
        'source': snapshot.get('source'),
        'state': snapshot.get('state'),
        'limited': snapshot.get('limited'),
        'turnId': snapshot.get('turnId'),
    }
    # 1. Identity lock
    if current_identity != before_identity:
        return {'status': 'insufficient_evidence', 'reason': 'identity_changed', 'evidence': evidence}

    # 2. Source check
    if snapshot.get('source') != 'transcript':
        return {'status': 'insufficient_evidence', 'reason': f"unexpected_source:{snapshot.get('source')}", 'evidence': evidence}

    entries = snapshot.get('entries')
    if not isinstance(entries, list):
        return {'status': 'insufficient_evidence', 'reason': 'entries_missing', 'evidence': evidence}

    # 3. Baseline preservation (guards against old/rewritten/truncated history)
    if entries[:len(baseline_entries)] != baseline_entries:
        return {'status': 'insufficient_evidence', 'reason': 'baseline_mismatch', 'evidence': evidence}

    new_entries = entries[len(baseline_entries):]
    state = snapshot.get('state')

    # 4. Explicit abnormal end
    if state in ('failed', 'error', 'cancelled', 'exited', 'aborted'):
        return {'status': 'failed', 'reason': f'abnormal_state:{state}', 'evidence': evidence}

    # 5. Waiting state (even if limited=True, keep polling same request!)
    if state in ('working', None):
        if len(new_entries) > 0:
            user_count = sum(1 for e in new_entries if e.get('role') == 'user')
            if user_count > 1:
                return {'status': 'insufficient_evidence', 'reason': 'shared_turn_multiple_users', 'evidence': evidence}
        return {'status': 'waiting', 'reason': 'still_running_or_state_unknown', 'evidence': evidence}

    if state != 'done':
        return {'status': 'insufficient_evidence', 'reason': f'unknown_state:{state}', 'evidence': evidence}

    # 6. Turn isolation (must be strictly 1 new user entry after baseline)
    user_entries = [e for e in new_entries if e.get('role') == 'user']
    if len(user_entries) == 0:
        return {'status': 'insufficient_evidence', 'reason': 'no_new_user_entry_old_reply', 'evidence': evidence}
    if len(user_entries) > 1:
        return {'status': 'insufficient_evidence', 'reason': 'shared_turn_multiple_users', 'evidence': evidence}

    # 7. Check limited flag proof before trusting terminal done snapshot
    harmless, lim_reason = prove_limited_harmless(snapshot)
    evidence['limitedCheck'] = lim_reason
    if not harmless:
        return {'status': 'insufficient_evidence', 'reason': lim_reason, 'evidence': evidence}

    # 8. Verify worker's actual checked message body matches dispatched body
    body_ok, body_reason = verify_checked_body(snapshot, new_entries, expected_msg_id, expected_body)
    evidence['bodyCheck'] = body_reason
    if not body_ok:
        if body_reason in ('checked_message_body_mismatch', 'checked_message_id_count=0'):
            return {'status': 'failed', 'reason': body_reason, 'evidence': evidence}
        return {'status': 'insufficient_evidence', 'reason': body_reason, 'evidence': evidence}

    # 9. Extract & verify final reply bytes
    reply_text, reply_err = extract_final_reply(new_entries)
    if reply_err is not None:
        return {'status': 'insufficient_evidence', 'reason': reply_err, 'evidence': evidence}

    reply_bytes = reply_text.encode('utf-8')
    expected_bytes = (expected_a + '\n' + expected_c).encode('ascii')
    evidence['expectedReply'] = digest(expected_bytes)
    evidence['actualReply'] = digest(reply_bytes)
    reply_ok = reply_bytes in (expected_bytes, expected_bytes + b'\n')
    evidence['replyMatch'] = reply_ok
    if not reply_ok:
        return {'status': 'failed', 'reason': 'reply_bytes_mismatch', 'evidence': evidence}

    # 10. Verify file exclusively on disk
    if check_file_when_done:
        file_ok, file_reason, file_info = verify_output_file(task_path, expected_ino, expected_a)
        evidence['file'] = file_info
        evidence['fileCheck'] = file_reason
        if not file_ok:
            return {'status': 'failed', 'reason': file_reason, 'evidence': evidence}

    return {'status': 'succeeded', 'reason': 'all_checks_passed', 'evidence': evidence}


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


def poll_until_terminal(
    read_fn,
    verify_w_fn,
    baseline_entries,
    before_w_identity,
    expected_msg_id,
    expected_body,
    expected_a,
    expected_c,
    task_path,
    expected_ino,
    max_polls=120,
    interval_sec=2.0,
    sleep_fn=time.sleep,
):
    last = None
    for _ in range(max_polls):
        sleep_fn(interval_sec)
        snap = read_fn()
        current_id = verify_w_fn()
        res = evaluate_snapshot(
            snapshot=snap,
            baseline_entries=baseline_entries,
            before_identity=before_w_identity,
            current_identity=current_id,
            expected_msg_id=expected_msg_id,
            expected_body=expected_body,
            expected_a=expected_a,
            expected_c=expected_c,
            task_path=task_path,
            expected_ino=expected_ino,
        )
        last = res
        if res['status'] != 'waiting':
            return res
    return {
        'status': 'insufficient_evidence',
        'reason': 'poll_timeout_keep_waiting_do_not_resend',
        'evidence': last['evidence'] if last else {'messageId': expected_msg_id},
    }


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
        print(json.dumps({'status': 'insufficient_evidence', 'reason': rec_err}, ensure_ascii=False), flush=True)
        sys.exit(2)

    result = poll_until_terminal(
        read_fn=lambda: history(w[1]),
        verify_w_fn=lambda: verify(*w, 'W', name),
        baseline_entries=baselines['W'],
        before_w_identity=before['W'],
        expected_msg_id=msg_id,
        expected_body=body,
        expected_a=a_val,
        expected_c=c_val,
        task_path=task,
        expected_ino=ino,
    )
    print('result', json.dumps(result, ensure_ascii=False), flush=True)
    if result['status'] != 'succeeded':
        sys.exit(2 if result['status'] == 'insufficient_evidence' else 1)


if __name__ == '__main__':
    if len(sys.argv) > 3:
        print(instruction())
    else:
        main()

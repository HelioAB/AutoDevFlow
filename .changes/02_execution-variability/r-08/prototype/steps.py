"""One input line per DS decision. No automatic dispatch, retries or chaining."""
import json
import os
import secrets
import sys
import time

import evidence
from managed import BASE, Managed, Stop, old, require, usage
from materials import Directory, command, instruction


class Trial:
    def __init__(self, root, adapter=Managed, polls=15, interval=2):
        self.start = time.monotonic()
        self.polls, self.interval = polls, interval
        self.name = 'r08-' + secrets.token_hex(6)
        require(root.resolve() == root, 'linked runs')
        root.mkdir(parents=True, exist_ok=True)
        self.run = Directory(root / self.name)
        self.logfile = os.fdopen(os.open('record.md', os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                         0o600, dir_fd=self.run.fd), 'w')
        self.dirs = {}
        self.files = {}
        self.workers = {}
        self.ids = set()
        self.turn_ids = set()
        self.values = ()
        self.next = 'launch impl'
        self.log('open', path=str(self.run.path), inode=self.run.key, time=time.time())
        try:
            self.io = adapter(self.log)
        except Exception as exc:
            self.log('stop', reason=str(exc) if isinstance(exc, Stop) else type(exc).__name__)
            self.close()
            raise

    def close(self):
        self.logfile.close()
        for directory in [*self.dirs.values(), self.run]:
            directory.close()

    def log(self, event, **fields):
        row = dict(event=event, elapsed=round(time.monotonic()-self.start, 3), **fields)
        print(json.dumps(row, ensure_ascii=False), file=self.logfile, flush=True)

    def step(self, line):
        try:
            require(line == self.next and line not in ('stop', 'complete'), 'order')
            self.run.check(['record.md', *self.dirs])
            self.log('request', operation=line)
            op, *args = line.split()
            getattr(self, op)(*args)
            status = 'pending' if self.next == 'wait' and op == 'wait' else 'ok'
            result = dict(status=status, run=self.name, next=self.next)
        except Exception as exc:
            self.next = 'stop'
            reason = str(exc) if isinstance(exc, Stop) else type(exc).__name__
            result = dict(status='stop', run=self.name, reason=reason)
        self.log('result', **result)
        return result

    def launch(self, role):
        label = self.name + '-' + role
        target, snap, rows = self.io.launch(label)
        for other, *_ in self.workers.values():
            for field in ('nativeSessionId', 'sessionId', 'handle', 'pid', 'paneKey', 'incarnationId'):
                require(other[field] != target[field], 'worker reuse')
        uid = evidence.ready(snap, rows, self.values)
        require(uid not in self.turn_ids, 'READY reused')
        self.turn_ids.add(uid)
        self.workers[role] = target, label, snap['entries'], rows
        self.log('READY', role=role, turn=uid, initialHistory='clean', **usage(rows))
        self.next = 'send ' + role

    def read(self):
        target, label, baseline, rows = self.worker
        snap, current = self.io.read(label, target)
        require(current[:len(rows)] == rows, 'native prefix')
        require(snap['state'] in ('done', 'working'), 'abnormal state')
        self.log('read', limited=snap['limited'], state=snap['state'])
        return snap, current

    def artifact(self, role):
        name = 'a.txt' if role == 'impl' else 'fixed.txt'
        stamp = self.dirs[role].file(name, self.values[0])
        require(self.files.setdefault(role, stamp) == stamp, 'artifact drift')
        self.log('artifact', name=name, stamp=stamp)

    def send(self, phase):
        self.role = 'review' if phase == 'review' else 'impl'
        self.worker = self.workers[self.role]
        target, label, baseline, rows = self.worker
        if phase == 'impl':
            self.values = secrets.token_hex(12), secrets.token_hex(12)
            require(len(set(self.values)) == 2, 'collision')
        else:
            self.artifact('impl')
        if phase != 'review':
            self.dirs[phase] = Directory(self.run.path / phase)
        self.directory = self.dirs['impl' if phase == 'review' else phase]
        subject = self.name + '-' + phase
        body = instruction(self.directory, phase, *self.values)
        if phase != 'impl':
            require(all(v not in body for v in self.values), 'leak')
        snap, current = self.read()
        require(snap['state'] == 'done' and snap['source'] == 'transcript'
                and snap['entries'] == baseline and current == rows, 'baseline changed')
        if phase != 'review':
            self.directory.check([])
        else:
            self.artifact('impl')
        self.log('intent', subject=subject, handle=target['handle'], session=target['sessionId'],
                 baseline=len(baseline), nativeLines=len(rows), directory=self.directory.key)
        receipt = self.io.send(target, subject, body)
        mid, err = old.verify_mail_receipt(receipt, target['handle'], subject)
        if isinstance(receipt, dict):
            warnings = receipt.get('warnings') or []
            self.log('receipt', recognized=not err, idMatches=bool(mid and receipt.get('messageId') == mid),
                     error=bool(receipt.get('error')), warningCount=len(warnings))
        require(not err and mid not in self.ids and receipt.get('messageId') == mid
                and not receipt.get('error') and isinstance(warnings, list), 'receipt')
        self.ids.add(mid)
        self.request = dict(id=mid, subject=subject, body=body, phase=phase)
        self.log('sent', message=mid, subject=subject)
        self.next = 'wait'

    def wait(self):
        target, _, baseline, _ = self.worker
        for _ in range(self.polls):
            time.sleep(self.interval)
            snap, rows = self.read()
            if evidence.progress(snap, baseline, target['handle']):
                self.completed = snap['entries'], rows
                self.next = 'fetch'
                return

    def fetch(self):
        snap, rows = self.read()
        require(snap['state'] == 'done' and snap['source'] == 'transcript'
                and (snap['entries'], rows) == self.completed, 'fetch drift')
        self.answer = snap['entries'][-1]['text']
        self.log('fetched', bytes=len(self.answer.encode()), message=self.request['id'])
        self.next = 'verify'

    def verify(self):
        target, label, _, prefix = self.worker
        entries, rows = self.completed
        turn, = evidence.turns(rows[len(prefix):])
        require(turn['id'] not in self.turn_ids, 'shared turn')
        phase = self.request['phase']
        a, c = self.values
        if phase == 'review':
            require(c not in json.dumps(rows), 'review leak')
            for row in rows[len(prefix):]:
                payload = row['payload']
                if payload.get('type') == 'function_call_output' and a in payload['output']:
                    require(payload == turn['items'][-2], 'unexpected source')
                if payload.get('type') == 'message' and payload['role'] != 'assistant':
                    require(a not in json.dumps(payload), 'review input leak')
        evidence.verify(turn, self.request, self.io.ds['handle'], target['handle'],
                        command(self.directory, phase, a), self.answer, a, c)
        self.artifact('impl')
        if phase == 'fix':
            self.artifact('fix')
        self.run.check(['record.md', *self.dirs])
        self.turn_ids.add(turn['id'])
        self.workers[self.role] = target, label, entries, rows
        self.log('verified', turn=turn['id'], durationMs=turn['duration'], message=self.request['id'],
                 checks=1, retries=0, **usage(rows[len(prefix):]))
        self.next = {'impl': 'launch review', 'review': 'send fix', 'fix': 'complete'}[phase]


def main():
    try:
        trial = Trial(BASE / 'orca/runs')
    except Exception as exc:
        print(json.dumps(dict(status='stop', reason=str(exc) if isinstance(exc, Stop)
                              else type(exc).__name__)))
        return 1
    try:
        print(json.dumps(dict(status='ok', run=trial.name)), flush=True)
        for line in sys.stdin:
            if line.strip() == 'quit':
                break
            result = trial.step(line.strip())
            print(json.dumps(result), flush=True)
            if result['status'] == 'stop':
                return 1
    finally:
        trial.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

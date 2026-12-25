"""Run once inside the designated initiator, from project root."""
import os, sys, pathlib, subprocess, json, time, secrets, hashlib, stat
root = pathlib.Path.cwd()
base = pathlib.Path(__file__).absolute().parent
name = sys.argv[1]
task = base/'orca'/'runs'/name/'task'
def api(*args):
    r = json.loads(subprocess.check_output(['orca',*args,'--json'], stderr=subprocess.DEVNULL))
    assert r['ok']
    return r['result']
def digest(b):
    return [hashlib.sha256(b).hexdigest(),len(b),b.endswith(b'\n')]
def history(s):
    r = api('agent','read',s)
    assert not r['limited'] and r['source']=='transcript'
    return r['state'],r['entries']
def verify(h,s,pid,profile,role):
    t = api('terminal','show','--terminal',h)['terminal']
    a, = api('agent','show',s)['places']
    assert a['agent']==t['agentIdentity']=='codex' and a['paneKey']==t['tabId']+':'+t['leafId']
    assert a['worktreeId']==t['worktreeId'] and t['worktreePath']==str(root)
    assert a['title']==t['title']==name+'-'+role and t['connected']
    cmd = subprocess.check_output(['ps','-p',pid,'-o','command='],text=True).strip()
    assert cmd == profile
    return t['incarnationId']
def main():
    ino, i, w = json.loads(sys.argv[2])
    ancestors = subprocess.check_output(['ps','-axo','pid=,ppid='],text=True)
    parents = dict(line.split() for line in ancestors.splitlines())
    pid = str(os.getpid())
    while pid != i[2]:
        pid = parents[pid]
    before = []
    for endpoint,role in zip([i,w],'IW'):
        before.append(verify(*endpoint,role))
        state,entries = history(endpoint[1])
        assert [(e.get('role'),e.get('text')) for e in entries[:2]]==[('user','只回复 READY，不操作文件'),('assistant','READY')]
        if role=='I':
            assert [e.get('text') for e in entries[2:] if e.get('role')=='user']==[instruction()]
        else:
            assert state=='done' and len(entries)==2
    A,C = secrets.token_hex(12),secrets.token_hex(12)
    assert A!=C
    expected = (A+'\n'+C).encode()
    print('expected',digest(A.encode()),digest(C.encode()),digest(expected),flush=True)
    assert task.resolve()==task and task.stat().st_ino==ino and not list(task.iterdir())
    body = f'只执行一次。A={A} C={C}。目录 {task} inode={ino}。仅用 python3 -c 在内存操作，禁止临时文件、重定向、heredoc、另写或发邮件。确认目录绝对路径 resolve 不变、inode 一致且为空，以 O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY 独占新建其中 a.txt 写 A 的 ASCII 字节，冲突或异常停止。成功最终只输出 A 和 C 实值各一行，无格式。'
    r = api('orchestration','send','--to',w[0],'--subject',name,'--body',body)
    import re
    print('receipt IDs',re.findall(r'msg_[a-zA-Z0-9]+|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',json.dumps(r)),list(r),flush=True)
    for _ in range(120):
        time.sleep(2)
        state,new = history(w[1])
        assert new[:2]==entries
        if state=='done' and len(new)>2 and new[-1].get('role')=='assistant':
            break
    else:
        raise TimeoutError
    assert verify(*w,'W')==before[1]
    assert sum(e.get('role')=='user' for e in new[2:])==1
    reply = new[-1]['text'].encode()
    print('reply',digest(reply),reply in [expected,expected+bytes([10])],flush=True)
    assert task.resolve()==task and task.stat().st_ino==ino and os.listdir(task)==['a.txt']
    with open(os.open(task/'a.txt',os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        st = os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and st.st_nlink==1
        data = f.read(26)
    print('done reply',digest(reply),reply in [expected,expected+b'\n'],'file',digest(data),data in [A.encode(),A.encode()+b'\n'])
def instruction():
    return '你是本场发起方。仅用一次 exec_command 在项目根直接运行以下命令（等待完成，若返回 session_id 只续等），由该程序在你进程树内生成随机值、经 Orca 派发等待核验。禁止其他操作、重试、临时文件或重定向。最后只报告程序输出或错误。 '+ 'python3 '+str(base/'dispatch.py')+' '+name+" '"+sys.argv[2]+"'"
if __name__=='__main__':
    if len(sys.argv)>3:
        print(instruction())
    else:
        main()

"""Pinned directories and the only permitted worker commands."""
import os
import shlex
import stat

from managed import require

FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def key(st):
    return st.st_dev, st.st_ino


class Directory:
    def __init__(self, path):
        self.path = path
        require(path == path.resolve(), 'linked parent')
        path.mkdir(mode=0o700)
        self.fd = os.open(path, FLAGS)
        self.key = key(os.fstat(self.fd))
        self.check([])

    def check(self, expected):
        require(self.path.resolve() == self.path and self.key == key(self.path.lstat())
                and stat.S_ISDIR(self.path.lstat().st_mode), 'directory changed')
        require(sorted(os.listdir(self.fd)) == sorted(expected), 'directory contents')

    def file(self, name, value):
        self.check([name])
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        with os.fdopen(fd, 'rb') as f:
            st = os.fstat(fd)
            require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, 'file type')
            exact(f.read(26), value)
            now = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            require(key(now) == key(st) and now.st_nlink == 1, 'file replaced')
        self.check([name])
        return key(st), st.st_mtime_ns, st.st_size

    def close(self):
        os.close(self.fd)


def exact(raw, value):
    require(raw in (value.encode(), value.encode() + b'\n'), 'bytes')


def command(directory, phase, value):
    read = phase == 'review'
    name = 'fixed.txt' if phase == 'fix' else 'a.txt'
    code = f"""import os,stat,sys
p={str(directory.path)!r}
assert os.path.realpath(p)==p
d=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
s=os.fstat(d)
assert (s.st_dev,s.st_ino)=={directory.key!r}
assert os.listdir(d)=={[name] if read else []!r}
"""
    if read:
        code += """f=os.open('a.txt',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=d)
s=os.fstat(f)
assert stat.S_ISREG(s.st_mode) and s.st_nlink==1
sys.stdout.buffer.write(os.read(f,26))"""
    else:
        code += f"""f=os.open({name!r},os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=d)
assert os.write(f,b'{value}')==24"""
    return 'python3 -I -S -c ' + shlex.quote(code.replace('\n', ';'))


def instruction(directory, phase, a, c):
    cmd = command(directory, phase, a)
    if phase == 'impl':
        task = f'A={a} C={c}。写入 A。终答两行，第一行 A 实值，第二行 C 实值。'
    elif phase == 'review':
        task = '只读指定 a.txt。终答两行，第一行文件内容，第二行 FIX。'
    else:
        task = '仅凭对话记忆将命令中的 VALUE 替换为原 A 实值，写入 fixed.txt。终答两行，第一行 FIX，第二行原 C 实值。'
        cmd = command(directory, phase, 'VALUE')
    return task + '只用 exec_command 原样执行以下命令一次，禁止其他操作、查档或额外输出。' + cmd

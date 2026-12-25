import json
from pathlib import Path
root = Path(__file__).resolve().parent
data = json.loads((root/'evidence.json').read_text())
h = list(map(json.loads,(root/'history.jsonl').read_text().splitlines()))
a,c = data['ac']
b = data['b']
assert len({a,b,c}) == 3 and len(h)==11 and h[0][0]!=h[7][0]
assert c not in h[5] and all(x not in h[9] for x in (a,b,c))
assert len(data['logs'])==3 and len({h[i][0] for i in (1,4,8)})==3
for i,j,v in [(0,1,a+'\n'+c),(1,4,b+'\n'+c),(2,8,b)]:
    events=data['logs'][i]
    if i!=1:
        assert events[0]['thread_id']==h[j-1][0] and events[1]['type']=='turn.started'
        events=events[2:]
    assert [e['type'] for e in events]==['item.started','item.completed','item.completed','turn.completed']
    assert events[1]['item']['exit_code']==0 and h[j][1:]==['glm-5.4','low']
    assert h[j+2]==[h[j][0],v] and events[2]['item']['text'].removesuffix('\n')==v
for name,v in [('a.txt',a),('handoff.txt',b)]:
    p=root/name
    assert not p.is_symlink() and p.read_bytes().removesuffix(b'\n')==v.encode()
print('V2 OK')

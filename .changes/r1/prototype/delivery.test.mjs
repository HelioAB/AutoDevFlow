import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { appendFileSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync,
  readdirSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

// 只模拟 Orca 的 CLI 边界，跑实际排序、校验、恢复和反馈脚本。
function experiment(t) {
  const root = realpathSync(mkdtempSync(join(tmpdir(),'p06-')))
  t.after(()=>rmSync(root,{recursive:true, force:true}))
  const cwd = join(root,'.changes/r1/prototype')
  mkdirSync(cwd,{recursive:true})
  for (const name of ['delivery.mjs','order.mjs','example.md','feedback.mjs']) {
    copyFileSync(join(import.meta.dirname,name),join(cwd,name))
  }
  const dir = join(cwd,'runs/trial')
  const orca = join(root,'orca.mjs')
  writeFileSync(orca, `#!/usr/bin/env node
import {readFileSync, writeFileSync, existsSync, appendFileSync} from 'node:fs'
const [,,group, command, target, prompt] = process.argv
appendFileSync('calls', command+'\\n')
process.chdir('.changes/r1/prototype/runs/trial')
const load = name => JSON.parse(readFileSync(name+'.json'))
const save = (name,obj) => writeFileSync(name+'.json',JSON.stringify(obj))
const n = existsSync('passed.json') ? 3 : existsSync('read1.json') ? 2 : 1
const orcaSessionId = n===3 ? 'reader' : 'writer'
const requestId = 'request'+n
let result
if (group==='worktree') result = {worktree:{path:process.env.ROOT,id:'workspace'}}
if (command==='launch') result = {worktreeId:'workspace',outcome:{kind:'structured',sessionId:orcaSessionId}}
if (command==='send') {
  const entries = n===2 ? load('read1').result.entries : []
  entries.push({role:'user',text:prompt})
  if (n===1) save('plan',{run:'trial',tickets:['T-02','T-03','T-01']})
  if (n===2) writeFileSync('checklist.md',['# 执行清单 · trial','','- [ ] T-02 整理依赖','- [ ] T-03 生成清单','- [ ] T-01 跨会话读回','','交接码 '+load('input').marker].join('\\n'))
  entries.push({role:'assistant',text:n===3 ? readFileSync('checklist.md','utf8') : 'OK'})
  save('history',entries)
  result = {status:'accepted',receipt:{orcaSessionId,requestId,chat:{epoch:'a',fence:1}}}
}
if (command==='wait') result = {orcaSessionId,requestId:target,status:existsSync('timeout-'+n+'-1.json')?'done':'timed_out',turn:process.env.TURN || 'own',outcome:'success'}
if (command==='read') result = {orcaSessionId,state:'done',limited:false,entries:load('history')}
console.log(JSON.stringify({ok:true,result}))
`,{mode:0o755})
  function cli(action, args=[], failure, env={}) {
    const result = spawnSync(process.execPath,['delivery.mjs',action,'trial',...args],
      {cwd, encoding:'utf8', env:{...process.env,ROOT:root,ORCA_CLI_COMMAND:orca,...env}})
    assert.equal(result.status, failure ? 1 : 0, result.stderr)
    if (failure) assert.match(result.stderr, failure)
  }
  const calls = () => readFileSync(join(root,'calls'),'utf8').trim().split('\n')
  return {cli, calls, file:name=>join(dir,name)}
}

test('共享轮次停止派发', t=>{
  const {cli,calls} = experiment(t)
  cli('run',[],/shared/, {TURN:'shared'})
  assert.equal(calls().filter(c=>c==='send').length,1)
})

for (const choice of ['continue','modify']) {
  test('断点和真人反馈 '+choice, t=>{
    const {cli,calls,file} = experiment(t)
    cli('run',[],/ENOENT.*checklist.md/)
    cli('run',[],/EEXIST/)
    cli('resume',[],/ENOENT.*checklist.md/)
    assert.ok(!existsSync(file('launch3.json')))
    renameSync(file('held.md'),file('checklist.md'))
    const send = file('send2.json')
    const receipt = readFileSync(send)
    appendFileSync(send,' ')
    cli('resume',[],/send2/)
    writeFileSync(send,receipt)
    assert.ok(!existsSync(file('passed.json')))
    cli('resume')
    const log = calls()
    assert.equal(log.filter(c=>c==='send').length,3)
    assert.equal(log.filter(c=>c==='wait').length,6)
    cli('resume',[],/等待真人反馈/)
    assert.ok(!existsSync(file('next.json')))
    const note = choice==='continue'?'继续':'补充依赖'
    cli('decide',[choice,note])
    cli('resume')
    const next = JSON.parse(readFileSync(file('next.json')))
    assert.equal(next.step,choice==='continue'?'accepted':'revise-delivery')
    if (choice==='modify') assert.equal(next.instruction,note)
    const snapshot = () => readdirSync(file('')).map(name=>[name,statSync(file(name),{bigint:true}).mtimeNs])
    const before = snapshot()
    cli('resume')
    cli('verify')
    assert.deepEqual(snapshot(),before)
    appendFileSync(file('checklist.md'),'改动')
    cli('verify',[],/改动/)
    assert.deepEqual(calls(),log)
  })
}

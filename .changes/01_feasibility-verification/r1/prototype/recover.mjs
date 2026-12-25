import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const [, , action, run] = process.argv
assert.ok(['run', 'resume', 'verify'].includes(action) && run && /^[a-z0-9-]+$/.test(run),
  '用法 node recover.mjs run|resume|verify 运行名')
const dir = fileURLToPath(new URL('./runs/' + run + '/', import.meta.url))
const file = name => dir + name + '.json'
const load = name => JSON.parse(readFileSync(file(name), 'utf8'))
const save = (name, data) => writeFileSync(file(name), JSON.stringify(data, null, 2) + '\n', {flag:'wx'})
function reuse(mode) {
  execFileSync(process.execPath, [fileURLToPath(new URL('./reuse.mjs', import.meta.url)), mode, run],
    {stdio:'inherit'})
}

// 固定断点之前的输入和回执。只允许修复 result.json。
function upstream() {
  const sends = readdirSync(dir).filter(name => /^send.*\.json$/.test(name)).sort()
  assert.deepEqual(sends, ['send1.json', 'send2.json'])
  const requestIds = [1, 2].map(n => load('send' + n).result.receipt.requestId)
  const names = ['launch', 'send1', 'wait1', 'read1', 'send2', 'wait2', 'read2', 'original', 'plan']
  const hashes = Object.fromEntries(names.map(name =>
    [name, createHash('sha256').update(readFileSync(file(name))).digest('hex')]))
  return {run, step:'check-result', sessionId:load('launch').result.outcome.sessionId, requestIds, hashes}
}

function checkResult() {
  const {marker, salt} = load('plan')
  assert.deepEqual(load('result'), {run, value:marker + '-' + salt})
}

if (action === 'run') {
  reuse('checkpoint')
  const before = upstream()
  renameSync(file('result'), file('held'))
  try {
    checkResult()
    assert.fail('缺少产物却通过验收')
  } catch (error) {
    if (error.code !== 'ENOENT' || error.path !== file('result')) throw error
    save('failed', {...before, status:'failed', error:error.message})
    console.error('暂停在 check-result，恢复 result.json 后执行 resume', error.message)
    process.exitCode = 1
  }
} else {
  const current = upstream()
  const failed = load('failed')
  assert.match(failed.error, /ENOENT.*result\.json/)
  assert.deepEqual(failed, {...current, status:'failed', error:failed.error})
  checkResult()
  const passed = {...current, status:'passed'}
  if (action === 'resume') save('passed', passed)
  else {
    assert.deepEqual(load('passed'), passed)
    reuse('verify')
  }
  console.log('check-result 通过，派发回执 2 份，请求 ID 未变', ...current.requestIds)
}

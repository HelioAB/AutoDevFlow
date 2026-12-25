import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const [, , action, run] = process.argv
assert.ok(['run', 'verify', 'checkpoint'].includes(action) && run && /^[a-z0-9-]+$/.test(run),
  '用法 node reuse.mjs run|verify|checkpoint 运行名')
const live = action !== 'verify'
const root = resolve(fileURLToPath(new URL('../../../', import.meta.url)))
const path = '.changes/r1/prototype/runs/' + run
const dir = fileURLToPath(new URL('./runs/' + run, import.meta.url))
const file = name => join(dir, name + '.json')
const load = name => JSON.parse(readFileSync(file(name), 'utf8'))
const save = (name, data) => writeFileSync(file(name), JSON.stringify(data, null, 2) + '\n', {flag:'wx'})
const prompts = [
  `工单 1。只创建 ${path}/plan.json，内容为仅含 run 和 marker 的 JSON 对象。run 为 "${run}"，marker 为现场生成的 16 位小写十六进制串。另想一个独立的 8 位大写英文字母代号，只在最终回复中给出，不落盘、不传给工具。最终只回复这 8 个字母。`,
  `工单 2。仅重新读取 ${path}/plan.json（脚本已添加 salt），只创建同目录的 result.json，内容为仅含 run 和 value 的 JSON 对象。run 原样复制，value 为 marker 和 salt 以短横线连接。不要查看其他文件或查询历史。最终仅凭对话复述上一轮的 8 字母代号，只回复代号。`
]
function orca(...args) {
  return JSON.parse(execFileSync(process.env.ORCA_CLI_COMMAND || 'orca', [...args, '--json'], {cwd:root}))
}
function result(reply) {
  assert.equal(reply.ok, true)
  return reply.result
}
function receipt(name, command, ...args) {
  if (!live) return result(load(name))
  const reply = orca('agent', command, ...args)
  save(name, reply)
  return result(reply)
}
function wait(n, id) {
  for (let attempt = 1; ; attempt++) {
    const reply = live ? orca('agent', 'wait', id, '--timeout', '30') : load('wait' + n)
    const w = result(reply)
    const retry = live && w.status === 'timed_out'
    if (live) save(retry ? 'timeout-' + n + '-' + attempt : 'wait' + n, reply)
    assert.equal(w.requestId, id)
    assert.equal(w.orcaSessionId, session)
    if (retry) {
      console.log('继续等待', id)
      continue
    }
    assert.equal(w.status, 'done')
    assert.equal(w.turn, 'own')
    assert.equal(w.outcome, 'success')
    return
  }
}

let workspace
if (live) {
  const tree = result(orca('worktree', 'current')).worktree
  assert.equal(tree.path, root)
  workspace = tree.id
  mkdirSync(resolve(dir, '..'), {recursive:true})
  mkdirSync(dir) // 拒绝复用旧目录，即使之前未收到回执
}
const launch = receipt('launch', 'launch', '--worktree', 'id:' + workspace, '--agent', 'codex', '--surface', 'chat')
if (live) assert.equal(launch.worktreeId, workspace)
assert.equal(launch.outcome.kind, 'structured')
const session = launch.outcome.sessionId
assert.ok(session)
console.log('Chat', session)
const target = 'orca_session_id:' + session
let first, history, code, plan
try {
  for (const n of [1, 2]) {
    if (live) assert.ok(!existsSync(file('result')), '第二轮产物已提前出现')
    const sent = receipt('send' + n, 'send', target, prompts[n-1])
    assert.equal(sent.status, 'accepted')
    const r = sent.receipt
    assert.equal(r.orcaSessionId, session)
    assert.ok(r.requestId)
    if (n === 1) first = r
    else {
      assert.notEqual(r.requestId, first.requestId)
      assert.equal(r.chat.epoch, first.chat.epoch)
      assert.equal(r.chat.fence, first.chat.fence)
    }
    console.log('工单', n, r.requestId)
    wait(n, r.requestId)
    // 第二轮结束前不把包含代号的聊天记录写入工作区。
    if (n === 1) history = live ? orca('agent', 'read', target) : load('read1')
    const chat = n === 1 ? result(history) : receipt('read2', 'read', target)
    assert.equal(chat.orcaSessionId, session)
    assert.equal(chat.state, 'done')
    assert.equal(chat.limited, false)
    const entries = chat.entries
    assert.deepEqual(entries.filter(e => e.role === 'user').map(e => e.text), prompts.slice(0, n))
    const last = entries.at(-1)
    assert.equal(last.role, 'assistant')
    if (n === 1) {
      code = last.text.trim()
      assert.match(code, /^[A-Z]{8}$/)
      if (live) save('original', load('plan'))
      const original = load('original')
      assert.match(original.marker, /^[a-f0-9]{16}$/)
      assert.deepEqual(original, {run, marker:original.marker})
      assert.ok(!JSON.stringify(original).includes(code))
      assert.ok(!prompts[1].includes(code))
      const salt = live ? randomBytes(8).toString('hex') : load('plan').salt
      assert.match(salt, /^[a-f0-9]{16}$/)
      plan = {...original, salt}
      if (live) writeFileSync(file('plan'), JSON.stringify(plan) + '\n')
    } else {
      const boundary = entries.findLastIndex(e => e.role === 'user')
      assert.deepEqual(entries.slice(0, boundary), result(history).entries)
      assert.equal(last.text.trim(), code)
      assert.deepEqual(load('plan'), plan)
      if (action === 'checkpoint') break
      assert.deepEqual(load('result'), {run, value:plan.marker + '-' + plan.salt})
    }
    console.log('验收通过', n)
  }
} finally {
  if (live && history) save('read1', history)
}

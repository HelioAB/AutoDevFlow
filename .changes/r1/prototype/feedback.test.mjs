import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { appendFileSync, copyFileSync, existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

function experiment(t) {
  const cwd = mkdtempSync(join(tmpdir(), 'p05-'))
  t.after(() => rmSync(cwd, {recursive:true, force:true}))
  for (const name of ['feedback.mjs', 'example.md', 'order.mjs']) {
    copyFileSync(join(import.meta.dirname, name), join(cwd, name))
  }
  const file = name => join(cwd, 'runs', 'trial', name + '.json')
  function cli(action, ...args) {
    const result = spawnSync(process.execPath, ['feedback.mjs', action, 'trial', ...args], {cwd, encoding:'utf8'})
    return {
      pass: () => assert.equal(result.status, 0, result.stderr),
      fail: pattern => {
        assert.equal(result.status, 1)
        assert.match(result.stderr, pattern)
      }
    }
  }
  cli('run').pass()
  return {cli, file}
}

for (const choice of ['continue', 'modify']) {
  test(choice + ' 仅在反馈后恢复一次', t => {
    const {cli, file} = experiment(t)
    cli('run').fail(/EEXIST/)
    cli('resume').fail(/等待真人反馈/)
    cli('decide', 'skip').fail(/请选择/)
    cli('decide', 'modify', '  ').fail(/填写意见/)
    const note = choice === 'modify' ? '显示工单名称' : ''
    cli('decide', choice, note).pass()
    cli('decide', 'continue').fail(/EEXIST/)
    cli('verify').fail(/ENOENT/)
    assert.ok(!existsSync(file('next')))
    cli('resume').pass()
    const before = statSync(file('next'), {bigint:true}).mtimeNs
    cli('resume').pass()
    cli('verify').pass()
    assert.equal(statSync(file('next'), {bigint:true}).mtimeNs, before)
    const {run, decisionHash, ...next} = JSON.parse(readFileSync(file('next')))
    assert.deepEqual(next, choice === 'continue'
      ? {step:'candidate', ticket:'T-02'}
      : {step:'revise-order', instruction:note})
    appendFileSync(file('decision'), ' ')
    cli('resume').fail(/decisionHash/)
  })
}

for (const name of ['preview', 'paused']) {
  test(name + ' 变化后拒绝恢复', t => {
    const {cli, file} = experiment(t)
    cli('decide', 'continue').pass()
    appendFileSync(file(name), ' ')
    cli('resume').fail(/Hash/)
    assert.ok(!existsSync(file('next')))
  })
}

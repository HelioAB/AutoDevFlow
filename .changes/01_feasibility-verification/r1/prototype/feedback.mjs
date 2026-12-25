import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const [, , action, run, choice, note = '', ...extra] = process.argv
assert.ok(['run', 'decide', 'resume', 'verify'].includes(action) && run && /^[a-z0-9-]+$/.test(run)
  && !extra.length && (action === 'decide' || process.argv.length === 4),
  '用法 node feedback.mjs run|decide|resume|verify 运行名 [continue|modify [意见]]')
const dir = join(import.meta.dirname, 'runs', run)
const file = name => join(dir, name + '.json')
const load = name => JSON.parse(readFileSync(file(name), 'utf8'))
const save = (name, data) => writeFileSync(file(name), JSON.stringify(data, null, 2) + '\n', {flag:'wx'})
const hash = name => createHash('sha256').update(readFileSync(file(name))).digest('hex')

function validate(choice, note) {
  assert.ok(['continue', 'modify'].includes(choice), '请选择 continue 或 modify')
  assert.equal(typeof note, 'string')
  if (choice === 'modify') assert.ok(note.trim(), '修改时请填写意见')
}

if (action === 'run') {
  const order = execFileSync(process.execPath, ['order.mjs', 'example.md'],
    {cwd:import.meta.dirname, encoding:'utf8'}).trim()
  assert.equal(order, 'T-02 → T-03 → T-01')
  mkdirSync(join(dir, '..'), {recursive:true})
  mkdirSync(dir)
  save('preview', {run, order})
  save('paused', {run, reviewId:randomUUID(), step:'review-order', previewHash:hash('preview')})
  console.log(order, '等待真人反馈，尚未生成下一步')
} else {
  const paused = load('paused')
  assert.ok(paused.reviewId)
  const {step} = paused
  assert.ok(['review-order', 'review-delivery'].includes(step))
  assert.deepEqual(paused, {run, reviewId:paused.reviewId, step, previewHash:hash('preview')})
  const preview = load('preview')
  assert.equal(preview.run, run)
  const reviewHash = hash('paused')
  if (action === 'decide') {
    validate(choice, note)
    assert.ok(!existsSync(file('next')), '已有下一步')
    save('decision', {run, reviewHash, choice, note})
    console.log('反馈已记录，等待 resume')
  } else {
    if (!existsSync(file('decision'))) {
      console.error('等待真人反馈，请先执行 decide')
      process.exit(1)
    }
    const decision = load('decision')
    validate(decision.choice, decision.note)
    assert.deepEqual(decision, {run, reviewHash, choice:decision.choice, note:decision.note})
    let next
    if (step === 'review-delivery') {
      next = decision.choice === 'continue'
        ? {step:'accepted', artifact:'checklist.md'}
        : {step:'revise-delivery', instruction:decision.note}
    } else {
      next = decision.choice === 'continue'
        ? {step:'candidate', ticket:preview.order.split(' → ')[0]}
        : {step:'revise-order', instruction:decision.note}
    }
    const expected = {run, decisionHash:hash('decision'), ...next}
    if (action === 'resume' && !existsSync(file('next'))) save('next', expected)
    assert.deepEqual(load('next'), expected)
    console.log(JSON.stringify(next))
  }
}

import { readFileSync } from 'node:fs'

// 输入已经通过 to-tickets 校验的 INDEX.md。只计算顺序，不更新工单。
const rows = readFileSync(process.argv[2], 'utf8').split(/\r?\n/)
  .filter(line => /^\|\s*T-/.test(line.trim()))
  .map(line => {
    const [, id, , deps] = line.split('|').map(cell => cell.trim())
    return [id, deps === '-' ? [] : deps.split(',').map(s => s.trim())]
  })
if (!rows.length || new Map(rows).size !== rows.length) throw Error('索引为空或 ID 重复')
const order = new Set()
while (order.size < rows.length) {
  const ready = rows.find(([id, deps]) => !order.has(id) && deps.every(d => order.has(d)))
  if (!ready) throw Error('存在环或缺失依赖')
  order.add(ready[0])
}
console.log([...order].join(' → '))

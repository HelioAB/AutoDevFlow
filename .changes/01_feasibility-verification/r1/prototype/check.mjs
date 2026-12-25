import { readFileSync } from 'node:fs'
import { basename, resolve } from 'node:path'

try {
  const dir = resolve(process.argv[2])
  const plan = JSON.parse(readFileSync(resolve(dir, 'plan.json'), 'utf8'))
  if (plan.run !== basename(dir)) throw Error('run 与本次目录不符')
  if (typeof plan.next !== 'string' || !plan.next.trim()) throw Error('缺少下一步')
  if (!/^[a-f0-9]{16}$/.test(String(plan.marker)) || typeof plan.marker !== 'string')
    throw Error('marker 必须为 16 位小写十六进制字符串')
  console.log('通过', plan.run)
} catch (error) {
  console.error('交接暂停', error.message)
  process.exitCode = 1
}

// One-run variant of P-004 cli/main.mjs launch, fixed model and effort only.
import {readKey} from '../../../../../P-004__codex-swtich/cli/setup.mjs'
import {inspect, providers} from '../../../../../P-004__codex-swtich/cli/profile.mjs'
for (const {key} of Object.values(providers)) delete process.env[key]
const state = inspect('glm')
state.ready()
const key = readKey('glm')
state.verify()
const codex = '/opt/homebrew/bin/codex'
process.execve(codex, [codex, '-p', 'glm', '-m', 'glm-5.3', '-c', 'model_reasoning_effort="high"'], {...process.env,[providers.glm.key]:key})

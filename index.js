/**
 * s7-200-smart-plc-skill — a Siemens S7-200 SMART PLC programming skill for
 * DeepSeek Harness.
 *
 * Ships the `s7-200-smart-plc` skill by reading SKILL.md from this package and
 * registering it through `ctx.skills.register`. The skill body references
 * `references/*.md` and `scripts/*.py` relative to this package directory,
 * which the registered `resourceBase` exposes to the agent.
 *
 * @module s7-200-smart-plc-skill
 */

import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const PLUGIN_DIR = dirname(fileURLToPath(import.meta.url))

/** Cordis plugin name; also the producer identity of this bundle. */
export const name = 's7-200-smart-plc-skill'

/** Services this plugin needs before `apply()` runs. */
export const inject = ['skills']

const SKILL_NAME = 's7-200-smart-plc'

const DESCRIPTION =
  'Write, review and debug Siemens S7-200 SMART PLC programs (STEP 7-Micro/WIN SMART, G2/V3). ' +
  'Covers LAD/STL/FBD design, instruction selection, I/O and V memory addressing, symbol tables, ' +
  'timer and counter numbering, analog scaling, PID, high-speed counters and PTO/PWM pulse output, ' +
  'and Modbus RTU / USS / PPI / freeport / Ethernet GET-PUT communication. Ships with an STL static ' +
  'checker and a timer sizing calculator.'

const WHEN_TO_USE =
  'The user mentions S7-200 SMART, 200 SMART, Micro/WIN SMART, or a CPU such as SR20/ST40/CR40s/ST60, ' +
  'a .smart/.smartV3 project, SM0.0, T33 timers, VB/VW/VD addressing, start/stop or sequence control, ' +
  'or otherwise asks to write, review or debug a Siemens small-PLC program.'

/**
 * Read SKILL.md and strip the leading YAML frontmatter so only the body is
 * registered. Returns the trimmed body, or null when the file is unreadable.
 */
function readSkillBody() {
  try {
    const raw = readFileSync(join(PLUGIN_DIR, 'SKILL.md'), 'utf8')
    return raw
      .replace(/^\uFEFF?---[\s\S]*?---\s*/u, '')
      .trim()
  } catch {
    return null
  }
}

/**
 * Register the skill on the DSH context.
 * @param ctx - the Cordis plugin context.
 */
export function apply(ctx, config = {}) {
  const content = readSkillBody()
  if (content === null) {
    ctx.logger.warn(`[${name}] could not read SKILL.md from ${PLUGIN_DIR}`)
    return
  }
  ctx.effect(() =>
    ctx.skills.register({
      name: SKILL_NAME,
      description: DESCRIPTION,
      whenToUse: WHEN_TO_USE,
      content,
      source: 'runtime',
      invocation: { modelInvocable: true, userInvocable: true },
      resourceBase: { kind: 'directory', path: PLUGIN_DIR },
    }),
  )
}

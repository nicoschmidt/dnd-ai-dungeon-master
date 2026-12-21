import { describe, expect, it } from 'vitest'

import type { Rolled } from '../contract/journal.ts'
import { en } from '../language/en.ts'
import { applyRecord, describeRoll, initialGameMasterState, tokens } from './gmState.ts'
import { ogre, session } from './records.fixture.ts'

const state = session.reduce(applyRecord, initialGameMasterState)

describe('the game master state', () => {
  it('holds the opponent as its last update left it', () => {
    expect(state.opponent).toEqual(ogre)
  })

  it('keeps every plan, the current one last', () => {
    expect(state.plans.map((p) => p.plan)).toEqual([
      'Let the ogre bargain first.',
      'The ogre gets up and attacks Brann.',
    ])
  })

  it('attaches each roll to the call that made it', () => {
    const start = state.calls.find((entry) => entry.call.name === 'start_encounter')

    expect(start?.rolls.map((r) => r.total)).toEqual([10])
    expect(state.calls.filter((entry) => entry.rolls.length > 0)).toHaveLength(1)
  })

  it('keeps refused calls with their reason', () => {
    const refused = state.calls.find((entry) => !entry.call.ok)

    expect(refused?.call.reason).toBe("No tool 'cast_fireball'.")
  })

  it('runs on the mode the last switch chose', () => {
    expect(state.configuration?.credential_mode).toBe('subscription')
    expect(state.credentialMode).toBe('api_key')
  })

  it('counts each turn’s own cost from the session’s running total', () => {
    expect(state.turns.map((entry) => entry.cost?.toFixed(2))).toEqual(['0.05', '0.03'])
  })

  it('reads the tokens the SDK reports', () => {
    expect(tokens(state.turns[0].turn)).toEqual({ input: 1200, output: 80, cached: 3000 })
  })
})

describe('a roll', () => {
  const roll: Rolled = {
    seq: 5,
    at: '2026-12-21T19:30:05Z',
    session_id: 's1',
    version: 1,
    type: 'roll',
    tool_call: 4,
    purpose: 'Ogre: Greatclub',
    expression: '2d20kh1+6',
    dice: [4, 17],
    kept: [17],
    modifier: 6,
    mode: 'advantage',
    total: 23,
  }

  it('shows every die, the one that counted and the mode', () => {
    expect(describeRoll(roll, en.gm.rollModes)).toBe(
      'Ogre: Greatclub — 2d20kh1+6: 4, 17 → 17 + 6 = 23 (with advantage)',
    )
  })

  it('shows a negative modifier as a subtraction', () => {
    const initiative = { ...roll, dice: [11], kept: [11], modifier: -1, mode: 'normal', total: 10 }

    expect(describeRoll(initiative, en.gm.rollModes)).toBe(
      'Ogre: Greatclub — 2d20kh1+6: 11 − 1 = 10',
    )
  })
})

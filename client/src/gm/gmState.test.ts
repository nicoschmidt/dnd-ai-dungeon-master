import { describe, expect, it } from 'vitest'

import type { EncounterOpponent } from '../contract/index.ts'
import type { JournalRecord, Opponent, Rolled } from '../contract/journal.ts'
import { en } from '../language/en.ts'
import { applyRecord, describeRoll, initialGameMasterState, tokens } from './gmState.ts'
import { ogre, session } from './records.fixture.ts'
import {
  bothQuests,
  debtStarted,
  questStarted,
  questStep,
  sceneStarted,
  trapdoorRevealed,
} from './scene.fixture.ts'

const state = session.reduce(applyRecord, initialGameMasterState)

describe('the game master state', () => {
  it('holds no scene without a package', () => {
    expect(state.scene).toBeNull()
    expect(state.discovered).toEqual({})
  })

  it('marks the trapdoor and its way undiscovered before the reveal and discovered after', () => {
    const before = [...session, sceneStarted].reduce(applyRecord, initialGameMasterState)
    const after = trapdoorRevealed.reduce(applyRecord, before)

    expect(before.scene).toEqual(sceneStarted)
    expect(before.discovered).toEqual({})
    const discovery = { at: '2026-12-22T20:00:04Z', toolCall: 3 }
    expect(after.discovered).toEqual({
      'old-mill/a3/trapdoor': discovery,
      'old-mill/a3/trapdoor/found': discovery,
    })
  })

  it('shows the place the party has travelled to, and keeps what was discovered', () => {
    const village = { ...sceneStarted, location: 'crow-creek', name: 'Crow Creek' } as JournalRecord
    const left = [sceneStarted, ...trapdoorRevealed, village].reduce(
      applyRecord,
      initialGameMasterState,
    )
    const back = applyRecord(left, sceneStarted)

    expect(left.scene).toEqual(village)
    expect(back.scene).toEqual(sceneStarted)
    expect(Object.keys(back.discovered)).toContain('old-mill/a3/trapdoor')
  })

  it('holds each step of the quest once, with when it was taken', () => {
    const steps = [questStarted, questStep('accepted', 20), questStep('accepted', 21)]
    const state = [...steps, questStep('completed', 30)].reduce(
      applyRecord,
      initialGameMasterState,
    )

    const taken = state.questSteps['silence-the-mill']
    expect(taken.map(({ state, toolCall }) => [state, toolCall])).toEqual([
      ['accepted', 19],
      ['completed', 29],
    ])
  })

  it('holds the steps of several quests apart', () => {
    const state = [
      questStarted,
      questStep('accepted', 20),
      debtStarted,
      bothQuests('accepted', 'accepted', 40),
      bothQuests('completed', 'accepted', 50),
    ].reduce(applyRecord, initialGameMasterState)

    expect(state.quests).toEqual([questStarted, debtStarted])
    const steps = Object.entries(state.questSteps).map(([id, taken]) => [
      id,
      taken.map(({ state, toolCall }) => [state, toolCall]),
    ])
    expect(steps).toEqual([
      ['silence-the-mill', [['accepted', 19], ['completed', 49]]],
      ['the-millers-debt', [['accepted', 39]]],
    ])
  })

  it('holds the opponent as its last update left it', () => {
    expect(state.opponents).toEqual([ogre])
  })

  it('holds each of several opponents, and a new encounter replaces them', () => {
    const rat = (n: number): Opponent => ({ ...ogre, id: `mill-rat-${n}`, name: `Mill Rat ${n}` })
    const header = {
      seq: 0,
      at: '2026-12-22T19:30:00Z',
      session_id: 's1',
      version: 1,
      type: 'state_event' as const,
      tool_call: null,
    }
    const updated = (opponent: Opponent): JournalRecord => ({
      ...header,
      stream: 'game_master',
      event: { type: 'opponent_updated', opponent },
    })
    const encounter = (first: string, ...more: string[]): JournalRecord => ({
      ...header,
      stream: 'table',
      event: {
        type: 'encounter_updated',
        encounter: {
          opponents: [first, ...more].map((id) => ({ id, name: id, down: false, left: false })) as [
            EncounterOpponent,
            ...EncounterOpponent[],
          ],
          round: 0,
          turn_order: [],
          current_turn: null,
          outcome: null,
        },
      },
    })

    const two = [encounter('mill-rat-1', 'mill-rat-2'), updated(rat(1)), updated(rat(2))]
    const fought = [...session, ...two, updated({ ...rat(2), current_hit_points: 0 })]

    expect(fought.reduce(applyRecord, initialGameMasterState).opponents).toEqual([
      rat(1),
      { ...rat(2), current_hit_points: 0 },
    ])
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

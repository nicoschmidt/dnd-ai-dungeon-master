import { describe, expect, it } from 'vitest'

import type { TableEvent } from '../contract/index.ts'
import { applyEvent, initialTableState, openingFailed, type TableState } from './tableState.ts'

function play(...events: TableEvent[]): TableState {
  return events.reduce(applyEvent, initialTableState)
}

const started: TableEvent = {
  type: 'turn_started',
  turn_id: 't1',
  action: { text: 'I move the sacks', character_id: null },
  speaker: null,
}

describe('a turn', () => {
  it('joins narration deltas into one passage', () => {
    const state = play(
      started,
      { type: 'narration_delta', turn_id: 't1', text: 'You heave ' },
      { type: 'narration_delta', turn_id: 't1', text: 'the sack aside.' },
    )

    expect(state.turns[0].passages).toEqual([
      { kind: 'narration', text: 'You heave the sack aside.' },
    ])
  })

  it('keeps a read-aloud block where it arrived, unchanged, between the narration', () => {
    const text = ['Under the last sack: an iron ring set in the floor.']
    const state = play(
      started,
      { type: 'narration_delta', turn_id: 't1', text: 'You heave the sack aside. ' },
      { type: 'read_aloud', path: 'old-mill/a3/trapdoor/found', text },
      { type: 'narration_delta', turn_id: 't1', text: 'Who goes first?' },
    )

    expect(state.turns[0].passages).toEqual([
      { kind: 'narration', text: 'You heave the sack aside. ' },
      { kind: 'read_aloud', path: 'old-mill/a3/trapdoor/found', text },
      { kind: 'narration', text: 'Who goes first?' },
    ])
  })
})

describe('the opening', () => {
  const opened: TableEvent = { type: 'turn_started', turn_id: 't0', action: null, speaker: null }
  const failed: TableEvent = {
    type: 'error',
    code: 'agent_failed',
    message: 'Try again.',
    turn_id: 't0',
  }
  const finished: TableEvent = { type: 'turn_finished', turn_id: 't0' }

  it('is a turn without an action', () => {
    const state = play(opened, { type: 'narration_delta', turn_id: 't0', text: 'Rain.' })

    expect(state.busy).toBe(true)
    expect(state.turns).toEqual([
      {
        id: 't0',
        action: null,
        speaker: null,
        passages: [{ kind: 'narration', text: 'Rain.' }],
        finished: false,
      },
    ])
  })

  it('can be started again once it has failed, until another turn starts', () => {
    expect(openingFailed(play(opened, finished))).toBe(false)
    expect(openingFailed(play(opened, failed))).toBe(false)
    expect(openingFailed(play(opened, failed, finished))).toBe(true)
    expect(openingFailed(play(opened, failed, finished, started))).toBe(false)
  })

  it('is not what failed when a declared action did', () => {
    const state = play(opened, finished, started, failed, { ...finished, turn_id: 't1' })

    expect(state.error).not.toBeNull()
    expect(openingFailed(state)).toBe(false)
  })
})

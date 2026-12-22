import { describe, expect, it } from 'vitest'

import type { TableEvent } from '../contract/index.ts'
import { applyEvent, initialTableState, type TableState } from './tableState.ts'

function play(...events: TableEvent[]): TableState {
  return events.reduce(applyEvent, initialTableState)
}

const started: TableEvent = {
  type: 'turn_started',
  turn_id: 't1',
  action: { text: 'I move the sacks', character_id: null },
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

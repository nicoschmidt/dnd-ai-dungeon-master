import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App.tsx'
import type { Character, TableEvent } from './contract/index.ts'
import { applyEvent, initialTableState } from './stream/tableState.ts'

const stream = vi.hoisted(() => ({ events: [] as unknown[] }))

// The page renders from the stream's events alone, so a test states those.
vi.mock('./stream/useTableStream.ts', () => ({
  useTableStream: () => ({
    state: (stream.events as TableEvent[]).reduce(applyEvent, initialTableState),
    connection: 'open',
  }),
}))

const brann: Character = {
  id: 'brann',
  name: 'Brann',
  character_class: 'Fighter',
  level: 3,
  armour_class: 16,
  max_hit_points: 28,
  current_hit_points: 28,
  temporary_hit_points: 0,
  conditions: [],
}
const entered: TableEvent = { type: 'party_updated', party: [brann] }
const opened: TableEvent = { type: 'turn_started', turn_id: 't0', action: null }
const declared: TableEvent = {
  type: 'turn_started',
  turn_id: 't1',
  action: { text: 'We go in', character_id: null },
}
const failed: TableEvent = {
  type: 'error',
  code: 'agent_failed',
  message: 'Try again.',
  turn_id: null,
}

function finished(turn_id: string): TableEvent {
  return { type: 'turn_finished', turn_id }
}

function show(...events: TableEvent[]) {
  stream.events = events
  render(<App />)
}

afterEach(() => vi.unstubAllGlobals())

describe('before the party is entered', () => {
  it('offers entering it in the place of the input', () => {
    show()

    expect(screen.queryByRole('form', { name: 'Declare an action' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Enter the party' }))
    expect(screen.getByRole('dialog', { name: 'The party' })).toBeTruthy()
  })

  it('offers the input once somebody can act', () => {
    show(entered, opened, finished('t0'))

    expect(screen.getByRole('form', { name: 'Declare an action' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Enter the party' })).toBeNull()
  })
})

describe('a failed turn', () => {
  it('starts a failed opening again with one click', async () => {
    const fetch = vi.fn(async () => new Response('{}', { status: 202 }))
    vi.stubGlobal('fetch', fetch)
    show(entered, opened, failed, finished('t0'))

    expect(screen.getByRole('alert').textContent).not.toContain('Declare the action again.')
    fireEvent.click(screen.getByRole('button', { name: 'Start the opening again' }))

    await waitFor(() =>
      expect(fetch).toHaveBeenCalledExactlyOnceWith('/api/session/opening', { method: 'POST' }),
    )
  })

  it('asks for the action again when an action failed', () => {
    show(entered, opened, finished('t0'), declared, failed, finished('t1'))

    expect(screen.getByRole('alert').textContent).toContain('Declare the action again.')
    expect(screen.queryByRole('button', { name: 'Start the opening again' })).toBeNull()
  })
})

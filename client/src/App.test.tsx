import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App.tsx'
import type { Character, Encounter, TableEvent } from './contract/index.ts'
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
  portrait: null,
}
const entered: TableEvent = { type: 'party_updated', party: [brann] }
const opened: TableEvent = { type: 'turn_started', turn_id: 't0', action: null, speaker: null }
const declared: TableEvent = {
  type: 'turn_started',
  turn_id: 't1',
  action: { text: 'We go in', character_id: null },
  speaker: null,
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

function button(name: string) {
  return screen.getByRole('button', { name })
}

function field(name: string) {
  return screen.getByRole<HTMLInputElement>('textbox', { name })
}

describe('while no session is running', () => {
  it('shows the start screen in the place of the story', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    show({ type: 'no_session' })

    expect(screen.getByRole('heading', { name: 'What do you want to play?' })).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Narration' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Start screen' })).toBeNull()
  })

  it('offers neither the start screen nor the input before the backend has said anything', () => {
    show()

    expect(screen.queryByRole('heading', { name: 'What do you want to play?' })).toBeNull()
    expect(screen.queryByRole('form', { name: 'Declare an action' })).toBeNull()
  })
})

describe('a running session', () => {
  it('offers the input', () => {
    show(entered, opened, finished('t0'))

    expect(screen.getByRole('form', { name: 'Declare an action' })).toBeTruthy()
  })

  it('saves a changed party', async () => {
    const fetch = vi.fn(async () => Response.json([]))
    vi.stubGlobal('fetch', fetch)
    show(entered, opened, finished('t0'))

    fireEvent.click(button('Edit the party'))
    fireEvent.click(button('Save the party'))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(fetch).toHaveBeenCalledExactlyOnceWith(
      '/api/session/party',
      expect.objectContaining({ method: 'PUT' }),
    )
  })

  const fighting: Encounter = {
    opponents: [{ id: 'ogre', name: 'Ogre', down: false, left: false, portrait: null }],
    round: 0,
    turn_order: [],
    current_turn: null,
    outcome: null,
  }
  const fight: TableEvent = { type: 'encounter_updated', encounter: fighting }
  const over: TableEvent = {
    type: 'encounter_updated',
    encounter: { ...fighting, outcome: 'opponent_fled' },
  }

  it('locks the party while a fight is running, before the turn order is fixed too', () => {
    show(entered, opened, fight, finished('t0'))

    expect(button('The party is fixed for this encounter')).toHaveProperty('disabled', true)
    expect(screen.queryByRole('button', { name: 'Edit the party' })).toBeNull()
  })

  it('lets the party be changed after a fight, from the values as they are now', async () => {
    const fetch = vi.fn<typeof window.fetch>(async () => Response.json([]))
    vi.stubGlobal('fetch', fetch)
    const hurt: TableEvent = {
      type: 'party_updated',
      party: [{ ...brann, current_hit_points: 17 }],
    }
    show(entered, opened, fight, hurt, over, finished('t0'))

    fireEvent.click(button('Edit the party'))
    fireEvent.change(field('Level'), { target: { value: '4' } })
    fireEvent.change(field('Maximum hit points'), { target: { value: '36' } })
    fireEvent.click(button('Save the party'))

    await waitFor(() => expect(fetch).toHaveBeenCalledOnce())
    const [character] = JSON.parse(String(fetch.mock.calls[0][1]?.body)).characters
    expect(character).toMatchObject({ level: 4, max_hit_points: 36, current_hit_points: 17 })
  })

  it.each([
    ['the dungeon master is answering', [], /still answering/],
    ['a fight has started meanwhile', [fight], /A fight is running/],
  ])('keeps the form as typed when %s', async (_, meanwhile, message) => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 409 })))
    const page = (...events: TableEvent[]) => {
      stream.events = events
      return <App />
    }
    const { rerender } = render(page(entered, opened, finished('t0')))
    fireEvent.click(button('Edit the party'))
    fireEvent.change(field('Level'), { target: { value: '4' } })

    rerender(page(entered, opened, finished('t0'), declared, ...meanwhile))
    fireEvent.click(button('Save the party'))

    expect((await screen.findByText(message)).getAttribute('role')).toBe('alert')
    expect(field('Level').value).toBe('4')
  })

  it('is left with one click, since the game is kept', async () => {
    const fetch = vi.fn(async () => new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetch)
    show(entered, opened, finished('t0'))

    fireEvent.click(button('Start screen'))

    await waitFor(() =>
      expect(fetch).toHaveBeenCalledExactlyOnceWith('/api/session', { method: 'DELETE' }),
    )
  })

  it('is not left in the middle of a turn, which is not saved yet', () => {
    show(entered, opened)

    expect(button('Start screen')).toHaveProperty('disabled', true)
  })

  it('is saved under a name, and changed for another game, at any time', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    show(entered, opened)

    fireEvent.click(button('Save as…'))
    expect(screen.getByRole('dialog', { name: 'Save as' })).toBeTruthy()
    fireEvent.click(button('Cancel'))
    fireEvent.click(button('Open…'))
    expect(screen.getByRole('dialog', { name: 'Open a game' })).toBeTruthy()
    fireEvent.click(button('Cancel'))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('says that it is not saved, until the next turn starts', () => {
    show(entered, opened, finished('t0'), { type: 'not_saved' })
    expect(screen.getByRole('alert').textContent).toContain('could not be saved')
    cleanup()

    show(entered, opened, finished('t0'), { type: 'not_saved' }, declared)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('says so when the backend could not be reached to leave it', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('offline'))))
    show(entered, opened, finished('t0'))

    fireEvent.click(button('Start screen'))

    expect((await screen.findByRole('alert')).textContent).toBe(
      'The backend could not be reached.',
    )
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

describe('what the party has been shown', () => {
  const notice: TableEvent = {
    type: 'shown',
    id: 'notice',
    name: 'Notice',
    text: ['WANTED'],
    image: null,
    caption: null,
  }

  it('is not mentioned while there is nothing', () => {
    show(entered, opened, finished('t0'))

    expect(screen.queryByRole('button', { name: 'Handouts and pictures' })).toBeNull()
  })

  it('can be opened again from one place, in the order given', () => {
    const map: TableEvent = { ...notice, id: 'map', name: null, image: 'map', caption: 'The valley' }
    show(entered, opened, notice, finished('t0'), declared, map, finished('t1'))

    fireEvent.click(button('Handouts and pictures'))
    const listed = screen.getByRole('list', { name: 'Handouts and pictures' })
    expect([...listed.querySelectorAll('button')].map((b) => b.textContent)).toEqual([
      'Notice',
      'The valley',
    ])
    fireEvent.click(button('The valley'))

    expect(screen.queryByRole('dialog', { name: 'Handouts and pictures' })).toBeNull()
    expect(screen.getByRole('dialog', { name: 'The valley' })).toBeTruthy()
  })

  const place = { area: 1, boxes: [{ x: 0, y: 0, w: 1, h: 1 }], walls: [], leads_away: [] }
  const sketch: TableEvent = {
    type: 'sketch_updated',
    sketch: {
      areas: [{ number: 1, name: 'Yard', here: true }],
      maps: [{ places: [place], ways: [] }],
    },
  }

  it('has the players’ map beside it, which opens large', () => {
    show(entered, opened, sketch, finished('t0'))

    fireEvent.click(button('Map and handouts'))
    expect(screen.getByText('1 Yard (you are here)')).toBeTruthy()
    fireEvent.click(button('Open large: Where you have been'))

    expect(screen.queryByRole('dialog', { name: 'Map and handouts' })).toBeNull()
    expect(screen.getByRole('dialog', { name: 'Where you have been' })).toBeTruthy()
  })

  it('has no map at a place nothing is known of, and an open one does not come back', () => {
    const page = () => {
      stream.events = events
      return <App />
    }
    let events: TableEvent[] = [entered, opened, sketch, finished('t0')]
    const { rerender } = render(page())
    fireEvent.click(button('Map and handouts'))
    fireEvent.click(button('Open large: Where you have been'))

    events = [...events, { type: 'sketch_updated', sketch: { areas: [], maps: [] } }]
    rerender(page())
    expect(screen.queryByRole('dialog', { name: 'Where you have been' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Map and handouts' })).toBeNull()

    events = [...events, sketch]
    rerender(page())
    expect(screen.queryByRole('dialog', { name: 'Where you have been' })).toBeNull()
    expect(button('Map and handouts')).toBeTruthy()
  })
})

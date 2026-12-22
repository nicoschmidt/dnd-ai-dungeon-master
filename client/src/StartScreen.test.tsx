import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { PartyEntry, StartScreen as Offers } from './contract/index.ts'
import { StartScreen } from './StartScreen.tsx'

const party: PartyEntry = {
  characters: [
    {
      name: 'Brann',
      character_class: 'Fighter',
      level: 3,
      armour_class: 16,
      max_hit_points: 28,
      current_hit_points: null,
      temporary_hit_points: 0,
    },
  ],
}

const offers: Offers = {
  adventures: [
    {
      id: 'mill',
      title: 'The Old Mill',
      from_beginning: true,
      scenes: [
        { id: 'crow-creek', name: 'Crow Creek' },
        { id: 'old-mill', name: 'The mill' },
      ],
    },
    { id: 'half', title: 'Half an Adventure', from_beginning: false, scenes: [{ id: 'a', name: 'A' }] },
    { id: 'broken', title: 'A Broken One', from_beginning: false, scenes: [] },
  ],
  party,
}

// The backend: what it offers, and its answer to starting a session.
async function open(offered: Offers = offers, answer = new Response(null, { status: 204 })) {
  const fetch = vi.fn(async (url: string, _request?: RequestInit) =>
    url === '/api/start' ? Response.json(offered) : answer,
  )
  vi.stubGlobal('fetch', fetch)
  render(<StartScreen connection="open" />)
  await screen.findByRole('heading', { name: 'A fight at the bridge' })
  return () =>
    fetch.mock.calls
      .filter(([url]) => url === '/api/session')
      .map(([, request]) => JSON.parse(request!.body as string))
}

function offer(title: string) {
  return within(screen.getByRole('heading', { name: title }).closest('li')!)
}

function click(name: string, where: Pick<typeof screen, 'getByRole'> = screen) {
  fireEvent.click(where.getByRole('button', { name }))
}

afterEach(() => vi.unstubAllGlobals())

describe('the start screen', () => {
  it('lists every adventure by its title, and the built-in fight', async () => {
    await open()

    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
      'The Old Mill',
      'Half an Adventure',
      'A Broken One',
      'A fight at the bridge',
    ])
  })

  it('offers only what can be played', async () => {
    await open()

    expect(offer('Half an Adventure').queryByRole('button', { name: 'From the beginning' })).toBeNull()
    expect(offer('A Broken One').queryAllByRole('button')).toEqual([])
    expect(offer('A Broken One').getByText(/cannot be played/)).toBeTruthy()
  })

  it('shows the scenes only when asked, and says what their names can do', async () => {
    await open()
    const mill = offer('The Old Mill')

    expect(mill.getByText('The names of the scenes can give the story away.')).toBeTruthy()
    expect(screen.queryByText('Crow Creek')).toBeNull()
    click('Show the scenes', mill)
    expect(mill.getByRole('button', { name: 'Crow Creek' })).toBeTruthy()
    click('Hide the scenes', mill)
    expect(screen.queryByText('Crow Creek')).toBeNull()
  })

  it('asks who plays, with the party entered last, and starts the session', async () => {
    const started = await open()

    click('From the beginning', offer('The Old Mill'))
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveProperty('value', 'Brann')
    expect(screen.getByRole('textbox', { name: 'Current hit points' })).toHaveProperty('value', '')
    expect(started()).toEqual([])
    click('Begin the game')

    await waitFor(() => expect(started()).toEqual([{ adventure: 'mill', scene: null, party }]))
  })

  it('starts a scene, and the built-in fight', async () => {
    const started = await open()

    click('Show the scenes', offer('The Old Mill'))
    click('The mill')
    click('Begin the game')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    click('To the fight')
    click('Begin the game')

    await waitFor(() =>
      expect(started()).toEqual([
        { adventure: 'mill', scene: 'old-mill', party },
        { adventure: null, scene: null, party },
      ]),
    )
  })

  it('starts nothing without a character', async () => {
    const started = await open()

    click('To the fight')
    click('Remove Brann')
    click('Begin the game')

    expect((await screen.findByRole('alert')).textContent).toContain('at least one character')
    expect(started()).toEqual([])
  })

  it('says so when the game could not be started, and keeps the party', async () => {
    await open(offers, new Response('{}', { status: 422 }))

    click('To the fight')
    click('Begin the game')

    expect((await screen.findByRole('alert')).textContent).toContain('could not be started')
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveProperty('value', 'Brann')
  })

  it('says so when the adventures could not be loaded', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('offline'))))
    render(<StartScreen connection="reconnecting" />)

    expect((await screen.findByRole('alert')).textContent).toContain('could not be loaded')
  })
})

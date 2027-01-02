import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { GameChoice, PartyEntry, StartScreen as Offers } from './contract/index.ts'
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
      portrait: null,
    },
  ],
}

const offers: Offers = {
  games: [],
  adventures: [
    {
      id: 'mill',
      title: 'The Old Mill',
      from_beginning: true,
      quests: [],
      scenes: [
        { id: 'crow-creek', name: 'Crow Creek', fights: [] },
        {
          id: 'old-mill',
          name: 'The mill',
          fights: [
            { encounter: 'old-mill/path', place: 'on_the_way', area: null, opponents: ['Rat'] },
            { encounter: 'old-mill/gate', place: 'leaving', area: null, opponents: ['Villager'] },
            {
              encounter: 'old-mill/a3/rats',
              place: 'area',
              area: 'Grain store',
              opponents: ['Rat', 'Owl'],
            },
          ],
        },
      ],
    },
    {
      id: 'half',
      title: 'Half an Adventure',
      from_beginning: false,
      quests: [
        { id: 'silence', name: 'Silence the Mill', levels: { min: 1, max: 2 } },
        { id: 'debt', name: 'The Miller’s Debt', levels: { min: 3, max: 3 } },
        { id: 'owl', name: 'The Lost Owl', levels: null },
      ],
      scenes: [{ id: 'a', name: 'A', fights: [] }],
    },
    { id: 'broken', title: 'A Broken One', from_beginning: false, quests: [], scenes: [] },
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
  await screen.findByRole('list', { name: 'Start a new game' })
  return (path = '/api/session') =>
    fetch.mock.calls
      .filter(([url]) => url === path)
      .map(([, request]) => JSON.parse(request!.body as string))
}

function offer(title: string, list = 'Start a new game') {
  const offered = within(screen.getByRole('list', { name: list }))
  return within(offered.getByRole('heading', { name: title }).closest('li')!)
}

function click(name: string, where: Pick<typeof screen, 'getByRole'> = screen) {
  fireEvent.click(where.getByRole('button', { name }))
}

afterEach(() => vi.unstubAllGlobals())

const game: GameChoice = {
  id: 'g1',
  name: null,
  adventure: 'The Old Mill',
  quests: [],
  scene: 'The mill',
  party: ['Brann', 'Mira'],
  last_played: '2026-01-02T19:30:00Z',
  problem: null,
}

describe('the saved games', () => {
  it('are listed in their order, with what is played, who plays it and since when', async () => {
    await open({
      ...offers,
      games: [game, { ...game, id: 'g2', adventure: null, scene: null, party: ['Tove'] }],
    })

    const listed = within(screen.getByRole('list', { name: 'Continue a game' }))
    expect(listed.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      expect.stringMatching(/^The Old MillThe millBrann, MiraLast played 2 Jan 2026/),
      expect.stringMatching(/^A fight at the bridgeToveLast played 2 Jan 2026/),
    ])
  })

  it('name the quest a game plays, or every one the party has accepted', async () => {
    const both = ['Silence the Mill', 'The Lost Owl']
    const later = { ...game, id: 'g2', adventure: 'Half an Adventure', quests: both }
    await open({ ...offers, games: [{ ...game, quests: ['Silence the Mill'] }, later] })

    const listed = (title: string) => offer(title, 'Continue a game')
    expect(listed('The Old Mill').getByText('Quest: Silence the Mill')).toBeTruthy()
    expect(
      listed('Half an Adventure').getByText('Quests: Silence the Mill, The Lost Owl'),
    ).toBeTruthy()
  })

  it('tell a moment saved under a name apart from a game’s own save', async () => {
    const named = { ...game, id: 'Friday', name: 'Friday' }
    const sent = await open({ ...offers, games: [named, game] })

    const listed = within(screen.getByRole('list', { name: 'Continue a game' }))
    expect(listed.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      expect.stringMatching(/^FridayA saved momentThe Old MillThe mill.*Play from here$/),
      expect.stringMatching(/^The Old MillThe mill.*Continue$/),
    ])
    click('Play from here')
    await waitFor(() => expect(sent('/api/session/resume')).toEqual([{ game: 'Friday' }]))
  })

  it('are not mentioned while there is none', async () => {
    await open()

    expect(screen.queryByText('Continue a game')).toBeNull()
  })

  it('continue with one click', async () => {
    const sent = await open({ ...offers, games: [game] })

    click('Continue')

    await waitFor(() => expect(sent('/api/session/resume')).toEqual([{ game: 'g1' }]))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('say why one cannot be continued, and still offer the others', async () => {
    const unreadable = { ...game, adventure: null, scene: null, party: [], problem: 'unreadable' }
    await open({ ...offers, games: [unreadable as GameChoice, { ...game, id: 'g2' }] })

    const listed = within(screen.getByRole('list', { name: 'Continue a game' }))
    const broken = within(listed.getByRole('heading', { name: 'A saved game' }).closest('li')!)
    expect(broken.getByText('The file of this game cannot be read.')).toBeTruthy()
    expect(broken.queryByRole('button')).toBeNull()
    expect(listed.getAllByRole('button', { name: 'Continue' })).toHaveLength(1)
  })

  it('say so when continuing failed', async () => {
    await open({ ...offers, games: [game] }, new Response('{}', { status: 422 }))

    click('Continue')

    expect((await screen.findByRole('alert')).textContent).toContain('could not be continued')
  })
})

describe('the start screen', () => {
  it('lists every adventure by its title, and the built-in fight', async () => {
    await open()

    expect(screen.getAllByRole('heading', { level: 4 }).map((h) => h.textContent)).toEqual([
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

    expect(mill.getByText('These names can give the story away.')).toBeTruthy()
    expect(screen.queryByText('Crow Creek')).toBeNull()
    click('Show the scenes', mill)
    expect(mill.getByRole('button', { name: 'Crow Creek' })).toBeTruthy()
    click('Hide the scenes', mill)
    expect(screen.queryByText('Crow Creek')).toBeNull()
  })

  it('shows the quests only when asked, each with the levels it is meant for', async () => {
    await open()
    const half = offer('Half an Adventure')

    expect(offer('The Old Mill').queryByRole('button', { name: 'Show the quests' })).toBeNull()
    expect(offer('The Old Mill').queryByText(/quest/i)).toBeNull()
    expect(half.getByText('These names can give the story away.')).toBeTruthy()
    expect(screen.queryByText(/Silence the Mill/)).toBeNull()
    click('Show the quests', half)
    const listed = within(half.getByRole('list', { name: 'Quests of Half an Adventure' }))
    expect(listed.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Silence the Mill (levels 1–2)',
      'The Miller’s Debt (level 3)',
      'The Lost Owl',
    ])
    click('Hide the quests', half)
    expect(screen.queryByText(/Silence the Mill/)).toBeNull()
  })

  it('starts an adventure with quests from its beginning, without one of them', async () => {
    const [mill, half] = offers.adventures
    const started = await open({ ...offers, adventures: [mill, { ...half, from_beginning: true }] })

    click('From the beginning', offer('Half an Adventure'))
    click('Begin the game')

    await waitFor(() =>
      expect(started()).toEqual([
        { adventure: 'half', scene: null, encounter: null, quest: null, party },
      ]),
    )
  })

  it('starts a quest, without a scene', async () => {
    const started = await open()

    click('Show the quests', offer('Half an Adventure'))
    click('Silence the Mill (levels 1–2)')
    click('Begin the game')

    await waitFor(() =>
      expect(started()).toEqual([
        { adventure: 'half', scene: null, encounter: null, quest: 'silence', party },
      ]),
    )
  })

  it('shows the fights only when asked, each with its place and opponents', async () => {
    await open()
    const mill = offer('The Old Mill')

    expect(offer('Half an Adventure').queryByRole('button', { name: 'Show the fights' })).toBeNull()
    expect(screen.queryByText(/Grain store/)).toBeNull()
    click('Show the fights', mill)
    const listed = within(mill.getByRole('list', { name: 'Fights: The mill' }))
    expect(listed.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'On the way there – Rat',
      'When leaving – Villager',
      'Grain store – Rat, Owl',
    ])
    expect(mill.queryByRole('list', { name: 'Fights: Crow Creek' })).toBeNull()
    click('Hide the fights', mill)
    expect(screen.queryByText(/Grain store/)).toBeNull()
  })

  it('starts a fight by its path, at its scene', async () => {
    const started = await open()

    click('Show the fights', offer('The Old Mill'))
    click('Grain store – Rat, Owl')
    click('Begin the game')

    await waitFor(() =>
      expect(started()).toEqual([
        { adventure: 'mill', scene: 'old-mill', encounter: 'old-mill/a3/rats', quest: null, party },
      ]),
    )
  })

  it('asks who plays, with the party entered last, and starts the session', async () => {
    const started = await open()

    click('From the beginning', offer('The Old Mill'))
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveProperty('value', 'Brann')
    expect(screen.getByRole('textbox', { name: 'Current hit points' })).toHaveProperty('value', '')
    expect(started()).toEqual([])
    click('Begin the game')

    await waitFor(() => expect(started()).toEqual([{ adventure: 'mill', scene: null, encounter: null, quest: null, party }]))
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
        { adventure: 'mill', scene: 'old-mill', encounter: null, quest: null, party },
        { adventure: null, scene: null, encounter: null, quest: null, party },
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

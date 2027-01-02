import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { JournalRecord } from '../contract/journal.ts'
import { GameMasterView } from './GameMasterView.tsx'
import { ogre, session } from './records.fixture.ts'
import {
  debtStarted,
  questStarted,
  questStep,
  rumoursHeard,
  encounterPlayed,
  sceneStarted,
  trapdoorRevealed,
} from './scene.fixture.ts'

// jsdom has no EventSource. This one records what was opened and lets a test
// deliver records as the backend would.
class FakeEventSource {
  static CLOSED = 2
  static opened: FakeEventSource[] = []
  readyState = 1
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  private listeners = new Map<string, (message: MessageEvent<string>) => void>()

  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeEventSource.opened.push(this)
  }

  addEventListener(type: string, listener: (message: MessageEvent<string>) => void) {
    this.listeners.set(type, listener)
  }

  close() {
    this.readyState = FakeEventSource.CLOSED
  }

  deliver(...records: JournalRecord[]) {
    for (const record of records) {
      const message = new MessageEvent('message', {
        data: JSON.stringify(record),
        lastEventId: `${record.session_id}:${record.seq}`,
      })
      this.listeners.get(record.type)?.(message)
    }
  }
}

function backend(view: Promise<Response>, credentials?: Promise<Response>) {
  const fetch = vi.fn((url: string) =>
    url === '/api/gm/view' ? view : (credentials ?? Promise.reject(new TypeError('offline'))),
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

beforeEach(() => {
  FakeEventSource.opened = []
  vi.stubGlobal('EventSource', FakeEventSource)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

async function live() {
  backend(Promise.resolve(Response.json({ enabled: true })))
  render(<GameMasterView />)
  await waitFor(() => expect(FakeEventSource.opened).toHaveLength(1))
  const [source] = FakeEventSource.opened
  act(() => source.deliver(...session))
  return source
}

describe('the game master view', () => {
  it('says so when it is switched off, and opens no stream', async () => {
    backend(Promise.resolve(Response.json({ enabled: false })))

    render(<GameMasterView />)

    expect(await screen.findByText(/switched off/)).toBeTruthy()
    expect(FakeEventSource.opened).toEqual([])
  })

  it('reads the game master’s stream, not the table’s', async () => {
    const source = await live()

    expect(source.url).toBe('/api/gm/stream')
  })

  it('shows the opponent’s hidden numbers', async () => {
    await live()
    const opponent = within(screen.getByRole('region', { name: 'Opponents' }))

    expect(opponent.getByText('Ogre')).toBeTruthy()
    expect(opponent.getByText('11')).toBeTruthy()
    expect(opponent.getByText('59 / 68')).toBeTruthy()
    expect(opponent.getByText('prone')).toBeTruthy()
  })

  it('says what an opponent in disguise is, and what it is seen as', async () => {
    const source = await live()

    act(() =>
      source.deliver({
        seq: 900,
        at: '2026-12-21T19:50:00Z',
        session_id: 's1',
        version: 1,
        type: 'state_event',
        stream: 'game_master',
        event: { type: 'opponent_updated', opponent: { ...ogre, seen_as: 'Mill Rat 2' } },
        tool_call: null,
      }),
    )

    expect(screen.getByText('Ogre – seen as Mill Rat 2')).toBeTruthy()
  })

  it('shows both opponents where one has split', async () => {
    const source = await live()
    const at = { at: '2026-12-21T19:50:00Z', session_id: 's1', version: 1 as const }
    const event = { ...at, type: 'state_event' as const, tool_call: null }
    const half = { ...ogre, size: 'medium' as const, current_hit_points: 29 }
    const second = { ...half, id: 'ogre-2', name: 'Ogre 2', conditions: [] }

    act(() =>
      source.deliver(
        {
          ...event,
          seq: 900,
          stream: 'game_master',
          event: { type: 'opponent_updated', opponent: half },
        },
        {
          ...event,
          seq: 901,
          stream: 'game_master',
          event: { type: 'opponent_updated', opponent: second },
        },
      ),
    )

    expect(screen.getByText('Ogre 2')).toBeTruthy()
    expect(screen.getAllByText('29 / 68')).toHaveLength(2)
  })

  it('says which opponent has left the fight', async () => {
    const source = await live()
    expect(screen.queryByText('Ogre (gone)')).toBeNull()

    act(() =>
      source.deliver({
        seq: 900,
        at: '2026-12-21T19:50:00Z',
        session_id: 's1',
        version: 1,
        type: 'state_event',
        stream: 'game_master',
        event: { type: 'opponent_updated', opponent: { ...ogre, left: true } },
        tool_call: null,
      }),
    )

    expect(screen.getByText('Ogre (gone)')).toBeTruthy()
  })

  it('shows the current plan and keeps the earlier ones', async () => {
    await live()
    const plan = within(screen.getByRole('region', { name: 'Plan' }))

    expect(plan.getByText('The ogre gets up and attacks Brann.')).toBeTruthy()
    const earlier = plan.getByRole('list', { name: 'Earlier plans' })
    expect(within(earlier).getByText(/Let the ogre bargain first/)).toBeTruthy()
  })

  it('shows every part of a hit’s damage with its dice', async () => {
    const source = await live()
    const at = { at: '2026-12-21T19:50:00Z', session_id: 's1', version: 1 as const }
    const roll = { ...at, type: 'roll' as const, tool_call: 900, mode: 'normal' as const }

    act(() =>
      source.deliver(
        {
          ...at,
          seq: 900,
          type: 'tool_call',
          name: 'opponent_attack',
          arguments: { attack: 'Hot Lantern', target_id: 'brann' },
          ok: true,
          result: {
            outcome: 'hit',
            damage_parts: [
              { amount: 3, damage_type: 'bludgeoning' },
              { amount: 4, damage_type: 'fire' },
            ],
          },
          reason: null,
          events: ['party_updated'],
          duration_ms: 0.3,
        },
        {
          ...roll,
          seq: 901,
          purpose: 'Hot Lantern: bludgeoning damage',
          expression: '1d4+1',
          dice: [2],
          kept: [2],
          modifier: 1,
          total: 3,
        },
        {
          ...roll,
          seq: 902,
          purpose: 'Hot Lantern: fire damage',
          expression: '1d6',
          dice: [4],
          kept: [4],
          modifier: 0,
          total: 4,
        },
      ),
    )

    expect(screen.getByText('Hot Lantern: bludgeoning damage — 1d4+1: 2 + 1 = 3')).toBeTruthy()
    expect(screen.getByText('Hot Lantern: fire damage — 1d6: 4 = 4')).toBeTruthy()
    expect(screen.getByText(/"amount":4,"damage_type":"fire"/)).toBeTruthy()
  })

  it('shows an effect’s one roll, what it was for, and what each target took', async () => {
    const source = await live()
    const at = { at: '2026-12-21T19:50:00Z', session_id: 's1', version: 1 as const }

    act(() =>
      source.deliver(
        {
          ...at,
          seq: 900,
          type: 'tool_call',
          name: 'effect_damage',
          arguments: { source: 'Mill gears', dice: '2d6', damage_type: 'bludgeoning' },
          ok: true,
          result: {
            damage_rolled: 7,
            targets: [
              { takes: 'all', damage_taken: 7, target: 'brann' },
              { takes: 'half', damage_taken: 3, target: 'mira' },
            ],
          },
          reason: null,
          events: ['party_updated'],
          duration_ms: 0.3,
        },
        {
          ...at,
          seq: 901,
          type: 'roll',
          tool_call: 900,
          purpose: 'Mill gears: bludgeoning damage',
          expression: '2d6',
          dice: [3, 4],
          kept: [3, 4],
          modifier: 0,
          mode: 'normal',
          total: 7,
        },
      ),
    )

    expect(screen.getByText(/^Mill gears: bludgeoning damage — 2d6: 3 \+ 4 = 7$/)).toBeTruthy()
    expect(screen.getByText(/"takes":"half","damage_taken":3,"target":"mira"/)).toBeTruthy()
  })

  it('shows every tool call with its arguments, its rolls, and a refusal’s reason', async () => {
    await live()
    const list = screen.getByRole('list', { name: 'Tool calls' })
    const calls = within(list)

    // Newest first.
    expect([...list.children].map((item) => item.querySelector('strong')?.textContent)).toEqual([
      'update_plan',
      'apply_damage',
      'cast_fireball',
      'start_encounter',
      'update_plan',
    ])
    expect(calls.getByText('{"opponents":[{"monster":"ogre"}]}')).toBeTruthy()
    expect(calls.getByText('Ogre: initiative — 1d20-1: 11 − 1 = 10')).toBeTruthy()
    expect(calls.getByText('refused')).toBeTruthy()
    expect(calls.getByText("No tool 'cast_fireball'.")).toBeTruthy()
  })

  it('shows each turn’s tokens and its own cost', async () => {
    await live()
    const turns = within(screen.getByRole('list', { name: 'Turns' }))

    expect(turns.getByText('1200 in · 80 out · 3000 cached')).toBeTruthy()
    expect(turns.getByText('Cost $0.0500')).toBeTruthy()
    expect(turns.getByText('Cost $0.0300')).toBeTruthy()
  })

  it('names a turn without a declared action as the opening', async () => {
    const source = await live()
    const last = session.findLast((record) => record.type === 'model_turn')!
    act(() => source.deliver({ ...last, seq: 99, action: null }))

    const turns = within(screen.getByRole('list', { name: 'Turns' }))
    expect(turns.getByText('Opening')).toBeTruthy()
  })

  it('shows the active credential mode and switches it', async () => {
    await live()
    const fetch = backend(
      Promise.resolve(Response.json({ enabled: true })),
      Promise.resolve(Response.json({ mode: 'subscription', api_key_configured: true })),
    )
    const credential = within(screen.getByRole('group', { name: 'Runs on' }))

    expect(credential.getByRole('button', { name: 'API key', pressed: true })).toBeTruthy()
    fireEvent.click(credential.getByRole('button', { name: 'Subscription' }))

    await waitFor(() =>
      expect(fetch).toHaveBeenCalledWith('/api/session/credentials', {
        method: 'PUT',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ mode: 'subscription' }),
      }),
    )
  })

  it('shows the quest with its objective, and when it was accepted', async () => {
    const source = await live()
    expect(screen.queryByRole('region', { name: /^Quest/ })).toBeNull()

    act(() => source.deliver(questStarted))
    const quest = within(screen.getByRole('region', { name: 'Quest: Silence the Mill' }))
    expect(quest.getByText(/stop the lights at night/)).toBeTruthy()
    expect(quest.getByText(/Fifty gold pieces/)).toBeTruthy()
    expect(quest.getByText(/not for the truth/)).toBeTruthy()
    expect(quest.getByText('not accepted yet')).toBeTruthy()

    act(() => source.deliver(questStep('accepted', 20)))
    const steps = quest.getByRole('list', { name: 'Steps of the quest' })
    expect(steps.textContent).toContain('accepted')
    expect(steps.textContent).toContain('by call 19')
    expect(steps.querySelector('time')?.dateTime).toBe('2026-12-22T20:00:20Z')
    expect(quest.queryByText('not accepted yet')).toBeNull()
  })

  it('shows a quest that became available beside the others', async () => {
    const source = await live()
    for (const record of [questStarted, questStep('completed', 30), debtStarted]) {
      act(() => source.deliver(record))
    }

    const debt = within(screen.getByRole('region', { name: 'Quest: The Miller’s Debt' }))
    expect(debt.getByText('not accepted yet')).toBeTruthy()
    const mill = within(screen.getByRole('region', { name: 'Quest: Silence the Mill' }))
    expect(mill.queryByText('not accepted yet')).toBeNull()
  })

  it('has no scene section without a scene', async () => {
    await live()

    expect(screen.queryByRole('region', { name: /Scene/ })).toBeNull()
  })

  it('shows the scene by area and marks the trapdoor and its way until revealed', async () => {
    const source = await live()
    act(() => source.deliver(sceneStarted))
    const scene = within(screen.getByRole('region', { name: 'Scene: The Old Mill' }))
    const trapdoor = () => scene.getByRole('listitem', { name: 'Secret old-mill/a3/trapdoor' })
    const way = () => scene.getByRole('listitem', { name: 'Secret way old-mill/a3/trapdoor' })

    // The arrival first, then the areas with something to discover, in order.
    expect(scene.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
      'On the way there',
      'Arrival',
      'A3 Grain store',
      'When leaving',
    ])
    expect(trapdoor().className).toContain('undiscovered')
    expect(within(trapdoor()).getByText('undiscovered')).toBeTruthy()
    expect(within(trapdoor()).getByText('A trapdoor down to the cellar.')).toBeTruthy()
    expect(within(trapdoor()).getByText(/wisdom \(perception\) DC 13/)).toBeTruthy()
    expect(within(way()).getByText('unknown')).toBeTruthy()
    expect(within(way()).getByText('to A5 Cellar, trapdoor, under the sacks')).toBeTruthy()

    act(() => source.deliver(...trapdoorRevealed))

    expect(trapdoor().className).not.toContain('undiscovered')
    expect(within(trapdoor()).getByText(/revealed by call 3/)).toBeTruthy()
    expect(within(way()).queryByText('unknown')).toBeNull()
    expect(within(way()).getByText(/revealed by call 3/)).toBeTruthy()
    const enter = scene.getByRole('listitem', { name: 'Read-aloud old-mill/a3/enter' })
    expect(enter.className).toContain('undiscovered')
  })

  it('marks the encounters that were played, with how they ended', async () => {
    const source = await live()
    act(() => source.deliver(sceneStarted))
    const entry = (path: string) => screen.getByRole('listitem', { name: `Encounter ${path}` })
    const path = 'old-mill/rats-on-the-path'

    expect(entry(path).className).toContain('undiscovered')
    expect(within(entry(path)).getByText('not played')).toBeTruthy()
    expect(within(entry(path)).getByText(/Only if the party travels after dark/)).toBeTruthy()

    act(() => source.deliver(encounterPlayed(path, 'opponent_fled', 11)))
    expect(entry(path).className).not.toContain('undiscovered')
    expect(within(entry(path)).getByText(/played: opponents fled/)).toBeTruthy()

    act(() => source.deliver(encounterPlayed(path, 'opponent_defeated', 21)))
    expect(within(entry(path)).getByText(/played: opponents defeated/)).toBeTruthy()
    expect(within(entry('old-mill/a3/rats')).getByText('not played')).toBeTruthy()
    expect(within(entry('old-mill/angry-villagers')).getByText('not played')).toBeTruthy()
  })

  it('lists what has come up on a table, and how much is left', async () => {
    const source = await live()
    expect(screen.queryByRole('region', { name: 'Come up on tables' })).toBeNull()

    act(() => source.deliver(...rumoursHeard))

    const tables = within(screen.getByRole('region', { name: 'Come up on tables' }))
    const heard = within(tables.getByRole('list', { name: 'Rumours in Crow Creek (1 left)' }))
    expect(heard.getAllByRole('listitem').map((row) => row.textContent)).toEqual([
      '3–4trueThere are lights in the mill at night.',
      '6not trueSomething big lives under the mill.',
      '1–2The miller sold his soul.',
    ])
  })

  it('says when no API key is configured', async () => {
    await live()
    backend(
      Promise.resolve(Response.json({ enabled: true })),
      Promise.resolve(Response.json({ detail: 'no key' }, { status: 422 })),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Subscription' }))

    expect(await screen.findByText(/No API key is configured/)).toBeTruthy()
  })
})

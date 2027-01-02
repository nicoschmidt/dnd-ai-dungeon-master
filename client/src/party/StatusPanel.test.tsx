import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Character, Encounter, TableEvent } from '../contract/index.ts'
import { applyEvent, initialTableState, type TableState } from '../stream/tableState.ts'
import { StatusPanel } from './StatusPanel.tsx'

const brann: Character = {
  id: 'brann',
  name: 'Brann',
  character_class: 'Fighter',
  level: 3,
  armour_class: 16,
  max_hit_points: 28,
  current_hit_points: 17,
  temporary_hit_points: 5,
  conditions: ['prone', 'poisoned'],
  portrait: null,
}

const mira: Character = {
  ...brann,
  id: 'mira',
  name: 'Mira',
  character_class: 'Wizard',
  current_hit_points: 9,
  max_hit_points: 9,
  temporary_hit_points: 0,
  conditions: [],
}

function stateFrom(...events: TableEvent[]): TableState {
  return events.reduce(applyEvent, initialTableState)
}

const ogre: Encounter = {
  opponents: [{ id: 'ogre', name: 'Ogre', down: false, left: false, portrait: null }],
  round: 2,
  turn_order: [
    { kind: 'character', id: 'brann', name: 'Brann' },
    { kind: 'opponent', id: 'ogre', name: 'Ogre' },
    { kind: 'character', id: 'mira', name: 'Mira' },
  ],
  current_turn: 2,
  outcome: null,
}

function renderPanel(state: TableState, onOpen = vi.fn()) {
  const { party, encounter, people, quests } = state
  render(<StatusPanel {...{ party, encounter, people, quests, onOpen }} />)
  return onOpen
}

function cards(): HTMLElement[] {
  return within(screen.getByRole('list', { name: 'Characters' })).getAllByRole('listitem')
}

function turnOrder(): HTMLElement[] {
  return within(screen.getByRole('list', { name: 'Turn order' })).getAllByRole('listitem')
}

function nameOf(item: HTMLElement): string {
  return item.querySelector('.name')?.textContent ?? ''
}

function marked(items: HTMLElement[]): string[] {
  return items.filter((item) => item.hasAttribute('aria-current')).map(nameOf)
}

function segment(card: HTMLElement, name: string): string {
  return (card.querySelector(`.bar > .${name}`) as HTMLElement).style.width
}

afterEach(() => localStorage.clear())

describe('StatusPanel', () => {
  it('shows each character exactly as party_updated carries it', () => {
    renderPanel(stateFrom({ type: 'party_updated', party: [brann, mira] }))

    const [first, second] = cards()
    expect(nameOf(first)).toBe('Brann')
    expect(within(first).getByText('Fighter · level 3')).toBeTruthy()
    expect(within(first).getByTitle('Armour class').textContent).toBe('AC16')
    expect(within(first).getByText('17').tagName).toBe('STRONG')
    expect(within(first).getByText('/ 28')).toBeTruthy()
    expect(within(first).getByText('+5 temp.')).toBeTruthy()
    const conditions = within(first).getByLabelText('Conditions').children
    expect([...conditions].map((c) => c.textContent)).toEqual(['prone', 'poisoned'])
    expect(within(second).getByText('/ 9')).toBeTruthy()
    expect(within(second).queryByText(/temp\./)).toBeNull()
    expect(within(second).queryByLabelText('Conditions')).toBeNull()
  })

  it('draws the hit point bar with a segment for temporary hit points', () => {
    renderPanel(stateFrom({ type: 'party_updated', party: [brann, mira] }))

    const [first, second] = cards()
    expect(segment(first, 'current')).toBe(`${(17 / 33) * 100}%`)
    expect(segment(first, 'temporary-segment')).toBe(`${(5 / 33) * 100}%`)
    expect(segment(second, 'current')).toBe('100%')
    expect(within(first).getByRole('img').getAttribute('aria-label')).toBe(
      '17 of 28 hit points, 5 temporary',
    )
  })

  it('sets a character at 0 hit points apart, with their condition in view', () => {
    renderPanel(
      stateFrom({
        type: 'party_updated',
        party: [{ ...brann, current_hit_points: 0, conditions: ['unconscious'] }, mira],
      }),
    )

    const [first, second] = cards()
    expect(first.classList).toContain('down')
    expect(within(first).getByText('unconscious')).toBeTruthy()
    expect(second.classList).not.toContain('down')
  })

  it('shows the latest party_updated, not a merge of earlier ones', () => {
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'party_updated', party: [{ ...brann, current_hit_points: 4, conditions: [] }] },
      ),
    )

    expect(cards()).toHaveLength(1)
    expect(screen.getByText('4')).toBeTruthy()
    expect(screen.queryByText('prone')).toBeNull()
  })

  it('shows the round and the turn order from encounter_updated', () => {
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'encounter_updated', encounter: ogre },
      ),
    )

    const fight = within(screen.getByRole('region', { name: 'Fight' }))
    expect(fight.getByText('Round 2')).toBeTruthy()
    expect(turnOrder().map(nameOf)).toEqual(['Brann', 'Ogre', 'Mira'])
  })

  it('shows the opponent by name and initials, marked as the opponent', () => {
    renderPanel(stateFrom({ type: 'encounter_updated', encounter: ogre }))

    expect(turnOrder()[1].textContent).toBe('2OGOgreopponent')
  })

  it('marks the current combatant in the turn order, and their card', () => {
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'encounter_updated', encounter: ogre },
      ),
    )

    expect(marked(turnOrder())).toEqual(['Mira'])
    expect(within(turnOrder()[2]).getByText('on turn')).toBeTruthy()
    expect(marked(cards())).toEqual(['Mira'])
    expect(within(cards()[1]).getByText('on turn')).toBeTruthy()
    expect(within(cards()[0]).queryByText('on turn')).toBeNull()
  })

  it('marks the opponent in the turn order on its turn, and no card', () => {
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'encounter_updated', encounter: { ...ogre, current_turn: 1 } },
      ),
    )

    expect(marked(turnOrder())).toEqual(['Ogre'])
    expect(marked(cards())).toEqual([])
  })

  it('marks nobody once the encounter has ended', () => {
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'encounter_updated', encounter: { ...ogre, outcome: 'opponent_defeated' } },
      ),
    )

    expect(screen.getByText('Ended')).toBeTruthy()
    expect(marked(turnOrder())).toEqual([])
    expect(marked(cards())).toEqual([])
  })

  it('says so when there is nobody yet', () => {
    renderPanel(initialTableState)

    expect(screen.getByText('No characters yet.')).toBeTruthy()
  })

  it('names each of several opponents in the turn order, and says which are down', () => {
    const rats: Encounter = {
      ...ogre,
      opponents: [
        { id: 'mill-rat-1', name: 'Mill Rat 1', down: true, left: false, portrait: null },
        { id: 'mill-rat-2', name: 'Mill Rat 2', down: false, left: false, portrait: null },
      ],
      turn_order: [
        { kind: 'character', id: 'brann', name: 'Brann' },
        { kind: 'opponent', id: 'mill-rat-1', name: 'Mill Rat 1' },
        { kind: 'opponent', id: 'mill-rat-2', name: 'Mill Rat 2' },
      ],
      current_turn: 0,
    }
    renderPanel(stateFrom({ type: 'encounter_updated', encounter: rats }))

    const [, first, second] = turnOrder()
    expect([nameOf(first), first.querySelector('.opponent')?.textContent]).toEqual([
      'Mill Rat 1',
      'down',
    ])
    expect([nameOf(second), second.querySelector('.opponent')?.textContent]).toEqual([
      'Mill Rat 2',
      'opponent',
    ])
    expect([first.className, second.className]).toEqual(['down', ''])
  })

  it('tells an opponent that has left apart from one that is down', () => {
    const rats: Encounter = {
      ...ogre,
      opponents: [
        { id: 'mill-rat-1', name: 'Mill Rat 1', down: true, left: false, portrait: null },
        { id: 'mill-rat-2', name: 'Mill Rat 2', down: false, left: true, portrait: null },
      ],
      turn_order: [
        { kind: 'opponent', id: 'mill-rat-1', name: 'Mill Rat 1' },
        { kind: 'opponent', id: 'mill-rat-2', name: 'Mill Rat 2' },
        { kind: 'character', id: 'brann', name: 'Brann' },
      ],
      current_turn: 2,
    }
    renderPanel(stateFrom({ type: 'encounter_updated', encounter: rats }))

    const [down, gone] = turnOrder()
    expect([down.className, down.querySelector('.opponent')?.textContent]).toEqual(['down', 'down'])
    expect([gone.className, gone.querySelector('.opponent')?.textContent]).toEqual(['gone', 'gone'])
  })

  it('shows both opponents where one has split, and leaves the turn where it was', () => {
    const second = { ...ogre.opponents[0], id: 'ogre-2', name: 'Ogre 2' }
    const [first, split, last] = ogre.turn_order
    renderPanel(
      stateFrom(
        { type: 'party_updated', party: [brann, mira] },
        { type: 'encounter_updated', encounter: ogre },
        {
          type: 'encounter_updated',
          encounter: {
            ...ogre,
            opponents: [...ogre.opponents, second],
            turn_order: [first, split, { kind: 'opponent', id: 'ogre-2', name: 'Ogre 2' }, last],
            current_turn: 3,
          },
        },
      ),
    )

    expect(turnOrder().map(nameOf)).toEqual(['Brann', 'Ogre', 'Ogre 2', 'Mira'])
    expect(marked(turnOrder())).toEqual(['Mira'])
  })

  it('lists the opponents with their portraits before the turn order is fixed', () => {
    const rolling: Encounter = {
      ...ogre,
      opponents: [
        { id: 'mill-rat-1', name: 'Mill Rat 1', down: false, left: false, portrait: 'rat' },
        { id: 'mill-rat-2', name: 'Mill Rat 2', down: false, left: false, portrait: 'rat' },
      ],
      round: 0,
      turn_order: [],
      current_turn: null,
    }
    const onOpen = renderPanel(stateFrom({ type: 'encounter_updated', encounter: rolling }))

    const list = within(screen.getByRole('list', { name: 'Opponents' }))
    expect(list.getAllByRole('listitem').map(nameOf)).toEqual(['Mill Rat 1', 'Mill Rat 2'])
    fireEvent.click(list.getByRole('button', { name: 'Open large: Mill Rat 2' }))
    expect(onOpen).toHaveBeenCalledWith({
      name: 'Mill Rat 2',
      image: '/api/session/assets/rat',
      caption: null,
      text: [],
    })
  })

  it('shows a character’s portrait on their card and in the turn order', () => {
    const party = [{ ...brann, portrait: 'abc' }, mira]
    const onOpen = renderPanel(
      stateFrom(
        { type: 'party_updated', party },
        { type: 'encounter_updated', encounter: ogre },
      ),
    )

    for (const [first, last] of [cards(), [turnOrder()[0], turnOrder()[2]]]) {
      expect(first.querySelector('img')?.getAttribute('src')).toBe('/api/portraits/abc')
      expect(last.querySelector('.avatar')?.textContent).toBe('MI')
    }
    fireEvent.click(within(cards()[0]).getByRole('button', { name: 'Open large: Brann' }))
    expect(onOpen).toHaveBeenCalledWith({
      name: 'Brann',
      image: '/api/portraits/abc',
      caption: null,
      text: [],
    })
  })

  it('switches each list to large portraits on its own', () => {
    const state = stateFrom(
      { type: 'party_updated', party: [brann] },
      { type: 'encounter_updated', encounter: ogre },
      { type: 'people_updated', people: [{ name: 'Tobin', portrait: 'tobin' }] },
    )
    const large = () =>
      ['Turn order', 'Characters', 'People you have met'].map((name) =>
        screen.getByRole('list', { name }).classList.contains('large-portraits'),
      )
    const flip = (region: string) =>
      fireEvent.click(
        within(screen.getByRole('region', { name: region })).getByRole('switch', {
          name: 'Large portraits',
        }),
      )
    renderPanel(state)
    expect(large()).toEqual([false, false, false])

    flip('Fight')
    expect(large()).toEqual([true, false, false])
    flip('People you have met')
    flip('Party')
    flip('Fight')
    expect(large()).toEqual([false, true, true])

    // The browser keeps the choice over a reload.
    cleanup()
    renderPanel(state)
    expect(large()).toEqual([false, true, true])
  })

  it('shows the people the party has met, with a portrait or their initials', () => {
    const onOpen = renderPanel(
      stateFrom({
        type: 'people_updated',
        people: [
          { name: 'Tobin', portrait: 'tobin' },
          { name: 'Mayor Hollin', portrait: null },
        ],
      }),
    )

    const people = within(screen.getByRole('list', { name: 'People you have met' }))
    const [tobin, hollin] = people.getAllByRole('listitem')
    expect(tobin.querySelector('img')?.getAttribute('src')).toBe('/api/session/assets/tobin')
    expect(hollin.textContent).toBe('MHMayor Hollin')
    fireEvent.click(within(tobin).getByRole('button'))
    expect(onOpen).toHaveBeenCalledOnce()
  })

  it('shows the initials for a portrait that does not load', () => {
    const people = [{ name: 'Tobin', portrait: 'tobin' }]
    renderPanel(stateFrom({ type: 'people_updated', people }))
    const list = screen.getByRole('list', { name: 'People you have met' })

    fireEvent.error(list.querySelector('img')!)

    expect(list.textContent).toBe('TOTobin')
    expect(within(list).queryByRole('button')).toBeNull()
  })

  it('shows a quest by its name and how it stands', () => {
    const quest = { id: 'silence-the-mill', name: 'Silence the Mill' }
    const accepted: TableEvent = {
      type: 'quests_updated',
      quests: [{ ...quest, state: 'accepted' }],
    }
    const completed: TableEvent = {
      type: 'quests_updated',
      quests: [{ ...quest, state: 'completed' }],
    }
    renderPanel(stateFrom(accepted))
    const shown = () => screen.getByRole('list', { name: 'Quest' }).textContent
    expect(shown()).toBe('Silence the Millaccepted')
    cleanup()

    renderPanel(stateFrom(accepted, completed))
    expect(shown()).toBe('Silence the Millcompleted')
  })

  it('shows every quest the party has accepted, each as it stands', () => {
    renderPanel(
      stateFrom({
        type: 'quests_updated',
        quests: [
          { id: 'silence-the-mill', name: 'Silence the Mill', state: 'completed' },
          { id: 'the-lost-owl', name: 'The Lost Owl', state: 'accepted' },
        ],
      }),
    )

    const shown = within(screen.getByRole('list', { name: 'Quests' })).getAllByRole('listitem')
    expect(shown.map((item) => item.textContent)).toEqual([
      'Silence the Millcompleted',
      'The Lost Owlaccepted',
    ])
  })

  it('says nothing of a quest without one', () => {
    renderPanel(initialTableState)

    expect(screen.queryByText('Quest')).toBeNull()
  })

  it('has no heading for people before the party has met anyone', () => {
    renderPanel(initialTableState)

    expect(screen.queryByText('People you have met')).toBeNull()
  })
})

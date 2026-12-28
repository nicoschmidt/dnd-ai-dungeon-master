import { describe, expect, it } from 'vitest'

import type { Character, Encounter } from '../contract/index.ts'
import { en } from '../language/en.ts'
import { hitPointBar, initials, opponentsLabel } from './presentation.ts'

const brann: Character = {
  id: 'brann',
  name: 'Brann',
  character_class: 'Fighter',
  level: 3,
  armour_class: 16,
  max_hit_points: 20,
  current_hit_points: 20,
  temporary_hit_points: 0,
  conditions: [],
  portrait: null,
}

describe('initials', () => {
  it('takes the first two letters of a single name', () => {
    expect(initials('Brann')).toBe('BR')
  })

  it('takes the first letters of the first two words', () => {
    expect(initials(' ser  galen of the vale ')).toBe('SG')
  })

  it('makes do with a name of one letter, or none', () => {
    expect(initials('Q')).toBe('Q')
    expect(initials('')).toBe('')
  })
})

describe('hitPointBar', () => {
  it('measures current and temporary hit points against maximum plus temporary', () => {
    expect(hitPointBar({ ...brann, current_hit_points: 15, temporary_hit_points: 5 })).toEqual({
      current: 15 / 25,
      temporary: 5 / 25,
      low: false,
    })
  })

  it('is low at half the maximum or below, and not above it', () => {
    expect(hitPointBar({ ...brann, current_hit_points: 11 }).low).toBe(false)
    expect(hitPointBar({ ...brann, current_hit_points: 10 }).low).toBe(true)
    expect(hitPointBar({ ...brann, current_hit_points: 0 }).low).toBe(true)
  })

  it('judges low on the maximum alone, whatever the temporary hit points', () => {
    expect(hitPointBar({ ...brann, current_hit_points: 10, temporary_hit_points: 8 }).low).toBe(
      true,
    )
  })
})

describe('opponentsLabel', () => {
  const encounter = (...names: string[]): Encounter => ({
    opponents: names.map((name) => ({ id: name, name, down: false, left: false, portrait: null })) as Encounter['opponents'],
    round: 0,
    turn_order: [],
    current_turn: null,
    outcome: null,
  })

  it('names the one opponent, and counts several', () => {
    expect(opponentsLabel(encounter('Ogre'), en)).toBe('Ogre')
    expect(opponentsLabel(encounter('Mill Rat 1', 'Mill Rat 2', 'Villager'), en)).toBe(
      '3 opponents',
    )
  })
})

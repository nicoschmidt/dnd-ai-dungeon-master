import type { Character, Encounter } from '../contract/index.ts'
import type { Strings } from '../language/strings.ts'

// How the state is put into words and shapes on the screen. Pure functions
// of the state, shared by the pane, the strip and the narration.

// Two letters for a name: the first letters of its first two words, or the
// first two letters of a single word.
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean)
  const letters = words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? '').slice(0, 2)
  return letters.toUpperCase()
}

// The number of avatar colours in index.css (--avatar-1 to --avatar-5).
const AVATAR_COLOURS = 5

// A character's avatar colour, by their position in the party. Presentation
// only: the colour is not part of the character's state.
export function avatarColour(id: string, party: Character[]): number {
  const position = Math.max(0, party.findIndex((c) => c.id === id))
  return (position % AVATAR_COLOURS) + 1
}

// Who the party fights, for the header: the one opponent's name, or how many.
export function opponentsLabel(encounter: Encounter, t: Strings): string {
  const [first, ...more] = encounter.opponents
  return more.length === 0 ? first.name : t.header.opponents(encounter.opponents.length)
}

export function roundLabel(encounter: Encounter, t: Strings): string {
  if (encounter.outcome) return t.state.ended
  return encounter.round === 0 ? t.state.rollingInitiative : t.state.round(encounter.round)
}

// The bar's segments as shares of its width: current and temporary hit points
// out of the maximum plus the temporary ones. Low is half the maximum or less.
export function hitPointBar(character: Character) {
  const total = character.max_hit_points + character.temporary_hit_points
  return {
    current: total > 0 ? character.current_hit_points / total : 0,
    temporary: total > 0 ? character.temporary_hit_points / total : 0,
    low: character.current_hit_points * 2 <= character.max_hit_points,
  }
}

export function hitPointSummary(character: Character, t: Strings): string {
  return t.state.hitPointSummary(
    character.current_hit_points,
    character.max_hit_points,
    character.temporary_hit_points,
  )
}

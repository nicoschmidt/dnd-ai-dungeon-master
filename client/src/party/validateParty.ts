import type { CharacterEntry, PartyEntry } from '../contract/index.ts'
import type { Strings } from '../language/strings.ts'

// One character as the form holds it: every field as typed, and the portrait's id.
export interface CharacterRow {
  name: string
  character_class: string
  level: string
  armour_class: string
  max_hit_points: string
  current_hit_points: string
  temporary_hit_points: string
  portrait: string | null
}

export type TypedField = Exclude<keyof CharacterRow, 'portrait'>

export type RowErrors = Partial<Record<TypedField, string>>

export interface PartyValidation {
  entry: PartyEntry | null
  rows: RowErrors[]
  party: string[]
}

export function emptyRow(): CharacterRow {
  return {
    name: '',
    character_class: '',
    level: '1',
    armour_class: '',
    max_hit_points: '',
    current_hit_points: '',
    temporary_hit_points: '0',
    portrait: null,
  }
}

export function rowFromCharacter(character: CharacterEntry): CharacterRow {
  return {
    name: character.name,
    character_class: character.character_class,
    level: String(character.level),
    armour_class: String(character.armour_class),
    max_hit_points: String(character.max_hit_points),
    current_hit_points: String(character.current_hit_points ?? ''),
    temporary_hit_points: String(character.temporary_hit_points),
    portrait: character.portrait,
  }
}

const sameName = (name: string) => (character: CharacterEntry) =>
  character.name.toLocaleLowerCase() === name.trim().toLocaleLowerCase()

// The rows of an open form after the dungeon master's tools changed the party:
// what nobody has touched becomes the value as it is now, so that saving undoes
// no change. What was typed stays.
export function followParty(
  rows: CharacterRow[],
  before: CharacterEntry[],
  now: CharacterEntry[],
): CharacterRow[] {
  return rows.map((row) => {
    const was = before.find(sameName(row.name))
    const is = now.find(sameName(row.name))
    if (!was || !is) return row
    const [old, current] = [rowFromCharacter(was), rowFromCharacter(is)]
    const untouched = (Object.keys(old) as (keyof CharacterRow)[]).filter(
      (key) => row[key] === old[key],
    )
    return { ...row, ...Object.fromEntries(untouched.map((key) => [key, current[key]])) }
  })
}

function integer(text: string): number | null {
  const trimmed = text.trim()
  return /^-?\d+$/.test(trimmed) ? Number(trimmed) : null
}

// The client's half of "validated at both ends": the same constraints the
// backend's CharacterEntry and PartyEntry enforce, checked before sending.
// The messages are in the table's language.
export function validateParty(
  rows: CharacterRow[],
  messages: Strings['validation'],
): PartyValidation {
  const rowErrors: RowErrors[] = []
  const characters: CharacterEntry[] = []

  for (const row of rows) {
    const errors: RowErrors = {}
    const name = row.name.trim()
    const characterClass = row.character_class.trim()
    const level = integer(row.level)
    const armourClass = integer(row.armour_class)
    const maximum = integer(row.max_hit_points)
    const current = row.current_hit_points.trim() === '' ? null : integer(row.current_hit_points)
    const temporary = integer(row.temporary_hit_points)

    if (!name) errors.name = messages.name
    if (!characterClass) errors.character_class = messages.characterClass
    if (level === null || level < 1 || level > 20) errors.level = messages.level
    if (armourClass === null || armourClass < 0) errors.armour_class = messages.zeroOrMore
    if (maximum === null || maximum < 1) errors.max_hit_points = messages.oneOrMore
    if (row.current_hit_points.trim() !== '' && (current === null || current < 0)) {
      errors.current_hit_points = messages.currentHitPoints
    } else if (current !== null && maximum !== null && current > maximum) {
      errors.current_hit_points = messages.aboveMaximum
    }
    if (temporary === null || temporary < 0) errors.temporary_hit_points = messages.zeroOrMore

    rowErrors.push(errors)
    if (Object.keys(errors).length === 0) {
      characters.push({
        name,
        character_class: characterClass,
        level: level!,
        armour_class: armourClass!,
        max_hit_points: maximum!,
        current_hit_points: current,
        temporary_hit_points: temporary!,
        portrait: row.portrait,
      })
    }
  }

  const partyErrors: string[] = []
  const seen = new Set<string>()
  for (const row of rows) {
    const key = row.name.trim().toLocaleLowerCase()
    if (key && seen.has(key)) partyErrors.push(messages.sameName(row.name.trim()))
    seen.add(key)
  }

  const valid = characters.length === rows.length && partyErrors.length === 0
  return { entry: valid ? { characters } : null, rows: rowErrors, party: partyErrors }
}

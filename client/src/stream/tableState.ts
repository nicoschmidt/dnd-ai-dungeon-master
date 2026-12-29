import type {
  Character,
  Combatant,
  DeclaredAction,
  Encounter,
  Person,
  QuestProgress,
  Shown,
  Sketch,
  TableError,
  TableEvent,
} from '../contract/index.ts'

// What a turn tells the table, in the order it arrived: the dungeon master's
// narration, the adventure's read-aloud blocks it revealed, word for word, and
// the handouts and pictures it showed.
export type Passage =
  | { kind: 'narration'; text: string }
  | { kind: 'read_aloud'; path: string; text: string[] }
  | { kind: 'shown'; item: Shown }

export interface Turn {
  id: string
  // Null for the opening: the dungeon master sets the scene, nobody has acted.
  action: DeclaredAction | null
  // The name of the character who acted, also once they have left the party.
  speaker: string | null
  passages: Passage[]
  finished: boolean
}

// What the table shows, built from the stream's events and from nothing else.
export interface TableState {
  // True once the backend has said that no session is running.
  noSession: boolean
  turns: Turn[]
  party: Character[]
  encounter: Encounter | null
  // Everyone the party has met, in the order they were introduced.
  people: Person[]
  // Every quest the party has accepted, by name, and how it stands.
  quests: QuestProgress[]
  // The players' map. Null until the party has entered an area that has a place on one.
  sketch: Sketch | null
  error: TableError | null
  busy: boolean
  // True while the game as it is now is not on the disk.
  notSaved: boolean
}

export const initialTableState: TableState = {
  noSession: false,
  turns: [],
  party: [],
  encounter: null,
  people: [],
  quests: [],
  sketch: null,
  error: null,
  busy: false,
  notSaved: false,
}

export function applyEvent(state: TableState, event: TableEvent): TableState {
  switch (event.type) {
    case 'turn_started':
      return {
        ...state,
        busy: true,
        error: null,
        notSaved: false,
        turns: [
          ...state.turns,
          {
            id: event.turn_id,
            action: event.action,
            speaker: event.speaker,
            passages: [],
            finished: false,
          },
        ],
      }
    case 'narration_delta':
      return {
        ...state,
        turns: state.turns.map((turn) =>
          turn.id === event.turn_id
            ? { ...turn, passages: narrate(turn.passages, event.text) }
            : turn,
        ),
      }
    case 'read_aloud':
      return revealed(state, { kind: 'read_aloud', path: event.path, text: event.text })
    case 'shown':
      return revealed(state, { kind: 'shown', item: event })
    case 'turn_finished':
      return {
        ...state,
        busy: false,
        turns: state.turns.map((turn) =>
          turn.id === event.turn_id ? { ...turn, finished: true } : turn,
        ),
      }
    case 'party_updated':
      return { ...state, party: event.party }
    case 'encounter_updated':
      return { ...state, encounter: event.encounter }
    case 'people_updated':
      return { ...state, people: event.people }
    case 'quests_updated':
      return { ...state, quests: event.quests }
    case 'sketch_updated':
      // Empty where the party has just arrived: nothing of the place is known yet.
      return { ...state, sketch: event.sketch.maps.length > 0 ? event.sketch : null }
    case 'error':
      return { ...state, error: event }
    case 'not_saved':
      return { ...state, notSaved: true }
    case 'no_session':
      return { ...initialTableState, noSession: true }
  }
}

// What was revealed belongs to the turn that revealed it: the one still running.
function revealed(state: TableState, passage: Passage): TableState {
  return {
    ...state,
    turns: state.turns.map((turn, i) =>
      i === state.turns.length - 1 ? { ...turn, passages: [...turn.passages, passage] } : turn,
    ),
  }
}

// Every handout and picture the party has been shown, in the order given.
export function shownItems({ turns }: TableState): Shown[] {
  return turns.flatMap((turn) =>
    turn.passages.flatMap((passage) => (passage.kind === 'shown' ? [passage.item] : [])),
  )
}

// The next piece of narration: it continues the narration before it, and
// starts a new passage after anything revealed.
function narrate(passages: Passage[], text: string): Passage[] {
  const last = passages.at(-1)
  return last?.kind === 'narration'
    ? [...passages.slice(0, -1), { kind: 'narration', text: last.text + text }]
    : [...passages, { kind: 'narration', text }]
}

// Whether the last turn was an opening that failed: it can be started again.
export function openingFailed({ busy, error, turns }: TableState): boolean {
  return !busy && error !== null && turns.at(-1)?.action === null
}

// The fight that is running: from the start of an encounter, before the turn
// order is fixed, until its outcome.
export function runningFight({ encounter }: TableState): Encounter | null {
  return encounter && !encounter.outcome ? encounter : null
}

// Whose turn it is in a running encounter, character or opponent; null before
// the turn order is fixed and once the encounter has ended.
export function currentCombatant(encounter: Encounter | null): Combatant | null {
  if (!encounter || encounter.current_turn === null || encounter.outcome) return null
  return encounter.turn_order[encounter.current_turn] ?? null
}

// Whose turn it is, when it is a character's: the one the input preselects.
export function actingCharacterId(encounter: Encounter | null): string | null {
  const combatant = currentCombatant(encounter)
  return combatant?.kind === 'character' ? combatant.id : null
}

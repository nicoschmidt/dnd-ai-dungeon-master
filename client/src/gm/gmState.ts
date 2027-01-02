import type {
  Configuration,
  EncounterPlayed,
  JournalRecord,
  ModelTurn,
  Opponent,
  PlanUpdated,
  QuestProgress,
  QuestStarted,
  Rolled,
  RowsDrawn,
  SceneStarted,
  ToolCalled,
} from '../contract/journal.ts'

export interface ToolCallEntry {
  call: ToolCalled
  rolls: Rolled[]
}

// When a path was revealed, and by which tool call.
export interface Discovery {
  at: string
  toolCall: number | null
}

// When a quest came to stand as it does, and by which tool call.
export interface QuestStep extends Discovery {
  state: QuestProgress['state']
}

// How an encounter ended, when, and by which tool call.
export interface Ending extends Discovery {
  outcome: EncounterPlayed['outcome']
}

export interface TurnEntry {
  turn: ModelTurn
  // What this turn cost, in USD. The SDK reports the cost of a resumed agent
  // session cumulatively, so a turn's own is the difference to the turn
  // before it in the same agent session.
  cost: number | null
}

// What the game master view shows, built from the journal's records and from
// nothing else (ADR-0006).
export interface GameMasterState {
  seed: number | null
  configuration: Configuration | null
  credentialMode: Configuration['credential_mode'] | null
  // The scene a package plays, as far as it can be discovered; null without one.
  scene: SceneStarted | null
  // The quests of the game, those that became available later last; empty without one.
  quests: QuestStarted[]
  // What the party has done of each, in that order, by the quest's id.
  questSteps: Record<string, QuestStep[]>
  // Every path the party has discovered.
  discovered: Record<string, Discovery>
  // How each encounter of the adventure ended that was played, by its path.
  played: Record<string, Ending>
  // What has come up on each table whose rows come up only once, by its id.
  drawn: Record<string, RowsDrawn>
  // The current encounter's opponents, each as its last update left it.
  opponents: Opponent[]
  // Every plan the dungeon master wrote, the current one last.
  plans: PlanUpdated[]
  calls: ToolCallEntry[]
  turns: TurnEntry[]
}

export const initialGameMasterState: GameMasterState = {
  seed: null,
  configuration: null,
  credentialMode: null,
  scene: null,
  quests: [],
  questSteps: {},
  discovered: {},
  played: {},
  drawn: {},
  opponents: [],
  plans: [],
  calls: [],
  turns: [],
}

export function applyRecord(state: GameMasterState, record: JournalRecord): GameMasterState {
  switch (record.type) {
    case 'session_started':
      return {
        ...state,
        seed: record.seed,
        configuration: record.configuration,
        credentialMode: record.configuration?.credential_mode ?? null,
      }
    case 'scene_started':
      return { ...state, scene: record }
    case 'quest_started':
      return { ...state, quests: [...state.quests, record] }
    case 'credential_switch':
      return { ...state, credentialMode: record.credential_mode }
    case 'tool_call':
      return { ...state, calls: [...state.calls, { call: record, rolls: [] }] }
    case 'roll':
      return {
        ...state,
        calls: state.calls.map((entry) =>
          entry.call.seq === record.tool_call
            ? { ...entry, rolls: [...entry.rolls, record] }
            : entry,
        ),
      }
    case 'state_event':
      switch (record.event.type) {
        case 'opponent_updated':
          return { ...state, opponents: updated(state.opponents, record.event.opponent) }
        case 'revealed': {
          const discovery = { at: record.at, toolCall: record.tool_call }
          const added = Object.fromEntries(record.event.paths.map((path) => [path, discovery]))
          return { ...state, discovered: { ...state.discovered, ...added } }
        }
        case 'quests_updated': {
          // The event holds every accepted quest, also those that stand as before.
          const questSteps = { ...state.questSteps }
          for (const { id, state: stands } of record.event.quests) {
            const steps = questSteps[id] ?? []
            if (steps.at(-1)?.state === stands) continue
            questSteps[id] = [...steps, { state: stands, at: record.at, toolCall: record.tool_call }]
          }
          return { ...state, questSteps }
        }
        case 'encounter_played': {
          const { path, outcome } = record.event
          const ending = { outcome, at: record.at, toolCall: record.tool_call }
          return { ...state, played: { ...state.played, [path]: ending } }
        }
        case 'rows_drawn':
          return { ...state, drawn: { ...state.drawn, [record.event.table]: record.event } }
        case 'encounter_updated': {
          // A new encounter's opponents replace the last one's.
          const ids = new Set(record.event.encounter?.opponents.map((o) => o.id))
          return { ...state, opponents: state.opponents.filter((o) => ids.has(o.id)) }
        }
        default:
          return state
      }
    case 'plan_update':
      return { ...state, plans: [...state.plans, record] }
    case 'model_turn':
      return { ...state, turns: [...state.turns, { turn: record, cost: turnCost(state, record) }] }
  }
}

function updated(opponents: Opponent[], opponent: Opponent): Opponent[] {
  return opponents.some((o) => o.id === opponent.id)
    ? opponents.map((o) => (o.id === opponent.id ? opponent : o))
    : [...opponents, opponent]
}

function turnCost(state: GameMasterState, turn: ModelTurn): number | null {
  if (turn.total_cost_usd === null) return null
  const before = state.turns.findLast(
    (entry) =>
      entry.turn.agent_session_id === turn.agent_session_id && entry.turn.total_cost_usd !== null,
  )
  return turn.total_cost_usd - (before?.turn.total_cost_usd ?? 0)
}

// The usage the SDK reports, as numbers where it has them.
export function tokens(turn: ModelTurn): { input: number; output: number; cached: number } | null {
  const usage = turn.usage
  if (!usage) return null
  const count = (key: string) => (typeof usage[key] === 'number' ? (usage[key] as number) : 0)
  return {
    input: count('input_tokens') + count('cache_creation_input_tokens'),
    output: count('output_tokens'),
    cached: count('cache_read_input_tokens'),
  }
}

// "Ogre: initiative — 1d20-1: 11 − 1 = 10", with every die and which counted.
export function describeRoll(roll: Rolled, modes: Record<string, string>): string {
  const dice =
    roll.dice.length === roll.kept.length
      ? roll.dice.join(' + ')
      : `${roll.dice.join(', ')} → ${roll.kept.join(' + ')}`
  const modifier =
    roll.modifier === 0 ? '' : ` ${roll.modifier > 0 ? '+' : '−'} ${Math.abs(roll.modifier)}`
  const mode = modes[roll.mode] ? ` (${modes[roll.mode]})` : ''
  return `${roll.purpose} — ${roll.expression}: ${dice}${modifier} = ${roll.total}${mode}`
}

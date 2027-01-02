// A scene as the game master's stream sends it, for the tests: the example
// package's old mill (original content, tests/fixtures/the-old-mill/), cut to
// the grain store and the cellar, then the reveal of the trapdoor.
import type { EncounterPlayed, JournalRecord } from '../contract/journal.ts'

type Outcome = EncounterPlayed['outcome']
type State = 'accepted' | 'completed'

function header(seq: number) {
  const at = `2026-12-22T20:00:${String(seq).padStart(2, '0')}Z`
  return { seq, at, session_id: 's2', version: 2 }
}

export const sceneStarted: JournalRecord = {
  ...header(2),
  type: 'scene_started',
  location: 'old-mill',
  name: 'The Old Mill',
  arrival: [
    {
      path: 'old-mill/arrival',
      when: [],
      text: ['The mill wheel stands still in the weir, green with moss. The door hangs open.'],
    },
  ],
  areas: [
    {
      path: 'old-mill/a1',
      label: 'A1',
      name: 'Yard',
      read_aloud: [],
      secrets: [],
      connections: [],
      encounters: [],
    },
    {
      path: 'old-mill/a3',
      label: 'A3',
      name: 'Grain store',
      read_aloud: [
        {
          path: 'old-mill/a3/enter',
          when: [],
          text: ['Sacks of grain, gnawed open. Something scurries behind them.'],
        },
      ],
      secrets: [
        {
          path: 'old-mill/a3/trapdoor',
          gm_notes: ['A trapdoor down to the cellar.'],
          check: { ability: 'wisdom', skill: 'perception', save: false, dc: 13 },
          on_discovery: [
            {
              path: 'old-mill/a3/trapdoor/found',
              when: [],
              text: ['Under the last sack: an iron ring set in the floor.'],
            },
          ],
        },
      ],
      connections: [
        {
          to: 'old-mill/a5',
          via: 'trapdoor',
          direction: 'under the sacks',
          secret: 'old-mill/a3/trapdoor',
        },
      ],
      encounters: [{ path: 'old-mill/a3/rats', trigger: ['When anyone moves the sacks.'] }],
    },
    {
      path: 'old-mill/a5',
      label: 'A5',
      name: 'Cellar',
      read_aloud: [],
      secrets: [],
      connections: [],
      encounters: [],
    },
  ],
  on_the_way: [
    { path: 'old-mill/rats-on-the-path', trigger: ['Only if the party travels after dark.'] },
  ],
  leaving: [{ path: 'old-mill/angry-villagers', trigger: [] }],
}

export function encounterPlayed(path: string, outcome: Outcome, seq: number): JournalRecord {
  return {
    ...header(seq),
    type: 'state_event',
    stream: 'game_master',
    event: { type: 'encounter_played', path, outcome },
    tool_call: seq - 1,
  }
}

export const trapdoorRevealed: JournalRecord[] = [
  {
    ...header(3),
    type: 'tool_call',
    name: 'reveal',
    arguments: { path: 'old-mill/a3/trapdoor' },
    ok: true,
    result: {},
    reason: null,
    events: ['read_aloud', 'revealed'],
    duration_ms: 0.1,
  },
  {
    ...header(4),
    type: 'state_event',
    stream: 'game_master',
    event: { type: 'revealed', paths: ['old-mill/a3/trapdoor', 'old-mill/a3/trapdoor/found'] },
    tool_call: 3,
  },
]

// Two rumours of four have come up, then a third.
const rumour = (first: number, last: number, text: string, isTrue: boolean | null) => ({
  first,
  last,
  text: [text],
  true: isTrue,
})
const rumours = [
  rumour(3, 4, 'There are lights in the mill at night.', true),
  rumour(6, 6, 'Something big lives under the mill.', false),
  rumour(1, 2, 'The miller sold his soul.', null),
]
export const rumoursHeard: JournalRecord[] = [2, 3].map((count) => ({
  ...header(4 + count),
  type: 'state_event',
  stream: 'game_master',
  tool_call: 3,
  event: {
    type: 'rows_drawn',
    table: 'crow-creek-rumours',
    name: 'Rumours in Crow Creek',
    rows: rumours.slice(0, count),
    left: 4 - count,
  },
}))

export const questStarted: JournalRecord = {
  ...header(2),
  type: 'quest_started',
  quest: 'silence-the-mill',
  name: 'Silence the Mill',
  objective: ['Find out what is wrong at the mill, and stop the lights at night.'],
  reward: ['Fifty gold pieces from the mayor.'],
  gm_notes: ['The mayor pays for the lights stopping, not for the truth.'],
}

// One that became available during the session.
export const debtStarted: JournalRecord = {
  ...header(31),
  type: 'quest_started',
  quest: 'the-millers-debt',
  name: 'The Miller’s Debt',
  objective: ['Settle the debt with the mayor.'],
  reward: [],
  gm_notes: [],
}

export function bothQuests(mill: State, debt: State, seq: number): JournalRecord {
  return {
    ...header(seq),
    type: 'state_event',
    stream: 'table',
    event: {
      type: 'quests_updated',
      quests: [
        { id: 'silence-the-mill', name: 'Silence the Mill', state: mill },
        { id: 'the-millers-debt', name: 'The Miller’s Debt', state: debt },
      ],
    },
    tool_call: seq - 1,
  }
}

// The quest as it stands after the tool call before the record.
export function questStep(state: State, seq: number): JournalRecord {
  return {
    ...header(seq),
    type: 'state_event',
    stream: 'table',
    event: {
      type: 'quests_updated',
      quests: [{ id: 'silence-the-mill', name: 'Silence the Mill', state }],
    },
    tool_call: seq - 1,
  }
}

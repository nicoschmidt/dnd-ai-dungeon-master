// A scene as the game master's stream sends it, for the tests: the example
// package's old mill (original content, tests/fixtures/the-old-mill/), cut to
// the grain store and the cellar, then the reveal of the trapdoor.
import type { JournalRecord } from '../contract/journal.ts'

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
    },
    {
      path: 'old-mill/a5',
      label: 'A5',
      name: 'Cellar',
      read_aloud: [],
      secrets: [],
      connections: [],
    },
  ],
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

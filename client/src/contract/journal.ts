// The session journal's records, which the game master's stream carries. The
// types are generated from the backend's Pydantic models: run
// `python -m dungeon_master.journal.schema` in the repository root, then
// `npm run contract` here. See docs/session-journal.md.
import type { JournalRecord } from './journal-records.ts'

export type * from './journal-records.ts'

// A record rather than a list, so the compiler fails when a record type is
// added to the journal and not listened for here — or listed here and not in
// the journal.
const LISTENED_FOR: Record<JournalRecord['type'], true> = {
  session_started: true,
  quest_started: true,
  scene_started: true,
  tool_call: true,
  roll: true,
  state_event: true,
  plan_update: true,
  credential_switch: true,
  model_turn: true,
}

export const JOURNAL_RECORD_TYPES = Object.keys(LISTENED_FOR) as JournalRecord['type'][]

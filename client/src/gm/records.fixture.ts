// A short session as the game master's stream sends it, for the tests: the
// party enters, the ogre is met, hit and knocked prone, the plan changes, and
// a switch of credential comes between two turns.
import type { JournalRecord, Opponent } from '../contract/journal.ts'

let seq = 0
function header() {
  seq += 1
  const at = `2026-12-21T19:30:${String(seq).padStart(2, '0')}Z`
  return { seq, at, session_id: 's1', version: 1 }
}

export const ogre: Opponent = {
  id: 'ogre',
  monster: 'ogre',
  name: 'Ogre',
  armour_class: 11,
  current_hit_points: 59,
  max_hit_points: 68,
  conditions: ['prone'],
  attacks_this_turn: 0,
  left: false,
  initiative: 10,
}

const action = { text: 'I attack the ogre, 17', character_id: 'brann' }

export const session: JournalRecord[] = [
  {
    ...header(),
    type: 'session_started',
    game: 'g1',
    resumed: false,
    seed: 1234,
    configuration: {
      dungeon_master: 'agent',
      model: 'claude-opus-5',
      language: 'en',
      credential_mode: 'subscription',
      api_key_configured: true,
    },
  },
  {
    ...header(),
    type: 'tool_call',
    name: 'update_plan',
    arguments: { plan: 'Let the ogre bargain first.' },
    ok: true,
    result: {},
    reason: null,
    events: [],
    duration_ms: 0.1,
  },
  { ...header(), type: 'plan_update', tool_call: 2, plan: 'Let the ogre bargain first.' },
  {
    ...header(),
    type: 'tool_call',
    name: 'start_encounter',
    arguments: { opponents: [{ monster: 'ogre' }] },
    ok: true,
    result: { opponent: 'Ogre', rolls: [{ purpose: 'Ogre: initiative' }] },
    reason: null,
    events: ['encounter_updated', 'opponent_updated'],
    duration_ms: 0.4,
  },
  {
    ...header(),
    type: 'roll',
    tool_call: 4,
    purpose: 'Ogre: initiative',
    expression: '1d20-1',
    dice: [11],
    kept: [11],
    modifier: -1,
    mode: 'normal',
    total: 10,
  },
  {
    ...header(),
    type: 'state_event',
    stream: 'game_master',
    event: {
      type: 'opponent_updated',
      opponent: { ...ogre, current_hit_points: 68, conditions: [] },
    },
    tool_call: 4,
  },
  {
    ...header(),
    type: 'model_turn',
    turn_id: 't1',
    action,
    narration: 'The ogre looms.',
    latency_ms: 2400,
    error: null,
    model: 'claude-opus-5',
    credential_mode: 'subscription',
    agent_session_id: 'a1',
    total_cost_usd: 0.05,
    usage: { input_tokens: 1200, output_tokens: 80, cache_read_input_tokens: 3000 },
    model_usage: null,
    sdk_duration_ms: 2100,
    sdk_is_error: false,
  },
  { ...header(), type: 'credential_switch', credential_mode: 'api_key' },
  {
    ...header(),
    type: 'tool_call',
    name: 'cast_fireball',
    arguments: { at: 'ogre' },
    ok: false,
    result: {},
    reason: "No tool 'cast_fireball'.",
    events: [],
    duration_ms: 0.1,
  },
  {
    ...header(),
    type: 'tool_call',
    name: 'apply_damage',
    arguments: { target: 'opponent', amount: 9, damage_type: 'slashing' },
    ok: true,
    result: { damage_taken: 9, current_hit_points: 59 },
    reason: null,
    events: ['opponent_updated'],
    duration_ms: 0.2,
  },
  {
    ...header(),
    type: 'state_event',
    stream: 'game_master',
    event: { type: 'opponent_updated', opponent: ogre },
    tool_call: 10,
  },
  {
    ...header(),
    type: 'tool_call',
    name: 'update_plan',
    arguments: { plan: 'The ogre gets up and attacks Brann.' },
    ok: true,
    result: {},
    reason: null,
    events: [],
    duration_ms: 0.1,
  },
  { ...header(), type: 'plan_update', tool_call: 12, plan: 'The ogre gets up and attacks Brann.' },
  {
    ...header(),
    type: 'model_turn',
    turn_id: 't2',
    action,
    narration: 'The ogre falls.',
    latency_ms: 3100,
    error: null,
    model: 'claude-opus-5',
    credential_mode: 'api_key',
    agent_session_id: 'a1',
    total_cost_usd: 0.08,
    usage: { input_tokens: 1500, output_tokens: 120 },
    model_usage: null,
    sdk_duration_ms: 2900,
    sdk_is_error: false,
  },
]

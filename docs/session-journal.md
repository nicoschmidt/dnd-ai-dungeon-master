# The session journal

What a session records, so that every turn can be reconstructed afterwards:
what the model called, with which arguments, what the code rolled and
computed, what changed, and what it cost. A wrong result can then be traced to
the model, the code or the narration.
[ADR-0006](adr/0006-game-master-view-and-session-journal.md) decided that there
is a journal and what it holds; this document says what its records look like.

The authoritative declaration is the code: the Pydantic models in
`src/dungeon_master/journal/records.py`.

## Where it is

One file per session, in `DM_JOURNAL_DIR` (default `~/.dungeon-master/journal`),
named `<UTC start>-<session id>.journal.jsonl`, for example
`20261221T193000Z-3f9a1c2b7d4e.journal.jsonl`. The session id is the one the
table's event ids carry. A file is only ever appended to, one record per line,
and each line is flushed as it is written, so a crash loses nothing written
before it.

The journal holds adventure text: tool results, narration, the opponent's
state. It is kept like the adventure package
([ADR-0003](adr/0003-adventure-content-separation.md)): never committed, never
attached to an issue. The backend refuses to start when `DM_JOURNAL_DIR` lies
inside the repository's working tree, and `.gitignore` ignores
`*.journal.jsonl` as a second defence.

No record carries a credential. The session start records whether an API key
is configured, never the key, and every line passes through the same redaction
as the backend's log before it is written.

## Every record

Every line is one JSON object with this header:

| Field | Meaning |
| --- | --- |
| `seq` | The record's place in the session, from 1, without gaps. |
| `at` | When it was written, in UTC (ISO 8601). |
| `session_id` | The session's id. |
| `version` | The journal format's version, `JOURNAL_VERSION`, currently 1. |
| `type` | One of the types below. |

Records refer to each other by `seq`.

## The types

### `session_started`

The first record of every session.

| Field | Meaning |
| --- | --- |
| `seed` | Seeds the dice the code rolls, so the session's rolls can be reproduced. |
| `configuration` | `dungeon_master`, `model`, `language`, `credential_mode` at the start, and `api_key_configured`, a yes or no. |

### `tool_call`

Every call of every tool, whatever came of it: refusals of an unknown tool or
of arguments that do not fit are journaled like any other.

| Field | Meaning |
| --- | --- |
| `name`, `arguments` | As the model sent them. |
| `ok` | Whether the tool did it. |
| `result` | The data the model got back, rolls included. |
| `reason` | Why the tool refused, when it did. |
| `events` | The types of the state events the call caused; each follows as a record of its own. |
| `duration_ms` | How long the call took in the backend. |

A tool call is followed by its `roll` records, then by its `state_event`
records.

### `roll`

Every roll the code made, complete enough to check by hand: `tool_call` (the
`seq` of the call that rolled), `purpose`, `expression`, `dice` (every die as
it fell), `kept` (the dice that counted, after advantage or disadvantage),
`modifier`, `mode` and `total`.

### `state_event`

A change of state.

| Field | Meaning |
| --- | --- |
| `stream` | `table` for the events the table's stream sent; `game_master` for hidden state, which only the game master view (#34) will show. |
| `event` | The event as it was sent. A `table` event is exactly what the table received ([the event contract](event-contract.md)). |
| `tool_call` | The `seq` of the call that caused it; `null` when the players caused it, by entering the party. |

The one hidden event so far is `opponent_updated`, with the opponent's
`monster`, `current_hit_points`, `conditions`, `attacks_this_turn` and
`initiative` total, written whenever any of them changes.

### `plan_update`

An update of the dungeon master's plan, `plan`, as it wrote it through a tool.
The type is part of the format; the plan tool comes with the game master view
(#34), and until then no such record is written.

### `model_turn`

One declared action answered, written just before `turn_finished`.

| Field | Meaning |
| --- | --- |
| `turn_id`, `action` | The turn, and the declared action as the player sent it. |
| `narration` | Everything the table was told in this turn. |
| `latency_ms` | From the action's acceptance to the turn's end. |
| `error` | The error code the table was sent, when the turn failed. |
| `model`, `credential_mode` | What the turn ran on. |
| `agent_session_id` | The agent session the SDK resumes each turn. |
| `total_cost_usd` | As the SDK reports it: for a resumed session, cumulative over the session, not per turn. |
| `usage`, `model_usage` | The token usage as the SDK reports it. |
| `sdk_duration_ms`, `sdk_is_error` | The SDK's own measurement, and whether its result was an error. |

Everything from `model` on is `null` without a model, as with the stand-in,
and everything from `agent_session_id` on is `null` when the turn ended
before the SDK reported a result.

## Reading it

```bash
J=$(ls -t ~/.dungeon-master/journal/*.journal.jsonl | head -1)

# Every tool call, in one line each.
jq -c 'select(.type == "tool_call") | {seq, name, arguments, ok, reason}' "$J"

# Every roll, with the call that made it.
jq -c 'select(.type == "roll") | {tool_call, purpose, dice, modifier, total}' "$J"

# The opponent's hit points as they changed.
jq -c 'select(.event.type == "opponent_updated") | .event.opponent.current_hit_points' "$J"

# What each turn cost, as the SDK reports it.
jq -c 'select(.type == "model_turn") | {turn_id, model, credential_mode, total_cost_usd, error}' "$J"
```

## Changing the format

The format is a contract of its own, changed deliberately like
[the event contract](event-contract.md). `JOURNAL_VERSION` goes up when an
existing shape changes — a field renamed, removed or given a new meaning. A
new record type, or a new field every existing reader can ignore, does not
change it. Either way, this document changes in the same pull request.

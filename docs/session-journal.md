# The session journal

What a session records, so that every turn can be reconstructed afterwards:
what the model called, with which arguments, what the code rolled and
computed, what changed, and what it cost. A wrong result can then be traced to
the model, the code or the narration.
[ADR-0006](adr/0006-game-master-view-and-session-journal.md) decided that there
is a journal and what it holds; this document says what its records look like.

The authoritative declaration is the code: the Pydantic models in
`src/dungeon_master/journal/records.py`. From them,
`python -m dungeon_master.journal.schema` writes
`client/src/contract/journal-records.schema.json`, and `npm run contract` in
`client/` turns that into `client/src/contract/journal-records.ts`, which the
game master view is typed by. All three are committed; a test fails when the
schema is stale, and CI fails when the TypeScript is.

## Where it is

One file per session, in `DM_JOURNAL_DIR` (default `~/.dungeon-master/journal`),
named `<UTC start>-<session id>.journal.jsonl`, for example
`20261221T193000Z-3f9a1c2b7d4e.journal.jsonl`. The session id is the one the
table's event ids carry. A file is only ever appended to, one record per line,
and each line is flushed as it is written, so a crash loses nothing written
before it.

The journal holds adventure text: tool results, narration, the opponents'
state, and the scene a package plays with every secret in it. It is kept like the adventure package
([ADR-0003](adr/0003-adventure-content-separation.md)): never committed, never
attached to an issue. The backend refuses to start when `DM_JOURNAL_DIR` lies
inside the repository's working tree, and `.gitignore` ignores
`*.journal.jsonl` as a second defence.

No record carries a credential. The session start records whether an API key
is configured, never the key, and every line passes through the same redaction
as the backend's log before it is written.

## The game master's stream

The game master view, `/gm`, reads the journal as it is written, from
`GET /api/gm/stream`: every record of the session, then each new one, as
Server-Sent Events. Each event is named by the record's `type`, its data is
the record as in the file, and its id is `<session id>:<seq>`, so a reconnecting
browser resumes with `Last-Event-ID` exactly as on
[the table's stream](event-contract.md#event-ids-and-reconnecting). Without
it, the whole session is sent, and the view builds the current state from it.
When another session starts, the stream goes on with that one's records; between
two sessions the view keeps showing the last.
The view renders from these records and from nothing else.

`GET /api/gm/view` answers `{"enabled": true | false}`. With
`DM_GAME_MASTER_VIEW=false` the stream answers `404` and the view says it is
switched off; the journal is still written to its file. There is no
authentication, as for the table ([ADR-0005](adr/0005-concrete-web-stack.md)):
whoever opens `/gm` sees everything the dungeon master knows.

## Every record

Every line is one JSON object with this header:

| Field | Meaning |
| --- | --- |
| `seq` | The record's place in the session, from 1, without gaps. |
| `at` | When it was written, in UTC (ISO 8601). |
| `session_id` | The session's id. |
| `version` | The journal format's version, `JOURNAL_VERSION`, currently 5. |
| `type` | One of the types below. |

Records refer to each other by `seq`.

## The types

### `session_started`

The first record of every session. A game continued on another evening has a
session, and so a journal, for each: `game` ties them together.

| Field | Meaning |
| --- | --- |
| `game` | The id of the game, the same in every session that continues it; the name of its own [saved game](saved-games.md). |
| `resumed` | Whether the session continues a saved game. Its state then follows. |
| `seed` | Seeds the dice the code rolls, so the session's rolls can be reproduced. |
| `configuration` | `dungeon_master`, `model`, `language`, `credential_mode` at the start, and `api_key_configured`, a yes or no. |

A session that continues a game restates its state before the first turn, so
that the journal can be read on its own: the party, the encounter, the people
met, the quests the party has accepted, the players' map, the opponents, what has been revealed, which encounters were played and what has come up on
tables as `state_event` records, and the plan as a `plan_update`. None of them has a `tool_call`. The story so far is not repeated;
it is in the journals before.

### `quest_started`

A quest of the game, with what the table is not sent of it. Written for each, right after
`session_started` and before the scene, whether or not the party has accepted it. A quest that
becomes available during the session has its record after the `tool_call` that completed
another. A game without a quest has none.

| Field | Meaning |
| --- | --- |
| `quest`, `name` | The quest's id and name. |
| `objective`, `reward`, `gm_notes` | Its paragraphs, as the package has them. |

How it stands is in the `quests_updated` events, which are `table` state events: the
record's `at` and `tool_call` say when the party accepted or completed it. In a continued
game the first one restates the last step, without a `tool_call`; when that was taken is in
the journal of the evening before.

### `scene_started`

The scene a package plays, as far as it can be discovered. Written at the start of
the session, when the session plays a location of a package, and again each
time the party travels to another one, after the `tool_call`. The last one says where
the party is. The built-in fight has none.

| Field | Meaning |
| --- | --- |
| `location`, `name` | The location's id and name. |
| `arrival` | The arrival's read-aloud blocks. |
| `areas` | Each area in the package's order: its `path`, `label` and `name`, its read-aloud blocks, its secrets, its `connections` that a secret hides, and its `encounters`. |
| `on_the_way`, `leaving` | The encounters on the way there, and when the party leaves. |

A read-aloud block has its `path`, its `when` and its `text`. A secret has its
`path`, its `gm_notes`, its `check` (`ability`, `skill`, `save`, `dc`, or
`null`) and its `on_discovery` blocks. A connection has the full path of the
area it leads `to`, its `via` and `direction`, and the full path of the
`secret` that hides it; the connections no secret hides are known from the
start and are not listed. An encounter has its `path` and its `trigger`. A journal written
before played encounters were recorded has none. Everything is the location's own: no other
location's content.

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

A tool call is followed by its `roll` records, then by the `scene_started` of the
place the party has travelled to, then by its `state_event` records.

### `roll`

Every roll the code made, complete enough to check by hand: `tool_call` (the
`seq` of the call that rolled), `purpose`, `expression`, `dice` (every die as
it fell), `kept` (the dice that counted, after advantage or disadvantage, or on
a table the last roll, when earlier ones showed a row that had come up),
`modifier`, `mode` and `total`. An attack that deals damage of several types has one
`roll` for each, with the type in its `purpose`, such as `Hot Lantern: fire damage`. The
`tool_call`'s `result` names each part in `damage_parts`, with its `amount` and
`damage_type`. An effect has one `roll` for everyone it reaches, with what it comes from in
its `purpose`, such as `Falling millstone: bludgeoning damage`.

### `state_event`

A change of state.

| Field | Meaning |
| --- | --- |
| `stream` | `table` for the events the table's stream sent; `game_master` for hidden state, which only the game master's stream carries. |
| `event` | The event as it was sent. A `table` event is exactly what the table received ([the event contract](event-contract.md)). |
| `tool_call` | The `seq` of the call that caused it; `null` when the players caused it, by entering the party, and in the state a continued game starts with. |

The hidden events:

- `opponent_updated`, one per opponent that changed, with its `id`, `monster`
  id, `name`, for one in disguise the name it is `seen_as`, `size`,
  `armour_class`, `current_hit_points`, `max_hit_points`, `conditions`,
  `attacks_this_turn`, whether it has `left` the fight, and `initiative` total, written whenever any of them changes. A journal written before
  an opponent could leave has no `left`. While an opponent is in disguise, its `name` is
  what it really is, and its `id` is the one the table has. When an opponent splits, the
  call has one event for each of the two, the second with a new `id`. `size` is then smaller
  than the stat block's, and `max_hit_points` stays the stat block's. A journal written
  before an opponent could split has no `size`.
- `revealed`, one per `reveal` call that added to what the party has
  discovered, with the `paths` it added in the order revealed: a secret's
  path, then its `on_discovery` blocks', or the id of a handout or an image. Each
  path appears once in a session. The table receives only the blocks' text, as
  `read_aloud`, and what it was shown, as `shown`. The journal never holds an image.

- `encounter_played`, when a fight ends that was started by the path of one of the adventure's
  encounters: its `path` and the `outcome`. Played again, it has another event if it ends in
  another way, and the last one counts.
- `rows_drawn`, one per roll on a table whose rows come up only once: the `table`'s
  id and `name`, all `rows` that have come up so far in that order, each with the
  `first` and `last` result it covers, its `text` and whether it is `true`, and how
  many are `left`. The table's stream has nothing of it.

Together with `scene_started`, `revealed` tells the game master view what the
party has not discovered yet, and `encounter_played` which encounters are still to come.

### `plan_update`

The dungeon master's plan, `plan`, as it wrote it with `update_plan`, and the
`seq` of that `tool_call`, or `null` for the plan a continued game starts with.
Each replaces the one before; together they are the
plan's history.

### `credential_switch`

The credential mode was switched, from the game master view or with
`PUT /api/session/credentials`: `credential_mode`, which takes effect at the
next turn ([ADR-0007](adr/0007-model-credentials.md)). A refused switch writes
nothing.

### `model_turn`

One turn of the dungeon master, written just before `turn_finished`.

| Field | Meaning |
| --- | --- |
| `turn_id`, `action` | The turn, and the declared action as the player sent it; `null` when the turn is [the opening](event-contract.md#the-opening). |
| `narration` | Everything the table was told in this turn. |
| `latency_ms` | From the turn's start to its end. |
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

# What the party discovered, and by which call.
jq -c 'select(.event.type == "revealed") | {tool_call, paths: .event.paths}' "$J"

# Each opponent's hit points as they changed.
jq -c 'select(.event.type == "opponent_updated") | .event.opponent | {id, current_hit_points}' "$J"

# What each turn cost, as the SDK reports it.
jq -c 'select(.type == "model_turn") | {turn_id, model, credential_mode, total_cost_usd, error}' "$J"
```

## Changing the format

The format is a contract of its own, changed deliberately like
[the event contract](event-contract.md). `JOURNAL_VERSION` goes up when an
existing shape changes — a field renamed, removed or given a new meaning. A
new record type, or a new field every existing reader can ignore, does not
change it. Either way, this document changes in the same pull request.

# What happens when it runs

How the pieces of [the architecture](architecture.md) talk to each other at run
time: which processes there are, what starting the backend and starting a
session build, what one declared action sets in motion, and where to look when
something goes wrong.

This document follows the code, not the decision records. When the code
changes, this changes with it, in the same pull request.

## The processes

```mermaid
flowchart LR
    subgraph browser["Browser"]
        page["The page<br/>React client"]
    end

    subgraph dev["Only while developing"]
        vite["Vite dev server<br/>:5173"]
    end

    subgraph backend["uvicorn — one Python process, :8000"]
        app["FastAPI app<br/>API + built client"]
        session["Table session<br/>state · events · tools · turns"]
        sdk["Claude Agent SDK"]
    end

    cli["Claude Code CLI<br/>child process, one per turn"]
    claude["Claude API"]

    page -- "at the table" --> app
    page -- "while developing" --> vite
    vite -- "proxies /api" --> app
    app --> session
    session --> sdk
    sdk -- "stdin / stdout,<br/>JSON lines" --> cli
    cli -- "HTTPS" --> claude
```

- **At the table** there is one process: `uvicorn` serves the API and the
  built client from `client/dist`. The browser talks only to it.
- **While developing** there are two: `uvicorn` for the API, and the Vite dev
  server, which serves the client from its source with hot reload and passes
  every `/api` request through to `uvicorn`.
- **For every turn** the Agent SDK starts the Claude Code CLI as a
  child process, which talks to the Claude API and ends with the turn. The
  CLI is bundled with the `claude-agent-sdk` package; nothing has to be
  installed for it.

Everything the session holds — the party, the encounter, the opponent, the
events — lives in the memory of the `uvicorn` process. Stopping it, or a
`--reload` restart, ends the session. The game is saved after every finished
turn, so what is lost is at most the turn that was running. An open page
reconnects on its own and shows the start screen, where the game can be
[continued](#continuing-a-game).

## Starting the backend

`uvicorn dungeon_master.api.app:app` imports the module
`dungeon_master.api.app` and serves its attribute `app`. Importing the module
builds the application:

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant A as create_app<br/>(api/app.py)
    participant S as Settings<br/>(settings.py)
    participant C as CredentialSwitch
    participant T as Table

    U->>A: import dungeon_master.api.app
    A->>S: Settings()
    Note over S: DM_ variables, then .env<br/>in the directory uvicorn was started in
    A->>C: CredentialSwitch(settings)
    Note over C: api_key mode without a key<br/>stops the start here
    A->>T: Table(settings, credentials, …)
    Note over T: no session yet
    A-->>U: FastAPI app with routes and, if built, the client
```

Nothing is played yet, and nothing talks to the Claude API before the group
starts a session.

## Starting a session

The page's event stream says `no_session`, so the page shows the start screen
and asks `GET /api/start` what there is to play. The group chooses, enters its
party, and confirming that starts the session:

```mermaid
sequenceDiagram
    participant B as Browser
    participant T as Table<br/>(orchestration/table.py)
    participant L as AdventureLibrary
    participant D as AgentSdkDungeonMaster
    participant S as TableSession

    B->>T: GET /api/start
    T->>L: offers()
    Note over L: every package in DM_ADVENTURES_DIR, checked;<br/>findings go to the terminal
    T-->>B: titles, names of quests, scenes and<br/>their fights, the last party
    B->>T: POST /api/session {adventure, scene, encounter, quest, party}
    T->>L: open(adventure)
    Note over T: the system prompt: rules, language,<br/>and the scene's location or the fight
    T->>D: AgentSdkDungeonMaster(settings, credentials, system_prompt)
    T->>S: TableSession(dungeon_master, adventure, location)
    Note over S: SessionState, EventLog, Journal, ToolBox<br/>with dice seeded at random, TurnRunner
    T->>S: enter_party(party)
    S-->>B: event: party_updated, then the opening
```

With `DM_DUNGEON_MASTER=stand_in`, a `StandInDungeonMaster` takes the agent's
place and no CLI is ever started.

Everything is built for this one session: its state, its log, its journal file
and its dungeon master, and with that its agent session. Leaving the game
(`DELETE /api/session`) stops a running turn, closes the log and the journal,
and forgets the session; the saved game stays, and the party entered last, for
the form. The
table's stream and the game master's then go on with the next session, so a
second page and `/gm` follow without a reload.

The session saves its game whenever a turn has finished, and when the party is
entered or changed ([saved games](saved-games.md)), which the group can do between two
turns while no fight is running. A turn that was stopped
leaves the file as it was. When saving fails, the terminal says why, the table
gets `not_saved`, and the game goes on. The session also keeps what it saved last,
and that is what `POST /api/session/save` writes under a name: during a turn, the
game as of the turn before.

**What is played.** `DM_ADVENTURES_DIR` names the directory the adventure
packages are in, outside the repository
([ADR-0003](adr/0003-adventure-content-separation.md)). Each package is
checked with both layers of `validate-adventure` whenever it is opened, for
the list as for a start; one with findings is listed as not playable, and the
terminal has every finding. The scene plays at the location the group chose,
or, from the beginning, at the manifest's `start`. Without
`DM_ADVENTURES_DIR`, there is only iteration 001's built-in fight.

The dungeon master's system prompt holds the places of the game
([ADR-0011](adr/0011-places-and-quest-of-a-game.md)). They follow from how the game was
started, and are worked out from the package each time (`holding_of` in
`orchestration/table.py`): a game that plays a quest has the location where the quest is
given and those of its targets, one started as a scene has that one location. Of each place
the prompt has its overview, features, arrival, exits, what happens when the party leaves,
and areas; each area's notes, features, secrets, encounters and people; and the people's
roles, manner and knowledge. With several places it also has the way to each, with the
encounters there. With a quest it also has the quest itself, how to play it, and the
adventure's background. It never has a stat block, nor a location that is no place of the game.
All of it is put together by `system_prompt` in `orchestration/prompt.py` and nowhere else.
When it is longer than 100,000 characters, the backend warns in its terminal: the places of
that game are too large to tell all of them at once.

From the beginning, the prompt also holds the manifest's introduction; when the group
chose a fight to begin with, that encounter and where it happens. A quest that is given
where the adventure starts has the introduction too. After the places come the handouts and
pictures that can be shown, by id and name or caption, and the tables that are rolled on there,
by id, name and notes, without their rows. A read-aloud block reaches the table
only when the dungeon master reveals it, as a `read_aloud` event, and a handout or
a picture in the same way, as `shown`
([the event contract](event-contract.md#the-dungeon-masters-tools)). The page then
fetches the image from `GET /api/session/assets/{id}`, which serves nothing the
table may not see yet. The same route serves the portraits: an opponent's from the
start of its fight, or from when it shows itself if it was in disguise, and a
person's from the first meeting, when the dungeon master introduces them, which the
table learns from `people_updated`.

When the party goes into an area, the dungeon master calls `enter_area`, and the table
gets [the players' map](event-contract.md#the-players-map) as `sketch_updated`.

When the party sets out for another place of the game, the dungeon master calls `travel`.
Leaving, the way and the arrival are told in one turn. Every turn's prompt says where the
party is, and the tools refuse the read-aloud blocks, secrets, areas and encounters of the
other places. It also names the encounters of that place that were played, so that none is
repeated without a reason ([the tools](event-contract.md#the-dungeon-masters-tools)).

When the party takes a quest on, and when it is done, the dungeon master calls
`update_quest`, and the table gets the quest's name and state as `quests_updated`. Every
turn's prompt says how the quests of the game stand.

**Playing the whole adventure.** From the beginning, a game has all quests of the package that
can be played ([ADR-0012](adr/0012-several-quests-in-one-game.md)). `of_adventure` in
`session/holding.py` works out what it has at any moment, from the package and how its quests
stand: the quests that are available, accepted or completed, and the places where the
adventure starts, of those quests and where the party is. The dungeon master is not told of a
quest that is not available yet: neither the prompt nor a refusal names it, and its handout is
missing from the list of what can be shown. It is told to let the party find the quests where
they are given, to offer nothing the text only mentions, and not to explain why. A task that
the notes of a quest or a place describe is different, here and in a game with a single quest:
it is offered and played as the notes say, but it is no quest of the game, so `update_quest` is
not called for it and the page does not show it.

A completed quest can open others. The result of `update_quest` then has them, with the places
they add, in the same words as the system prompt (`adventure/telling.py`), and from that
moment on the tools take them: the party can travel there in the same turn. The agent session
keeps its system prompt, so the next one, when the game is continued, is the first to have
them in it.

## Continuing a game

`POST /api/session/resume` starts a session with a saved game in it. The `Table`
reads the file, opens the adventure as it is now, and builds everything as for a
new game, with a new session id, journal and dice seed. This works from a running
game too, once its turn has finished: the new session takes the running one's
place, which is then closed, and the streams go from one to the other. A game that
cannot be continued leaves the running one as it was.

A game saved under a name gets a new game id first, so it saves itself into a file
of its own ([saved games](saved-games.md#continuing-a-game)). Then, before anything
else happens:

1. The story goes into the event log, then the party, the encounter, the people met,
   the quests and the players' map. The page
   builds itself from them as after a reload.
2. The journal names the game and restates its state, the hidden part included,
   so the game master view is right from the first moment. Its turns and tool
   calls begin anew: those of the evening before are in that session's journal.

The dungeon master does not open the scene again. Its agent session is a new one
too: the old transcript is never looked for, so it does not matter whether
Claude Code still has it. The first turn's prompt instead begins with a recap:
the story word for word, the plan, what has been revealed, who has been introduced,
where the party has been, and of a running fight the order and what the stat blocks say in
words. The opponents and their
numbers follow in the turn's own prompt, [as in every turn](#one-declared-action).
From the second turn on, the agent session has the recap, as in any game. What the
dungeon master thought, but neither said nor wrote into its plan, is gone; the
system prompt tells it to keep such things in the plan
([ADR-0009](adr/0009-saved-games.md)).

## Loading the page

Before it renders anything, the page asks the backend for the table's
language: `GET /api/language`, which answers with `DM_LANGUAGE`. Every label
and message comes from the dictionary for that language, and `<html lang>`
follows it. Then it renders and opens the event stream. A different language
is a restart of the backend and a reload of the page; nothing switches while
a session runs.

## The opening

The party a session starts with publishes `party_updated` and then starts a turn
without a declared action: `TableSession.enter_party` calls the `TurnRunner` with
`None`, and the turn prompt asks the dungeon master to open the scene instead of
naming what a player declares. From the beginning of an adventure it reveals the
introduction's read-aloud blocks first; in any scene from a package, the
arrival's block that fits; the built-in fight opens from its premise. A game that
begins with a chosen fight opens with one short passage, starts that encounter by
its path and asks for initiative; at most the block of the fight's own area is
read. From there
on the turn runs exactly as below, from step 6.

The opening is started once per game. When it fails, the page shows the error
with a button that starts it again through `POST /api/session/opening`
([the event contract](event-contract.md#the-opening)).

## One declared action

The page has the table's event stream open from the moment it has rendered: one
`GET /api/session/stream`, kept open, through which every event of the session
arrives (see [the event contract](event-contract.md)). A declared action is a
separate `POST`; everything it causes comes back on that stream. While no session
is running, it is refused with `409`.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant API as API<br/>api/session.py
    participant TS as TableSession
    participant TR as TurnRunner
    participant EL as EventLog
    participant DM as AgentSdkDungeonMaster
    participant CLI as Claude Code CLI
    participant M as Claude API
    participant TB as ToolBox → rules,<br/>SessionState

    B->>API: GET /api/session/stream (stays open)
    API->>EL: subscribe(Last-Event-ID)
    B->>API: POST /api/session/actions {text, character_id}
    API->>TS: declare_action(action)
    TS->>TR: start(action)
    TR->>EL: turn_started
    EL-->>B: event: turn_started
    TR-->>API: turn_id
    API-->>B: 202 {turn_id}

    TR->>DM: take_turn(action, tools)
    Note over DM: options: env from the CredentialSwitch,<br/>the tools as an in-process MCP server,<br/>resume = the agent session so far
    DM->>CLI: query(): start the CLI, send the turn prompt
    CLI-->>DM: init {apiKeySource, session_id}
    Note over DM: apiKeySource must match the mode,<br/>else credential_mismatch, and the CLI stops
    CLI->>M: system prompt, conversation so far, prompt, tools

    loop until the model ends the turn
        M-->>CLI: streamed text
        CLI-->>DM: StreamEvent text_delta
        DM-->>TR: narration text
        TR->>EL: narration_delta
        EL-->>B: event: narration_delta
        M-->>CLI: tool_use, e.g. opponent_attack
        CLI->>DM: call mcp__dm__opponent_attack
        DM->>TB: ToolBox.call(name, arguments)
        Note over TB: validate, run the rules, change state,<br/>compare party and encounter
        TB->>EL: party_updated / encounter_updated
        EL-->>B: event: party_updated
        TB-->>DM: ToolResult (rolls included)
        DM-->>CLI: tool result
        CLI->>M: tool_result
    end

    CLI-->>DM: result {session_id, cost}
    Note over CLI: the CLI writes the whole exchange<br/>to its session transcript and exits
    DM-->>TR: done
    TR->>EL: turn_finished
    EL-->>B: event: turn_finished
```

What the steps mean:

- **2, 6 and 7:** the event log assigns each event an id and hands it to every
  open stream. A page that loads later gets the whole session replayed; one
  that reconnects after a drop gets only what it missed.
- **8 and 9:** the `POST` answers immediately. The turn runs in the
  background, and a second action while it runs gets `409`.
- **11:** the turn prompt is the declared action, or the opening, and how things
  stand: the party with its hit points and conditions; in a running fight every
  opponent with its id, whether it is standing, down or has left, its hit points, its
  size once it has split, its conditions, the attacks it has made in this turn and, if it is in disguise, what it
  really is, and how many are standing;
  the round, whose turn it is, and that only `end_turn` ends it, after which every
  opponent that follows acts in the same answer; the people whose name the party does
  not know yet; and the area the party is in. The opponents' numbers are marked as
  the dungeon master's alone. The model would otherwise count from memory.
- **10 to 13:** every turn is its own CLI run, resuming the same agent
  session, so a switch of credential takes effect at the next turn. The CLI
  keeps the conversation in its transcript; the backend keeps only the
  session's id.
- **14 to 18:** narration reaches the page token by token. The reducer in the
  client appends each `narration_delta` to the turn's text.
- **19 to 26:** the model never changes a number itself. It asks for a tool;
  the `ToolBox` checks the arguments, runs the rules, and publishes a state
  event when the party or the public encounter changed. The opponent's state
  changes too, but it is hidden and never becomes an event on the table's
  stream. The result — including every roll the code made — goes back to the
  model, which narrates from it. The call, its rolls and every change it made,
  the hidden ones included, are journaled first
  ([the session journal](session-journal.md)).
- **27 to 30:** `turn_finished` follows every `turn_started`, also when the
  turn failed; a failure is an `error` event in between. Just before it, the
  turn is journaled with its narration, its error and what the SDK reported
  it cost.

The status panel renders from `party_updated`, `encounter_updated`,
`people_updated` and `quests_updated` and from nothing else, so a number on it always came through step 22.

## Where to look

What is visible today, and where.

| You want to see | Where |
| --- | --- |
| What the table receives | the event stream |
| Requests, warnings, a failed turn, why an adventure is not playable or a game cannot be saved or continued | the backend's terminal |
| The opponents' numbers, what the party has and has not discovered, the plan, every tool call and roll, each turn's tokens and cost, and the credential switch | the game master view, `/gm` |
| Every tool call with its arguments and result, every roll, every state change — hidden ones included — and each turn's narration and cost | the session journal |
| What a game would be continued from | its [saved game](saved-games.md) |
| What the model was told and what it answered, word for word | the Claude Code session transcript |
| Which credential is in use | `GET /api/session/credentials` |
| Which language the table is in | `GET /api/language` |

### The table's events

Every event of the session, replayed from the start and then live:

```bash
curl -N http://127.0.0.1:8000/api/session/stream
```

In the browser, the same is in the developer tools: **Network**, the request
to `stream`, tab **EventStream**. The event types and their fields are in
[the event contract](event-contract.md). The opponent's numbers are never
here, by design.

### The backend's terminal

The terminal that runs `uvicorn` shows one line per HTTP request, and the
backend's own warnings and errors: a missing client build, and a failed turn —
with its traceback when the cause was unexpected. The backend redacts the API
key from the failures it logs. Informational messages are not shown: the
backend configures no logging of its own beyond uvicorn's, so only warnings
and errors get through.

### The game master view

`/gm`, in the same client: the opponents' armour class, hit points and
conditions; each quest with its objective, and when it was accepted and completed; in a
scene from a package, the place the party is at with its read-aloud blocks, secrets and
secret ways by area, each marked undiscovered until it is revealed and then with when and by which call; the dungeon master's plan and its history, every tool call with its
arguments, its rolls and its result or refusal, each turn's tokens and cost,
and the credential mode with the switch. It renders from the game master's
stream, which is the session journal as it is written
([the session journal](session-journal.md#the-game-masters-stream)), and opens
on another device as well as beside the table's page. `DM_GAME_MASTER_VIEW=false`
turns its stream off.

### The session journal

One JSON Lines file per session in `DM_JOURNAL_DIR` (default
`~/.dungeon-master/journal`), written by the tool layer and the turn runner as
the session goes: the seed, every tool call, every roll, every state event,
and one record per turn with its narration and cost. Its records and a few
`jq` recipes are in [the session journal](session-journal.md). It holds
adventure text and the opponent's numbers, so it is kept like the adventure
package; the backend refuses to start with a journal directory inside the
repository.

### The Claude Code session transcripts

The CLI writes every agent session to a JSON Lines file, one line per entry:
the prompt for each declared action, the model's text, every tool call with
its arguments, every tool result as the code returned it, and the running
cost. They are stored under `~/.claude/projects/`, in a directory named after
the agent's working directory (`DM_AGENT_DIR`, by default
`~/.dungeon-master/agent`) with every `/` and `.` replaced by `-`:

```bash
TRANSCRIPTS=~/.claude/projects/$(printf %s "$HOME/.dungeon-master/agent" | tr '/.' '--')
ls -t "$TRANSCRIPTS"/*.jsonl
```

The newest file is the current session; its name is the agent session's id.
These files hold everything the dungeon master knows, including the opponent's
numbers and, from iteration 002 on, adventure text: they are kept like the
adventure package and never attached to an issue
([ADR-0003](adr/0003-adventure-content-separation.md)).

A few `jq` recipes, for the newest session:

```bash
T=$(ls -t "$TRANSCRIPTS"/*.jsonl | head -1)

# The conversation: the opening and every declared action, and what the dungeon master said.
jq -r 'if .type == "user" and (.message.content | type) == "string"
       then "\n> " + .message.content
       elif .type == "assistant"
       then (.message.content[]? | select(.type == "text") | .text)
       else empty end' "$T"

# Every tool call, with its arguments.
jq -c 'select(.type == "assistant") | .message.content[]?
       | select(.type == "tool_use")
       | {tool: (.name | sub("mcp__dm__"; "")), input}' "$T"

# Every tool result, as the ToolBox returned it — refusals and rolls included.
jq -c 'select(.type == "user") | .message.content[]?
       | select(.type == "tool_result") | .content[0].text | fromjson' "$T"

# The session's cost so far, in USD, and the time spent waiting for the API.
jq -c 'select(.type == "cost-state") | {totalCostUSD, totalAPIDuration}' "$T" | tail -1
```

The layout of these files is Claude Code's, not this project's, and may change
with a new version of the CLI. The recipes were written against the CLI
bundled with `claude-agent-sdk` 0.2.163.

### Not visible yet

- **What the CLI does internally**, such as retries: Claude Code's own
  diagnostics, and the Agent SDK's OpenTelemetry export, which
  [ADR-0006](adr/0006-game-master-view-and-session-journal.md) keeps optional
  and which is not configured.

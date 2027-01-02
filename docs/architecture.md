# Architecture

> This document is derived from the accepted decision records in
> `docs/adr/`. It is updated in the same commit that accepts an ADR.
> If the two disagree, the ADRs are authoritative.
>
> How these components talk to each other at run time — the processes, one
> declared action step by step, and where to look when debugging — is in
> [runtime.md](runtime.md), which follows the code rather than the ADRs.

## Shape

A web application with a Python backend, in which the dungeon master is an
agent with explicit tools ([ADR-0002](adr/0002-application-form-factor.md)).
The players sit at one table and share one client view. Adventure content is
private, lives in its own repository — `dnd-ai-dungeon-master-content`, a
member of the project checked out beside this one — and is loaded at runtime
through a port rather than a path ([ADR-0003](adr/0003-adventure-content-separation.md)).
At the table the whole thing is one process: `uvicorn` serves the API and the
built client together ([ADR-0005](adr/0005-concrete-web-stack.md)). Everything
outside the fiction is kept in a session journal and shown in a separate game
master view, never on the table's screen
([ADR-0006](adr/0006-game-master-view-and-session-journal.md)).

```mermaid
flowchart TD
    subgraph table["At the table"]
        players["Players<br/>pen, paper, dice"]
        client["Web client<br/>narration log · input · party status<br/>(later: map grid)"]
        gmview["Game master view (/gm)<br/>opponent · rolls · tool calls · plan"]
    end

    subgraph backend["Backend (Python)"]
        orch["Session orchestration<br/>Claude Agent SDK"]
        tools["Tool layer<br/>the only way durable state changes"]
        rules["Rules core<br/>pure, deterministic, no model calls"]
        state["Session state<br/>party · adventure progress · what is known"]
        repo["AdventureRepository (port)<br/>+ asset endpoint with reveal check"]
        journal[("Session journal<br/>JSONL, outside the repo")]
        saves[("Saved games<br/>one file each, outside the repo")]
        portraits[("Characters' portraits<br/>images, outside the repo")]
    end

    model["Claude model API"]

    subgraph private["Private repository: dnd-ai-dungeon-master-content"]
        content[("Adventure package<br/>manifest · locations · quests · npcs · monsters · assets")]
    end

    subgraph offline["Offline, run once per adventure"]
        book["Scanned book<br/>(outside every repo)"] --> pipeline["Ingest procedure + tools<br/>(public repo, no content)"]
        pipeline --> sources[("Page transcriptions<br/>beside the package in the private repo")]
        sources --> content
    end

    players <--> client
    orch -->|"narration + state (SSE)"| client
    journal -->|"hidden events (own SSE stream)"| gmview
    tools --> journal
    orch --> journal
    state <-->|"after every turn, and on opening a game"| saves
    client -->|"declared actions (POST)"| orch
    client -->|"asset requests"| repo
    client <-->|"upload and show"| portraits
    orch <--> model
    orch --> tools
    tools --> rules
    tools --> state
    tools --> repo
    repo --> content
```

## Components

**Web client.** The shared surface at the table. React with Vite and
TypeScript ([ADR-0005](adr/0005-concrete-web-stack.md)). In the first iteration
it renders narration and takes input; the party status panel follows early, the
map grid later. It renders only what the backend sends it, which is how hidden
information stays hidden. A dice block in the input turns a roll into a line
of the declared action's text — a roll made at the table, or one the client
makes at a player's click; the backend cannot tell them apart and never rolls
for a player. Every string it shows comes from a dictionary in the table's
language, which it asks the backend for before it renders anything; the
narration is in that language because the dungeon master is told to use it.
It receives state, never markup, which is what keeps
it replaceable — by a client on a tablet, or eventually a native one — without
the backend changing.

**Transport.** Server-Sent Events carry everything the table sees: narration
arrives as `narration_delta`, durable state as `party_updated` and its
siblings, as declared in [the event contract](event-contract.md). The status
panel renders from the state events and from nothing else, so a number on the
panel always came through a tool. A declared action and the dice the player
rolled go back as an ordinary `POST`. The first turn has none: entering the party
starts it, and the dungeon master opens the scene. Event ids and the browser's own
`Last-Event-ID` carry a session across a dropped connection. See
[ADR-0005](adr/0005-concrete-web-stack.md).

**Session orchestration.** Runs the dungeon master agent via the Claude Agent
SDK: builds its context, streams narration to the client, and exposes the
tool surface. It runs the agent either on the maintainer's own Claude
subscription or on an API key, chosen by configuration and switchable between
turns; it builds the CLI's credential environment explicitly, verifies the
credential source the SDK reports, and never handles a subscription credential
itself ([ADR-0007](adr/0007-model-credentials.md)). This is the only component that depends on the Agent SDK. The
HTTP surface around it is FastAPI, confined to a thin API layer: neither the
rules core nor session state imports a web framework or the SDK, and CI fails a
build that breaks that boundary ([ADR-0005](adr/0005-concrete-web-stack.md)).

What the dungeon master is told of the adventure is put together in one place,
from the game and its state. For now the system prompt holds every place of the
game: the one where its quest is given and the quest's targets, the one scene
([ADR-0011](adr/0011-places-and-quest-of-a-game.md)), or, in a game that plays the whole
adventure, those of every quest that is open so far. A completed quest that opens others
returns them with their places, so they are played in the same session. That carries the quests an
adventure opens with, and the backend warns when the prompt grows too long. With the
first quest that follows them, the prompt will have the current place in full and
the others in short, and the travel tool will return the new place, so that
travelling stays one turn ([ADR-0012](adr/0012-several-quests-in-one-game.md)).

**Session journal.** An append-only JSON Lines file per session, at a configured
path outside the repository: every tool call with its arguments and result,
every roll the code makes with its dice, every state event, every update of the
agent's plan, and per model turn the usage, cost and credential mode. The tool
layer and orchestration write it; it contains adventure text and is kept like
the adventure package. It is a record, not persistence
([ADR-0006](adr/0006-game-master-view-and-session-journal.md)): no code restores
a game from it.

**Game master view.** A separate route, `/gm`, in the same client, fed by its
own SSE stream and rendered from the journal: opponent state, roll records, tool
calls, the agent's plan, cost per turn, and in a scene from a package what
the party has and has not discovered. The table's stream carries a closed list of event types,
enforced by a test, so nothing hidden reaches the shared screen by a rendering
mistake. The agent's plan is written through a tool, never extracted from its
reasoning. The SDK's OpenTelemetry export is an optional second layer, pointed
at a local collector only
([ADR-0006](adr/0006-game-master-view-and-session-journal.md)).

**Tool layer.** The contract between the agent and everything durable. The
agent narrates and decides; it does not mutate state by describing a
mutation. The tools of iteration 001 are listed in
[the event contract](event-contract.md#the-dungeon-masters-tools). Tool
contracts are designed from the domain, so a tool can start out backed by model
judgement and later be backed by deterministic code without anything above it
changing.

**Rules core.** Ordinary Python domain logic — dice arithmetic, attack
resolution, conditions, state transitions. It imports neither the Agent SDK
nor any model client, and is tested deterministically. It grows over
iterations as responsibility moves out of the model
([ADR-0002](adr/0002-application-form-factor.md), commitment 2).

**Session state.** What must survive a restart: party state, adventure
progress, what the players have learned. Adventure progress is where the party
is and how far its quests are: accepted or completed. The dungeon master moves the
party and records the quests' steps through tools, and the tools refuse what
belongs to a place the party is not at. The table sees a quest's name and state,
never its objective or notes
([ADR-0011](adr/0011-places-and-quest-of-a-game.md)). A game plays one quest or
the whole adventure. Its quests and places are worked out from
the package each time and not saved, so a quest brought in later is there when the
game is continued ([ADR-0012](adr/0012-several-quests-in-one-game.md)). Narrative
texture that need not survive stays in the model's context and is deliberately
not modelled here.

**Saved games.** A saved game is a snapshot of the session state and of the story
the table has read, in one versioned file outside the repository
([ADR-0009](adr/0009-saved-games.md)). Every game saves itself after every turn;
the group can also save under a name at any time, and open any saved game at any
time. A named save is a fixed point: opening it starts a game of its own from
there. The page sees only names, dates and the party, because the files hold
hidden state. Opening a game starts a new session, with a new journal and a new
agent session that is told the story, the plan and the state; the agent's
transcript is never needed. What is neither state nor story, nor in the dungeon
master's plan, does not survive. Content is saved by id, so the adventure package
has to be there. [Saved games](saved-games.md) describes the format.

**Party state.** Of each character the system holds only what it computes
*against* ([ADR-0004](adr/0004-character-state-ownership.md)): name, class and
level for narration, armour class, maximum, current and temporary hit points,
active conditions, and later position on the map. Everything else — ability
scores and modifiers, skills, attacks, spells, limited resources, inventory —
stays on the players' paper sheets, because the players roll and add
themselves and the system never needs those values to adjudicate what they
do. The line is drawn by how often the system needs a value and how quickly a
player could answer it; moving it requires a new decision record. Characters
are typed in once per campaign and corrected between fights, for a new level for
example, and the status panel shows exact hit points.
A character may also have a portrait, which is for display only
([ADR-0010](adr/0010-character-portraits.md)): the image lies in a directory
outside the repository, named by a hash of its content, and the character, the
party file and the saved game carry that id. No rule reads it, and the dungeon
master is not told of it.

**AdventureRepository.** A port, not a path. The engine asks for a scene, an
NPC or an asset by identity; the filesystem implementation resolves that
against an adventure package directory whose location comes from
configuration. Tests use an in-memory implementation with original or SRD
content, so the engine is fully testable with no private content present.
Iteration 001 has the port with what a fight needs — `monster()` and
`encounter_setup()` — and the in-memory implementation, which also carries the
built-in fight against an SRD opponent. What a package holds is specified in
[adventure-package.md](adventure-package.md), with its models in
`dungeon_master.adventure.models`, the JSON Schema generated from them under
`schemas/adventure/v1/`, and `validate-adventure`, the command the private
repository runs in its CI. The port serves every kind of entity in a package by
its id, and an asset's image as a stream. `FileSystemAdventureRepository`
checks a package with the same two layers as `validate-adventure` when it is
opened, refuses it naming every finding, and holds it in memory; only images
are read from disk when asked for. Choosing the package by configuration comes
with playing a scene from it.

Assets never reach the client as static files. They are served by an
endpoint that checks the current reveal state first, so a map the party has
not found cannot be fetched by guessing a URL.

**Ingest pipeline.** Offline, run by the maintainer in a Claude Code session
in the content repository, following the procedure in
[ingest/](ingest/README.md) ([ADR-0008](adr/0008-ingest-pipeline.md)). It has two model steps with a human
check after each:

1. **Transcription.** A model reads each page image and writes one Markdown
   file per book page, `adventures/<adventure-id>/sources/pages/<page>.md` in
   the content repository, beside the package in `package/`, in a convention this repository documents: read-aloud boxes and
   dungeon master sidebars become fenced blocks, so visibility comes from the
   book's typography. Local text recognition (Apple's Vision framework, macOS
   only) reads the same page a second time; the diff of the two readings is
   where the maintainer proofreads first. The transcription is the corrected
   layer and the input of every later step; raw recognition output is not
   kept.
2. **Structuring.** A model turns the transcription of one unit into package
   files, in reference order — the bestiary and the items first, then each
   location with its areas, quests and handouts — and `validate-adventure`
   checks each unit as it is added. `ingest-coverage` compares the package with
   the transcription in both directions, and the maintainer reviews the diff.

The scans stay outside every repository. What lives here is the procedure, the
transcription convention, the prompts and small deterministic tools in
`dungeon_master.ingest` — page crops, the recognition cross-check, the diff of
two readings, the comparison of pages and package, the regions drawn on a map — with original examples only. The tools never call a model, and
`tests/test_layer_boundary.py` holds them to it. The model steps run on the maintainer's subscription
for the maintainer's own use; an unattended run would ask the credential
question of [ADR-0007](adr/0007-model-credentials.md) again.

## Decisions

| Decision | ADR | Status |
| --- | --- | --- |
| Record architecture decisions | [ADR-0001](adr/0001-record-architecture-decisions.md) | accepted |
| Application form factor | [ADR-0002](adr/0002-application-form-factor.md) | accepted |
| Adventure content separation | [ADR-0003](adr/0003-adventure-content-separation.md) | accepted |
| Character state ownership | [ADR-0004](adr/0004-character-state-ownership.md) | accepted |
| Concrete web stack | [ADR-0005](adr/0005-concrete-web-stack.md) | accepted |
| Game master view and session journal | [ADR-0006](adr/0006-game-master-view-and-session-journal.md) | accepted |
| Model credentials: subscription or API key | [ADR-0007](adr/0007-model-credentials.md) | accepted |
| Ingest pipeline: transcribe, structure, correct | [ADR-0008](adr/0008-ingest-pipeline.md) | accepted |
| Saved games: snapshots, resumed without the transcript | [ADR-0009](adr/0009-saved-games.md) | accepted |
| Characters' portraits: images in a directory, held by id | [ADR-0010](adr/0010-character-portraits.md) | accepted |
| Where the party is and how its quest stands: state, changed by tools | [ADR-0011](adr/0011-places-and-quest-of-a-game.md) | accepted |
| A game can play the whole adventure; all its places in the prompt for now, one at a time later | [ADR-0012](adr/0012-several-quests-in-one-game.md) | accepted |

## Open

- How a player interrupts a turn while narration is still being generated. The
  transport cannot carry it today, deliberately
  ([ADR-0005](adr/0005-concrete-web-stack.md)).
- Whether limited resources — spell slots, rage uses, hit dice — ever cross
  into the state the system owns. They are outside it today
  ([ADR-0004](adr/0004-character-state-ownership.md)).
- How a story that has grown too long for one prompt is summarised
  ([ADR-0009](adr/0009-saved-games.md)).

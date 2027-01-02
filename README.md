# dnd-ai-dungeon-master

An AI Dungeon Master for tabletop Dungeons & Dragons: a group of players
sits at one table with pen, paper and dice, and the AI takes the game
master's chair — narrating the adventure, playing NPCs and monsters, asking
the players what they do, and adjudicating the results they roll.

## Status

Early. Iteration 001 — one combat encounter — is under way; see
[`docs/iterations/`](docs/iterations/README.md). What exists so far: one
process that serves the API and the built client; the table's event stream,
with narration arriving word by word; a start screen to choose what to play
and enter who plays it, or to continue a saved game, saved by itself or under a name, after which the dungeon master opens the scene, and a status panel that shows it; an input
for the declared action, with the acting character preselected; the rules of
combat in deterministic code; an opponent, the SRD's Ogre, through the
adventure port; and the dungeon master's tools, which run a whole encounter
against it — initiative, attacks, saving throws, damage, turns and the outcome
— with the opponent's numbers hidden from the table. The dungeon master is a
Claude agent, on your own Claude subscription or on an API key.

## Running it

Needs Python 3.12 or newer and Node.js. All commands run from the repository
root unless they say otherwise — the backend reads `.env` from the directory
it is started in.

What runs where, and what happens between declaring an action and reading the
narration, is in [docs/runtime.md](docs/runtime.md), with diagrams.

### Once, and again after dependencies change

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
(cd client && npm ci && npm run build)
```

- `python3 -m venv .venv` creates a Python environment of the project's own in
  `.venv`, so nothing is installed into the system's Python.
- `pip install -e '.[dev]'` installs the backend *editable*: Python imports it
  straight from `src/`, so a code change needs no reinstall. `[dev]` adds the
  test tools. This also installs the Claude Agent SDK, which brings its own
  copy of the Claude Code CLI.
- `npm ci` installs the client's dependencies exactly as `package-lock.json`
  pins them; `npm run build` type-checks the client and bundles it into
  `client/dist`, which is what the backend serves at the table.

### The dungeon master's credential

See [ADR-0007](docs/adr/0007-model-credentials.md). Configuration comes from
`DM_` environment variables or a `.env` file in the repository root, which is
never committed; `cp .env.example .env` gives you every variable with an
explanation. The backend reads it once, when it starts: after changing `.env`,
restart it.

- **On your Claude subscription** (the default): log in once with Claude Code
  itself — `claude /login`, or `claude setup-token` for a long-lived token you
  export as `CLAUDE_CODE_OAUTH_TOKEN`. The application never reads that
  credential, and an `ANTHROPIC_API_KEY` in your shell is switched off for the
  dungeon master, so it cannot silently outrank the login.
- **On an API key**: create one in the Claude Console and set
  `DM_ANTHROPIC_API_KEY` in `.env`. Start in that mode with
  `DM_CREDENTIAL_MODE=api_key`, or switch between turns:

  ```bash
  curl -X PUT http://127.0.0.1:8000/api/session/credentials \
    -H 'content-type: application/json' -d '{"mode": "api_key"}'
  ```

Each turn checks which credential the CLI actually reports and stops if it is
not the chosen one. `DM_MODEL` picks the model (default `claude-opus-5`).
Without any credential, `DM_DUNGEON_MASTER=stand_in` runs a stand-in that only
echoes what you declare.

### The table's language

`DM_LANGUAGE` sets what the table reads: the narration, and every label,
button and message on the screen. It is `de` (the default) or `en`; any other
value stops the backend at its start with a message naming the two. There is
no switch in the interface: to change the language, change `.env`, restart
the backend and reload the page. Prompts, tool names and the journal stay
English. The stand-in's echo is English in both.

### Choosing what to play

While no game is running, the page shows the start screen: the built-in fight,
and every adventure found in `DM_ADVENTURES_DIR`. That directory lies outside
this repository, which never holds adventure content
([ADR-0003](docs/adr/0003-adventure-content-separation.md)), and holds one
directory per adventure, with the package directly in it or in its
`package/`:

```
adventures/
├── one-adventure/adventure.json …
└── another-adventure/package/adventure.json …
```

**From the beginning** plays the whole adventure, over as many evenings as it takes. The
game opens where the adventure does, and the party finds the quests in the story, where
they are given. It can take on several at once, and a completed one can open others. A quest
that is brought into the package later is there when the game is continued.

For a single evening, choose one quest instead: the game begins where it is given and goes on
to its reward, and has the places of that quest only. The page lists every quest that can be
played with the levels it is meant for, first those that are available from the start. An
adventure can also be played as a scene at one of its locations, or as a single fight: the
page lists each location's encounters by their place and opponents, and the scene goes on
there once the fight is over.
These names can give the story away, so the page shows them only when asked. A
package that does not validate is listed as not playable, and the backend's
terminal names every finding; correct it and reload the page.

Then enter who plays, and the dungeon master opens the scene. It reads the
location's read-aloud blocks to the table word for word, as boxed text, and
keeps its secrets until the party discovers them. A letter or a picture the party
is given appears in the story; **Handouts and pictures** in the header opens
everything given so far again. Once the party is in an area that the package places
on a map, the button is called **Map and handouts** and also shows a sketch of the
areas the party has been in, never the dungeon master's own map.

A game saves itself after every turn and whenever the party changes, into a file
of its own in `DM_SAVES_DIR` (default `~/.dungeon-master/saves`), outside this
repository like the adventures. The start screen lists the saved games, the last
played first, with where the party is and the quests it has accepted, and
**Continue** plays on where the group stopped, also in the middle of a fight. A
game that cannot be continued is listed with the reason. **Start screen** in the
header leaves a running game between two turns; the next one needs no restart.

**Save as…** in the header keeps a moment under a name, at any time: before the
risky door, for example. The dialog lists the names in use, to replace one after
asking. Playing on does not change it, and **Play from here**
starts a game of its own from there, as often as the group likes. **Open…** shows
the same list as the start screen without leaving the game first. A saved game
copied into `DM_SAVES_DIR` is in the list at once. What a saved game holds is in
[docs/saved-games.md](docs/saved-games.md).

**Edit the party** in the header changes the characters between two fights, once the
dungeon master has finished answering: a new level, hit points after a rest, someone
who joins or leaves. During a fight it is locked.

A character can be given a portrait in the party form: a PNG, JPEG or WebP image
of up to 10 MB. The images are in `DM_PORTRAITS_DIR` (default
`~/.dungeon-master/portraits`). A party file and a saved game only name them, so
to play on another computer, copy that directory too.

### At the table: one process

```bash
.venv/bin/uvicorn dungeon_master.api.app:app --timeout-graceful-shutdown 1
```

Then open <http://127.0.0.1:8000>.

- `uvicorn` is the web server. `dungeon_master.api.app:app` names the module
  to import and the application object in it; importing the module builds the
  backend — configuration, credential and the table. A session with its
  dungeon master is built when the group starts one.
- It listens on `127.0.0.1:8000`, so only this machine can reach it. The API
  has no authentication; do not open it to a network you do not trust.
- It serves the API under `/api` and the built client from `client/dist` (or
  `DM_CLIENT_DIST`) at `/`. Without a build it serves the API only and says so
  in its log. After changing the client, run `npm run build` again.
- `--timeout-graceful-shutdown 1`: the table's event stream stays open as long
  as a browser shows the page, and without the timeout uvicorn waits for that
  browser before it stops. With it, `Ctrl+C` stops the server after a second;
  the error it logs about a cancelled request is that open stream, and
  harmless.
- Stopping it ends the session, but not the game: the start screen continues it
  from the last finished turn. **Save party** in the header and **Load party**
  in the party form take a party, current hit points included, into another
  game.

### While developing: two processes

In one terminal, the backend:

```bash
.venv/bin/uvicorn dungeon_master.api.app:app --reload --timeout-graceful-shutdown 1
```

In another, the client:

```bash
cd client && npm run dev
```

Then open <http://localhost:5173>, not port 8000.

- The Vite dev server (`npm run dev`) serves the client from its source and
  updates the page the moment a client file changes, usually without a reload.
  Every request to `/api` it passes on to the backend on port 8000, so the
  page behaves as it does at the table.
- `--reload` makes uvicorn restart the backend whenever a Python file changes.
  A restart ends the session; the page reconnects on its own and shows the
  start screen, where the game can be continued. Changes to `.env` are not watched; restart by hand.
- The build in `client/dist` plays no part here, and need not be current.

### Watching what happens

`curl -N` shows exactly the events the page receives (see
[the event contract](docs/event-contract.md)). In one shell:

```bash
curl -N http://127.0.0.1:8000/api/session/stream
```

and in another, start the built-in fight, which starts the opening, and then
declare an action:

```bash
curl -X POST http://127.0.0.1:8000/api/session \
  -H 'content-type: application/json' \
  -d '{"party": {"characters": [{"name": "Brann", "character_class": "Fighter",
       "level": 3, "armour_class": 16, "max_hit_points": 28}]}}'
curl -X POST http://127.0.0.1:8000/api/session/actions \
  -H 'content-type: application/json' -d '{"text": "I attack the ogre, 17"}'
```

The game master view at <http://127.0.0.1:8000/gm> shows what the table does
not: the opponent's numbers, the dungeon master's plan, every tool call and
roll, each turn's tokens and cost, and the switch between subscription and API
key. `DM_GAME_MASTER_VIEW=false` turns it off. What it shows comes from the
session journal, one file per session in `DM_JOURNAL_DIR` (default
`~/.dungeon-master/journal`); what the model was told and answered word for
word is in Claude Code's session transcripts. Where they are and how to read
them is in [docs/runtime.md](docs/runtime.md#where-to-look). With
`DM_DUNGEON_MASTER=stand_in`, the stand-in answers every action by echoing it,
word by word — useful for working on the stream without a model.

### Tests

```bash
.venv/bin/pytest
(cd client && npm test && npm run lint && npm run build)
```

No test calls a model; they need no credential.

**After changing the event contract** in `src/dungeon_master/events/`,
regenerate the schema and the client's types, and commit both:

```bash
.venv/bin/python -m dungeon_master.events.schema
(cd client && npm run contract)
```

**After changing the adventure models** in
`src/dungeon_master/adventure/models.py`, regenerate the adventure schemas and
commit them:

```bash
.venv/bin/python -m dungeon_master.adventure.schema
```

To check an adventure package, as the private content repository does in its
CI ([adventure-package.md](docs/adventure-package.md#validation)):

```bash
.venv/bin/validate-adventure tests/fixtures/the-old-mill
```

The ingest tools (`ingest-crop`, `ingest-recognise`, `ingest-compare`,
`ingest-coverage`, `ingest-regions`) are installed with the `ingest` extra and described in
[docs/ingest/](docs/ingest/README.md#the-tools).

## Code layout

The backend package is layered as
[ADR-0005](docs/adr/0005-concrete-web-stack.md) commits it to be, one package
per component of the [architecture](docs/architecture.md):

| Package | Component | May import |
| --- | --- | --- |
| `dungeon_master.api` | API layer | FastAPI — the only package that may |
| `dungeon_master.orchestration` | Session orchestration | Claude Agent SDK — the only package that may |
| `dungeon_master.tools` | Tool layer | rules core, session state, events, journal — neither a web framework nor the SDK |
| `dungeon_master.events` | The table's event contract | session state — neither a web framework nor the SDK |
| `dungeon_master.rules` | Rules core | neither a web framework nor the SDK |
| `dungeon_master.session` | Session state | neither a web framework nor the SDK |
| `dungeon_master.adventure` | AdventureRepository port, content models | rules core — neither a web framework nor the SDK |
| `dungeon_master.ingest` | The ingest tools: crops, text recognition, comparison, regions on a map ([docs/ingest/](docs/ingest/README.md)) | neither a web framework nor the SDK: no model calls |
| `dungeon_master.journal` | The session journal ([docs/session-journal.md](docs/session-journal.md)) | neither a web framework nor the SDK |
| `dungeon_master.saves` | The saved games ([docs/saved-games.md](docs/saved-games.md)) and the characters' portraits | adventure, events, rules core, session state — neither a web framework nor the SDK |

The last eight rows are enforced, not merely intended:
`tests/test_layer_boundary.py` fails on any such import, and CI runs it on
every pull request.

The client lives in `client/` (Vite, React, TypeScript), the tests for the
backend in `tests/`.

## Documentation

- [Vision and scope](docs/vision.md)
- [Architecture](docs/architecture.md)
- [The table's event contract](docs/event-contract.md) — what the shared
  screen receives, and what it sends
- [What happens when it runs](docs/runtime.md) — processes, the flow of one
  declared action, and where to look when debugging
- [The session journal](docs/session-journal.md) — what a session records,
  and how to read it
- [Saved games](docs/saved-games.md) — what is saved, and how the format
  changes
- [Decision records](docs/adr/README.md)
- [Process](docs/process.md) — how work moves from idea to merge, following
  [ai-dev-process](https://github.com/nicoschmidt/ai-dev-process)
- [Working agreements for AI assistants](CLAUDE.md) — this project's part;
  the shared rules are in [.claude/rules/process/](.claude/rules/process/)
- [Scripts](scripts/README.md) — the handover tooling and the repository
  guards

## Adventure content

This repository contains no adventure material and never will. Adventure
content is copyrighted, is kept outside this repository, and is loaded by
the application at runtime. See
[ADR-0003](docs/adr/0003-adventure-content-separation.md). CI fails a pull
request that adds adventure content paths, binaries or images, or test
fixtures without a stated provenance; see
[`scripts/README.md`](scripts/README.md#repository-guards).

## Licence

Code is licensed under the terms in [LICENSE](LICENSE).

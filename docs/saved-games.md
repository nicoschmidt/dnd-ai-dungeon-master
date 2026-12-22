# Saved games

What a saved game holds, where it is, and how its format changes.
[ADR-0009](adr/0009-saved-games.md) decided that a game is saved as a snapshot
and resumed from it alone; this document says what the file looks like.

The authoritative declaration is the code: the Pydantic models in
`src/dungeon_master/saves/game.py`. Reading and writing the files is
`src/dungeon_master/saves/files.py`.

## Where it is

One file per game, `<game id>.game.json`, in `autosave/` below `DM_SAVES_DIR`
(default `~/.dungeon-master/saves`). It is written when a turn has finished, a
failed one included, and when the party is entered or changed. The new file is
written beside the old one and then takes its place in one step, so a crash
leaves the old one intact.

The file's name is what the game is opened by, so a copy under another name is
a game of its own: a way to keep a moment, until the group can save under a name
(#135). Deleting a game is deleting its file.

A saved game holds adventure text and hidden state: the opponents' hit points,
the plan, what is still undiscovered by omission. The journal's rules apply
([ADR-0003](adr/0003-adventure-content-separation.md)): never committed, never
attached to an issue. The backend refuses to start when `DM_SAVES_DIR` lies
inside the repository's working tree, and `.gitignore` ignores `*.game.json` as
a second defence. No file carries a credential: it passes through the same
redaction as the journal before it is written.

## What it holds

| Field | Meaning |
| --- | --- |
| `version` | The format's version, `SAVE_VERSION`, currently 1. |
| `game` | Which game it is, the same in every session that continues it: its `id`, when it was `started`, the `adventure` and the `location` by id (both `null` in the built-in fight), and whether it is played `from_beginning`. |
| `last_played` | When it was saved last, in UTC. |
| `state` | The session's state: the `party`, the `encounter`, the `opponents`, the reported `initiative`, the `plan` and the `revealed` paths. |
| `story` | The finished turns as the table read them: `turn_started`, `narration_delta`, `read_aloud`, `error` and `turn_finished` events ([the event contract](event-contract.md#events)), with the pieces of narration between two other events joined into one. |

Content of the adventure is named by id and not copied: an opponent has its
`monster`'s id and its own hit points, not the stat block. A corrected package
therefore reaches a game that is already running.

It holds no settings. Model, language and credential mode are those of the
evening the game is continued.

## Continuing a game

A new session starts with the saved game in it
([what happens when it runs](runtime.md#continuing-a-game)). A game that cannot
be continued stays on the start screen with one of these reasons; the backend's
terminal has the details:

| `problem` | Meaning |
| --- | --- |
| `unreadable` | The file is not a saved game, or it is damaged. |
| `newer_version` | It was saved by a newer version of the application. |
| `adventure_missing` | Its adventure is not in `DM_ADVENTURES_DIR`. |
| `adventure_refused` | Its adventure's package does not validate. |
| `scene_missing` | The package no longer has the location, or nothing to play there. |
| `monster_missing` | The package no longer has a monster of the running fight. |

Two things may be missing without stopping the game, and are dropped with a
warning in the terminal: a revealed path, whose text the story still has, and an
opponent of a fight that is over.

## Changing the format

An addition is free: a new field gets a default that says what it means for a
game saved before it existed, and leaves `SAVE_VERSION` alone. A changed shape —
a field renamed, removed or given a new meaning — raises it, and comes with the
code that lifts an older game. That includes the shape of the events in the
story. Either way, this document changes in the same pull request.

`tests/fixtures/saves/` keeps one saved game per version, played on the example
package, and a test reads all of them. A new version adds its file; the files
that are there never change.

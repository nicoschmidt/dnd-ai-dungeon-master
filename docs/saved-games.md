# Saved games

What a saved game holds, where it is, and how its format changes.
[ADR-0009](adr/0009-saved-games.md) decided that a game is saved as a snapshot
and resumed from it alone; this document says what the file looks like.

The authoritative declaration is the code: the Pydantic models in
`src/dungeon_master/saves/game.py`. Reading and writing the files is
`src/dungeon_master/saves/files.py`.

## Where it is

Every saved game is one file in `DM_SAVES_DIR` (default
`~/.dungeon-master/saves`). There are two kinds, in the same format:

| File | Written |
| --- | --- |
| `autosave/<game id>.game.json` | By the game itself: when a turn has finished, a failed one included, and when the party is entered or changed. |
| `<name>.game.json` | When the group saves under a name, at any time. It holds the game as of its last finished turn, and playing on never changes it. |

A new file is written beside the old one and then takes its place in one step, so
a crash leaves the old one intact.

A game is opened by where its file is, so a file copied into the directory is in
the list at once, under the name the file has. A name must be one a file can
have: not empty, no space at either end, no dot at the beginning, none
of `/ \ : * ? " < > |`, no control character, and at most 200 bytes. A name in
use is replaced only after asking. Deleting or renaming a saved game is deleting
or renaming its file.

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
| `game` | Which game it is, the same in every session that continues it: its `id`, when it was `started`, the `adventure` and the `location` it began at by id (both `null` in the built-in fight), whether it is played `from_beginning`, the path of the `encounter` it began with, and the id of the `quest` it plays, if the group chose one. A game saved before a quest could be played has none. Also whether it plays the `whole_adventure`, with all its quests and without a single one; `false` in a game saved before that could be played, which goes on as it was. |
| `last_played` | When it was saved last, in UTC. |
| `state` | The session's state: the `party`, the `encounter`, the `opponents`, the reported `initiative`, the `plan`, the `revealed` paths, and the `people` the party has met, each by id with what it calls them until it learns their name; none in a game saved before anyone could be introduced. Also the `location` the party is at, by id; in a game saved before the party could travel, it is the one the game began at. The paths of the areas `entered`, and the `area` the party is in; none in a game saved before they were recorded. How the `quests` stand, `accepted` or `completed`, each by its id; only those the party has accepted, so empty at first. And the rows `drawn` from tables whose rows come up only once, each by the `table`'s id and the first `result` it covers; none in a game saved before tables were rolled on. How the adventure's encounters that were `played` ended, by path, and the path of the one that is running as `fight`; none in a game saved before they were recorded, and a fight that was running then leaves nothing when it ends. |
| `story` | The finished turns as the table read them: `turn_started`, `narration_delta`, `read_aloud`, `shown`, `error` and `turn_finished` events ([the event contract](event-contract.md#events)), with the pieces of narration between two other events joined into one. In a game saved before `turn_started` had a `speaker`, the name is taken from the party when the game is continued. |

Content of the adventure is named by id and not copied: an opponent has its
`monster`'s id, the id of the `person` it is, if any, the id of the monster it is
`seen_as` while it is in disguise, its own `size` and hit points, and whether it has
`left` the fight, not the stat block. In a fight saved before an opponent could leave
one, none has; in one saved before there were disguises, nobody is in one; and in one
saved before an opponent could split, each has the size of its stat block. A corrected
package therefore reaches a game that is already running.

Nor are the quests and places of a game saved. They are worked out from the package each
time: for a game that plays the adventure, every quest that is available by how the saved ones
stand, and their places ([ADR-0012](adr/0012-several-quests-in-one-game.md)). So a quest the
package gets later is there when the game is continued. A quest's id must not change while a
game names it: under a new one, a quest the party has completed would be there to take on again.

It holds no settings. Model, language and credential mode are those of the
evening the game is continued.

## Continuing a game

A new session starts with the saved game in it
([what happens when it runs](runtime.md#continuing-a-game)). A game's own save
continues that game. A save under a name starts a game of its own from that
moment, with a new `id` and its own file in `autosave/` from its first turn on,
so the named one can be opened again. A game that cannot
be continued stays in the list with one of these reasons; the backend's
terminal has the details:

| `problem` | Meaning |
| --- | --- |
| `unreadable` | The file is not a saved game, or it is damaged. |
| `newer_version` | It was saved by a newer version of the application. |
| `adventure_missing` | Its adventure is not in `DM_ADVENTURES_DIR`. |
| `adventure_refused` | Its adventure's package does not validate. |
| `scene_missing` | The package no longer has a place of the game, or nothing to play there. In a game that plays the adventure, only the place the party is at counts. |
| `quest_missing` | The package no longer has the quest the group chose to play. |
| `monster_missing` | The package no longer has a monster of the running fight. |

Seven things may be missing without stopping the game, and are dropped with a
warning in the terminal: a revealed path, whose text the story still has, a
person the party has met, an area it has been in, an encounter it has played, a row that has
come up on a table, an opponent of a fight that is over, and, in a game that plays the
adventure, a quest the party has accepted or completed.

A character's portrait is saved as its id
([ADR-0010](adr/0010-character-portraits.md)). Where the image is missing, the page
shows the initials.

## Changing the format

An addition is free: a new field gets a default that says what it means for a
game saved before it existed, and leaves `SAVE_VERSION` alone. A changed shape —
a field renamed, removed or given a new meaning — raises it, and comes with the
code that lifts an older game. That includes the shape of the events in the
story. Either way, this document changes in the same pull request.

`tests/fixtures/saves/` keeps one saved game per version, played on the example
package, and a test reads all of them. A new version adds its file; the files
that are there never change.

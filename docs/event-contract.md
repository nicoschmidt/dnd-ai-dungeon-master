# The table's event contract

What the shared screen receives from the backend, and what it sends back.
[ADR-0005](adr/0005-concrete-web-stack.md) decided the shape — Server-Sent
Events for narration and state, an ordinary `POST` for the declared action, a
contract typed at both ends. This document says what each part means.

The authoritative declaration is the code: the Pydantic models in
`src/dungeon_master/events/contract.py`. From them,
`python -m dungeon_master.events.schema` writes
`client/src/contract/table-events.schema.json`, and `npm run contract` in
`client/` turns that into `client/src/contract/table-events.ts`. All three are
committed. A test fails when the schema is stale, and CI fails when the
TypeScript is.

The contract is versioned (`CONTRACT_VERSION`, currently 4) and changed
deliberately, like the adventure schema. The version goes up when an existing
shape changes — a field renamed, removed or given a new meaning. An addition
that every existing reader can ignore does not change it.

## Endpoints

| Route | Does |
| --- | --- |
| `GET /api/start` | What the start screen shows, a `StartScreen`: the saved games, every adventure in `DM_ADVENTURES_DIR` and the party entered last since the backend started. See [the start screen](#the-start-screen). |
| `POST /api/session` | Start a session. Body: a `SessionStart`. Answers `204`; the party and [the opening](#the-opening) arrive on the stream. `409` while a session is running. `422` for a body that does not fit, a party of nobody, or an adventure, scene or encounter that cannot be played. |
| `POST /api/session/resume` | Open a saved game in a new session, in the place of the running one, if there is one. Body: a `SessionResume`. Answers `204`; the story, the party and the encounter arrive on the stream. `409` while a turn is running. `422` for a body that does not fit, or a game that is not there or cannot be continued; a running session then goes on. |
| `GET /api/session/assets/{id}` | An image the table may see, by the id in `shown`, `encounter_updated` or `people_updated`: one the party has been shown, the portrait of an opponent from the start of its fight, or from when it shows itself if it was in disguise, or of a person from their introduction. Every other gets the same `404`: unknown, not to be seen yet, or for the dungeon master alone. |
| `POST /api/portraits` | Keep an image as a character's portrait. Body: the image itself, a PNG, JPEG or WebP of at most 10 MB. Answers `201` with its `id`. `415` when the content is none of these, `413` when it is larger. Needs no session. See [portraits](#portraits). |
| `GET /api/portraits/{id}` | A portrait, by the id a character has. `404` when there is none, and the page shows the initials. |
| `POST /api/session/save` | Save the running game under a name, at any time. Body: a `SessionSave`. Answers `204`. `409` when the name is in use and `replace` is false. `422` for a name no file can have. `500` when the file cannot be written; the backend's terminal says why. |
| `GET /api/session/game` | What is being played, a `GamePlayed`: the adventure's title and the scene's name. The page suggests a name to save under from it. |
| `DELETE /api/session` | End the running session, a running turn included. The game stays saved as of its last finished turn. Answers `204`, also when none is running. |
| `GET /api/session/stream` | The table's event stream, `text/event-stream`. Opened once by the page and kept open, from one session into the next. |
| `POST /api/session/actions` | Declare an action. Body: a `DeclaredAction`. Answers `202` with the `turn_id`; everything the turn produces arrives on the stream. `409` while a turn is still running — interrupting the dungeon master is deliberately not possible (ADR-0005) — and while the party is empty. `422` for a body that does not fit, or a `character_id` that is not in the party. |
| `POST /api/session/opening` | Start the opening again after it failed. No body. Answers `202` with the `turn_id`, like an action. `409` unless the last turn was an opening that failed, and while the party is empty. |
| `GET /api/language` | The table's language, `{"language": "de" \| "en"}`, as `DM_LANGUAGE` configures it. The page asks once, before it renders anything; a page that cannot reach it starts in `de`. Not part of the generated contract: it is configuration, not an event. |
| `GET /api/gm/stream`, `GET /api/gm/view` | The game master's stream and whether it runs. Not part of this contract: it carries the session journal's records ([the session journal](session-journal.md#the-game-masters-stream)). |
| `PUT /api/session/party` | Enter the party. Body: a `PartyEntry`. Replaces the whole party, answers `200` with it, and publishes `party_updated`. The first party comes with `POST /api/session`; this changes it, before the first fight and after every one that has ended. `409` while a fight is running, from its start, before the turn order is fixed, until it has an outcome: only the dungeon master's tools change the party then. `409` also while a turn is running, so that nothing a tool changes is overwritten. `422` for a party that does not fit. |

One table, in one process, with one session at a time or none. A session lives
until the group leaves it, or the backend stops; the game it plays is saved and
can be continued in another ([saved games](saved-games.md)). While none is running, every
route that needs one answers `409`.

### Event ids and reconnecting

Every event has an id of the form `<session id>:<sequence number>`, starting at
1. The browser's `EventSource` remembers the last id it received, reconnects on
its own after a dropped connection, and sends that id as `Last-Event-ID`. The
stream then begins with the first event after it, so nothing is missed and
nothing arrives twice.

A session that continues a saved game begins with the story so far, as the
events that told it with each run of narration in one piece, then
`party_updated`, `encounter_updated`, `people_updated` and `sketch_updated`. The page
needs no case of its own for it: it is a reload.

Without `Last-Event-ID` — a fresh page, a reload, `curl -N` — the stream begins
with the first event of the session, so a reloaded page rebuilds its narration
log and party state. An id from another session means that one has ended
since; that client is also sent the whole of the session running now.

The stream outlasts a session. When one ends, or while none is running, it
sends `no_session`, with the id `none:0` that belongs to no session; when the
next one starts, its events follow. Every open page moves with it on its own.
The game master's stream follows from session to session too, and says nothing
in between.

The whole session is held in memory. For one evening that is small; bounding it
is a refinement for when it is not. While no event is due, the stream sends an
SSE comment line every 15 seconds to keep the connection alive.

The client keeps its state in `client/src/stream/`: a reducer that builds the
table's state from events alone, and a hook that listens for every event type
by name. It notices another session, or none, by the changed session id in the
event ids, and rebuilds its state instead of appending to it.

The status panel (`client/src/party/StatusPanel.tsx`) is the table screen's
state pane, beside the narration. It renders the party, the encounter and the
people the party has met, and the quests it has accepted, from that state, which is to
say from `party_updated`, `encounter_updated`, `people_updated` and `quests_updated`
and nothing else: one card per character; each quest by name, accepted or completed; the opponents by name and portrait, in the turn order once it is
fixed, those that are down or have left marked, whoever acts now marked; and the people by
name and portrait. A portrait, a character's own included, opens large, and where there is none, or it does
not load, the initials stand in its place. The fight, the party and the people each
have a switch between small round portraits and large square ones. The pane grows with the
window, and its border can be dragged, or moved with the arrow keys; a double
click puts it back (`client/src/PaneDivider.tsx`). The browser keeps both
choices, which are no part of the game. Below 1024 px a compact strip above the
narration (`client/src/party/StateStrip.tsx`) takes its place, rendered from
the same state. The input below the narration preselects and marks the
character whose turn `encounter_updated` says it is.

## Events

Every event names its type twice: as the SSE `event:` field, so the client
listens for it by name, and as `type` inside the JSON payload, so a payload is
self-describing on its own. Every field is always present; a field without a
value is `null`.

The list is closed. `TableEvent` is a discriminated union, and an event that is
not on it cannot be built, let alone sent. Hidden information — the opponents'
numbers, roll records, tool calls, the plan — has no event type here at all; it
belongs to the game master's stream
([ADR-0006](adr/0006-game-master-view-and-session-journal.md)).
`tests/test_game_master_view.py` holds the list and fails when the contract
has a type off it, or when the stream sends one during a fight.

| Event | Carries | Meaning |
| --- | --- | --- |
| `turn_started` | `turn_id`, `action`, `speaker` | The dungeon master is answering. `action` is the `DeclaredAction` exactly as the player sent it, or `null` when the turn is [the opening](#the-opening). `speaker` is the name of the acting character at that moment, or `null` when nobody in particular acts: the story keeps it when the character leaves the party. |
| `narration_delta` | `turn_id`, `text` | The next piece of narration, in the order the model wrote it. Concatenating the deltas of a turn gives its narration. |
| `turn_finished` | `turn_id` | The dungeon master is done with this turn. The next action may be declared. Sent after every `turn_started`, also when the turn failed. |
| `party_updated` | `party` | The whole party, after a tool or the group changed it. Never a difference: the latest event is the truth. |
| `encounter_updated` | `encounter` | The public state of the encounter after a tool changed it, or `null` when there is none. Each of its `opponents` has an `id`, a `name`, whether it is `down`, whether it has `left` a fight that goes on, and its `portrait`: the id to fetch it by, or `null` if there is none for the players. One in disguise has the `id`, `name` and `portrait` of what it looks like until it shows itself; the `id` stays. |
| `people_updated` | `people` | Everyone the party has met, in that order, after the dungeon master introduced or named someone: each with a `portrait`, as for an opponent, and a `name`, which is a description such as "thin man" until the party learns the name. The person's id is not in it, since it tells the name. |
| `quests_updated` | `quests` | Every quest the party has accepted, in that order, after the dungeon master recorded a step: each with its `id`, its `name` and its `state`, `accepted` or `completed`. Its objective, reward and notes can hold secrets and are in no event: the table learns of them in the story. Not sent before a quest is accepted, nor in a game without one. |
| `sketch_updated` | `sketch` | [The players' map](#the-players-map), after the party entered an area, found a way or travelled. Always the whole sketch of the place the party is at. Without areas and maps when the party has left a place with a sketch for one without: the page then has no map. Not sent while the package gives none of the areas entered a place on a map. |
| `read_aloud` | `path`, `text` | A read-aloud block the dungeon master revealed, word for word: `text` is its paragraphs, unchanged. The page shows it as boxed text in the current turn, set apart from the narration. Only a revealed block is ever sent. |
| `shown` | `id`, `name`, `text`, `image`, `caption` | A handout or a picture the dungeon master gave the party. A handout has its `name` and its `text`, word for word, and an `image` if it has one for the players; a picture alone has only the `image` and its `caption`. `image` is the id to fetch it by. The page shows it in the current turn, opens it large, and lists everything shown so far. |
| `no_session` | — | No session is running: the page shows [the start screen](#the-start-screen). The only event that belongs to no session. |
| `not_saved` | — | The game could not be saved, after a turn or a change of the party. It goes on; the page says so until the next turn starts. Why is in the backend's terminal. |
| `error` | `code`, `message`, `turn_id` | Something the table should know went wrong. `message` is written for the table and never carries an exception's text. |

**Party state** is exactly what
[ADR-0004](adr/0004-character-state-ownership.md) assigns to the system: `id`,
`name`, `character_class` and `level` for narration, `armour_class`,
`max_hit_points`, `current_hit_points`, `temporary_hit_points` and
`conditions`. The status panel renders from `party_updated` and from nothing
else (ADR-0005, commitment 2).

**The encounter** carries what [docs/domain/combat.md](domain/combat.md)
makes public: the opponents, each with its id, its name and whether it is
down or has left the fight; the round (0 until the turn order is fixed); the turn order as a list of
combatants, an opponent under its own id; the index of whoever acts now; and
the outcome once it has ended. The opponents' armour class and hit points are
not in it.

**Error codes:**

| Code | Meaning |
| --- | --- |
| `agent_failed` | The dungeon master could not finish the turn; it can be tried again. |
| `authentication_failed` | Claude Code is not logged in (subscription), or the API key was rejected. The message says which, and what to do. |
| `credential_mismatch` | The CLI reported a different credential than the chosen mode, so the turn was stopped before anything reached the model ([ADR-0007](adr/0007-model-credentials.md)). |
| `usage_limit_reached` | The subscription's usage limit — the message names the switch to the API key — or the API key's rate limit. |

The `message` is English and written for whoever runs the backend: it names
the mode and what to do, and the backend's terminal logs it too. The page does
not show it; it shows its own text for the `code`, in the table's language,
and points to the terminal for the details.

The credential mode itself is not on the table's stream. It is read and
switched through `GET` / `PUT /api/session/credentials` (`{"mode":
"subscription" | "api_key"}`), which answer with the mode and whether a key is
configured — never the key. A switch takes effect at the next turn.

## The start screen

`StartScreen` is what the group can choose from. `games` are the saved games,
the last played first, each a `GameChoice`: its `id`, the `name` the group saved it
under (`null` for a game's own save), the title of its
`adventure` (`null` for the built-in fight), the names of its `quests`: the one the group
chose, or, in a game that plays the adventure, those the party has accepted and not completed;
the name of its `scene`, which is
where the party is, the names of its `party`, when it was `last_played`, and as
`problem` why it cannot be continued, or `null` ([the reasons](saved-games.md#continuing-a-game)). A saved
game also holds hidden state, and none of it is here. Of a file that cannot be
read, only the id, the name and the date are known. `SessionResume` is the choice:
the `game`'s id. A running game shows the same list, to open another one.

`SessionSave` saves the running game: the `name`, which becomes
[the file's name](saved-games.md#where-it-is), and whether to `replace` a game
already saved under it.

`adventures` are what a new game can play: each adventure with its `id`
(the name of its directory), its `title`, whether it can be played
`from_beginning`, its `quests`, and its `scenes` — the locations, each with its id and name,
and its `fights`: the encounters in its areas, on the way to it and when leaving
it. An encounter has no name, so a fight has its path as `encounter`, its
`place` (`area`, `on_the_way` or `leaving`), the `area`'s name if it is in one,
and the `opponents`' names, each once.

A quest has its `id`, its `name` and `levels`: from the lowest to the highest level its
targets are meant for, as `min` and `max`, or `null` when none of them says so. Those
available from the start come first. A quest that cannot be played is not in the list: every
place of it needs something to play, and one of them has to be where it is given.

The answer holds titles, names and levels only, no other adventure text. A location with
neither an arrival nor areas is not a scene, and an adventure that starts in
one is not offered from the beginning. An adventure without scenes cannot be
played at all: its package does not validate, or it has nothing to play yet.
Why is in the backend's terminal, never in the answer. The built-in fight is
always there and not listed.

`party` is the `PartyEntry` entered last, by whichever session; the page fills
the party form with it. The backend forgets it when it stops.

`SessionStart` is the choice: `adventure`, or `null` for the built-in fight;
`scene`, or `null`; `encounter`, the path of one of the
scene's fights to begin with, or `null`; `quest`, the id of a quest to play, or `null`;
and the `party` that plays, with at least one character. A game with a quest begins
where the quest is given: at the location of its giver's `area`, or of the giving NPC's
`home`. It therefore comes without a `scene`. That location and the quest's `targets` are
the places of the game ([ADR-0011](adr/0011-places-and-quest-of-a-game.md)). A quest is
refused when nothing says where it is given, or when one of these places has nothing to
play. Without a scene and without a quest, the game plays the adventure from its beginning,
with all its quests ([ADR-0012](adr/0012-several-quests-in-one-game.md)): the party finds them
in the story, and no list of them is sent to the page. From the beginning, and with a quest that is
given where the adventure starts, the dungeon master also reads the
adventure's introduction before the arrival; a scene does without it.

The packages are read anew for every list and every start, so a corrected one
needs no restart.

## The declared action

`DeclaredAction` is what a player sends: `text`, the declared action with the
dice they rolled in their own words, and `character_id`, the acting character,
or `null` when the action is the table's rather than one character's. The
client preselects whoever's turn it is.

A roll has no field of its own. The client's dice block appends it to `text`
as a line — `d20: 14 + 5 = 19`, `d20: 14 − 1 = 13`, `d8: 6`, with the die
named in the table's language (`W20` in German) — the same whether
the die was rolled at the table or by the client at the player's click.

## The opening

The first turn of a game has no declared action. It starts with the
game, once the party is entered: the dungeon master sets the scene, and
ends by asking the group what they do. In a game that begins with a fight, it
starts that encounter and ends by asking for initiative. Nobody has typed
anything, so `turn_started` carries `action: null`, and the page shows the turn without a
speaker. Everything else is as in any turn: one at a time, narration and state
on the stream, `turn_finished` at the end.

Neither changing the party later nor continuing a saved game starts a second
opening; only a game saved before its opening had finished still has it to come.
A failed opening is an `error` like any failed turn; the page offers to
start it again, with `POST /api/session/opening`, until another turn has
started. The group may also simply declare an action and play on.

## Entering the party

`PartyEntry` is the party as the group types it in
([ADR-0004](adr/0004-character-state-ownership.md)): once when the game starts, and
again whenever something on the sheets has changed, such as a new level. The
game keeps it. Between two fights the group changes it, during one only the
dungeon master's tools do. Each `CharacterEntry` has the fields the system
owns except `id` and `conditions`. `current_hit_points` may be `null`, meaning
the maximum. Names must be unique, ignoring case.

The backend derives each `id` from the name — lower case, accents folded to
ASCII, `ß` to `ss`, everything else to `-` (`Jörg Weiß` becomes
`jorg-weiss`); a collision gets `-2`. A character entered again under the
same name keeps its id and its conditions; only coming up from 0 hit points ends
`unconscious` and `stable`, as healing does. Under another name it is a new
character. Whoever is left out has left the party: the story and the fight that
has ended keep their name.

The page fills the form with the party as it is, current hit points included, so a
raised maximum leaves them alone unless the group changes them too. While the form
is open, a value that a tool changes and nobody has touched follows. A `409`
leaves the form open with what was typed; the page says whether a fight or a turn
is running.

The dungeon master hears nothing of the change itself. Every turn's prompt lists the
party as it is, and the instructions say that a correction between fights is
bookkeeping and no event in the story.

The same constraints are checked in the client before sending
(`client/src/party/validateParty.ts`) and by Pydantic on arrival. The
backend's answer is the one that counts; the client words a refusal in the
table's language.

### Portraits

A character may have a `portrait`, an id that `POST /api/portraits` gave out
([ADR-0010](adr/0010-character-portraits.md)). The party form sends an image as
soon as it is chosen, and the party is then entered with the id. It can be
replaced or removed there like every other field. What the image is, the backend
tells by its content. An SVG is refused, because it can contain a script, and so
is HEIC, which most browsers do not show. The limit of 10 MB is checked in the
form and by the backend.

The images are files in `DM_PORTRAITS_DIR` (default
`~/.dungeon-master/portraits`), named after a hash of their content, and are
never deleted by the application. No image is in an event, the journal or a
prompt, and the dungeon master is not told of it.

### The party file

A party file is a `PartyEntry`, as JSON, and nothing else: no wrapper, no
version, no field beyond it. The client saves the party as it stands — at any
time, also during and after a fight, with the current hit points — and loads
such a file into the party form, where it can be changed before it is entered
as above. It leaves out `id` and `conditions`, like every entry; a character
loaded under the same name keeps both, as one typed in again does.

The file lives wherever the browser saves it; the backend does not
store it and sees the file only as the `PUT` it becomes. Loading refuses what `PUT` would
refuse, before anything is sent: a file that is not JSON, an unknown field, a
value of the wrong type or out of range, two characters of the same name.
Fields with a default in `CharacterEntry` may be missing.

A `portrait` is in the file as its id, not as an image. On another computer, the
character has their initials until `DM_PORTRAITS_DIR` is copied there too.

## The players' map

A sketch of the areas the party has been in at the place where it is, drawn by
`src/dungeon_master/session/sketch.py` from what the package says about its
[maps](adventure-package.md#maps-and-the-partys-map) and never from the dungeon
master's image. `areas` lists each area entered with its `number` in the order of
entering, its `name`, and whether the party is `here`. `maps` has one entry for each
map that shows any of them, without the map's id:

- `places`: where the map shows an area, by its number. An area it shows in several
  places has several. Each has the `boxes` it covers and its `walls`, the straight
  pieces of its outline. Boxes of an area that overlap or share a stretch of an edge
  are one place, such as an L-shaped room: it has no wall where they meet.
- `ways`: the ways the party knows, each from the outline of one place to the outline
  of the next. A way to an area not entered yet has only its `start`, at the outline
  of the known one.
- `leads_away`, on a place: the ways that end further away on the map or on another
  one, such as a stairway drawn beside the floor it leads to. Each is the number of
  the area it leads to, or `null` while the party has not been there.

All of them are measured in heights of the map, so the sketch keeps its
proportions; the image's width and height are all that is read of it. A way that a
secret hides is missing until the secret is revealed. Where a way leaves an area is
worked out from the outlines, so it can be on another wall than the door is.

The page draws it above the list of what has been shown, under **Map and
handouts** in the header, and opens it large (`client/src/sketch/`).

## The dungeon master's tools

The tools the agent may call. The combat tools' meaning is
[docs/domain/combat.md](domain/combat.md)'s; their argument schemas are the
Pydantic models in `src/dungeon_master/tools/schemas.py`, and the list itself
is `src/dungeon_master/tools/registry.py`. Every schema forbids arguments it
does not name.

| Tool | Arguments |
| --- | --- |
| `start_encounter` | either `encounter`, the path of an encounter in the adventure such as `old-mill/a3/rats`, or `opponents`: each a `monster` id, its `count` (1 to 30) and, for one in disguise, the monster it is `seen_as` |
| `record_initiative` | `character_id`, `total`, `dexterity_modifier` |
| `resolve_player_attack` | `character_id`, `total`, `natural_roll` (1 or 20, optional), `opponent_id` |
| `opponent_saving_throw` | `opponent_id`, `ability`, `dc`, `mode` |
| `opponent_attack` | `opponent_id`, `attack`, `target_id`, `mode` |
| `apply_damage` | `target`, `amount`, `damage_type`, `halved_on_save`, `critical` |
| `effect_damage` | `source`, what the damage comes from; `dice`, such as `4d8` or `2d6+3`; `damage_type`; `targets`: each a `target` and what it `takes`: `all`, `half` or `nothing` |
| `heal` | `character_id`, `amount` |
| `set_temporary_hit_points` | `character_id`, `amount` |
| `add_condition`, `remove_condition` | `target`, `condition` |
| `end_turn` | — |
| `opponent_leaves` | `opponent_id` |
| `opponent_shows_itself` | `opponent_id` |
| `opponent_splits` | `opponent_id` |
| `end_encounter` | `outcome` |
| `reveal` | `path` of a secret or a read-aloud block, such as `old-mill/a3/trapdoor`, or the id of a handout or an image, such as `notice-old-mill` |
| `enter_area` | `path`, the area's, such as `old-mill/a3` |
| `travel` | `location_id`, a place of the game, such as `old-mill` |
| `update_quest` | `quest_id`, a quest of the game, such as `silence-the-mill`, and its `state`: `accepted` or `completed` |
| `introduce_person` | `person_id`, as the adventure names the person, such as `miller-tobin`, and `known_as` while the party does not know their name |
| `roll_on_table` | `table_id`, one of the location's tables, such as `crow-creek-rumours` |
| `update_plan` | `plan`, which replaces the last one; only the game master view shows it |

`start_encounter` with an `encounter` path works out its opponents for the
party at the table, as [the adventure package](adventure-package.md) describes
an encounter's `scaling` and counts. A dice count is rolled, and the roll is in
the result. A path that names no encounter is refused, naming it. The result's
`note` asks for a passage that tells the table what turns on the party and why,
before initiative, and to keep an attack that was already declared.

Its result also says under `monsters` what the stat block of each kind of opponent says
in words: the `size`, `description`, `languages`, `traits`, `actions` and `reactions`, as far as it
has them. It is for the dungeon master, to play the creature by, and the `note` says so: the
printed texts name numbers that the table is not told. A fight that is continued from a saved
game has the same in the recap.

**A tool that needs a running encounter refuses without one**, before the first
and after one has ended. The reason says what to check before starting one:
whether what an encounter's "starts when" says has come true. If it has not,
the way is `start_encounter` with only the creatures that take part, or telling
the outcome in the fiction.

`target` is a character's id or an opponent's. `start_encounter` numbers the
opponents of a monster that comes more than once (`mill-rat-1`, `mill-rat-2`);
one that comes once keeps the monster's id. `opponent_id` and `target` take
`opponent` for the only opponent, and a tool refuses it while there are
several, naming them. An opponent that is down, or that has left the fight through
`opponent_leaves`, takes no more turns, and every action against it but a condition
is refused. `mode` is `normal`, `advantage` or
`disadvantage`. `damage_type`, `ability`, `condition` and `outcome` take the
SRD's names, in lower case.

In a fight, the results of `resolve_player_attack`, `opponent_attack`,
`apply_damage`, `effect_damage`, `opponent_leaves` and `opponent_splits` carry a `note` that says
whose turn is still running and that `end_turn` ends it, because nothing else in the result would.
`opponent_leaves` also returns who is `still_standing`; when nobody is, its `note`
asks for `end_encounter`.

**`reveal` is how adventure text reaches the table.** The session holds the
paths the party has discovered, in the order revealed, empty at the start.
`reveal` adds a secret or a read-aloud block — a secret together with its
`on_discovery` blocks — and returns the text that may now be read out, with a
`note` that the table reads it itself, so the narration carries on from it
rather than retelling it. It refuses a path the adventure does not hold, one
that names anything else, and one already revealed; refusing an area, it names
what there is to reveal in it. Each read-aloud block it reveals reaches the
table as `read_aloud`, published by the `ToolBox` like any other change of
state. Which connections the party knows follows from the same paths: a
connection behind a secret is known once that secret is revealed.

`reveal` also shows a handout, or an image marked `players`, by its id, which
joins the same list; the table receives it as `shown`. An image marked `gm` is
refused, and a handout whose image is `gm` is shown without it. Ids are unique
only within a kind: a handout comes before an image of the same id. The system
prompt names what can be shown in the scene: the handouts, and the images for
the players that are not a handout's own, not a portrait or the cover, and not
of another location.

**`introduce_person` is how the table gets to know a person.** The dungeon
master calls it when the party first sees someone; until then, neither their
name nor their portrait reaches the table through an event. While the party does
not know the name, `known_as` says what it calls them by sight, and the table
sees that with the portrait. A second call without it gives the name.
`people_updated` carries everyone met, in that order. The tool refuses a person
the adventure does not have, and one the party already knows by name.
Every turn's prompt names those still without a name, so that the second call is
not forgotten. Portraits need no tool of their own: an opponent's comes with its
fight.

**`enter_area` records where the party is.** The dungeon master calls it each
time the party goes into an area, a known one included. The session holds the
areas entered, in that order, and the current one. It refuses an area the party's
location does not have. Every turn's prompt says which area the party is in as far
as the session knows, so that the next call is not forgotten.

**`travel` moves the party to another place of the game**
([ADR-0011](adr/0011-places-and-quest-of-a-game.md)). The dungeon master calls it when
the party sets out: from then on the party counts as being there, on the way first, then
arriving, and is in no area until `enter_area` says so. An encounter when leaving therefore
comes before the call, one on the way after it. The result has what the adventure says of
`the_way`, and at a place the party knows, what is `already_revealed`, the `areas_known` and the `encounters_played`, each with its outcome.
The tool refuses a location that does not exist, one with nothing to play, one that is not a
place of this game, the one the party is at, and any while a fight is running. The players'
map becomes that of the new place, and on the way back the earlier one returns.

**An encounter of the adventure is played once, unless there is a reason.** When a fight that
`start_encounter` began by its path ends, the session keeps the path and the outcome; one put
together from monster ids leaves nothing. Every turn's prompt names the encounters of the
party's location that were played and how each ended, those on the way there and when leaving
included. `start_encounter` refuses one that ended with `opponent_defeated`. One that ended in
another way can start again, and then has all its opponents. Whether they are back, the dungeon
master decides by the fiction. Of an encounter played twice, the last outcome counts. The
table gets nothing of this: a path would tell what the adventure holds.

**What belongs to another place is refused.** `reveal`, `enter_area` and
`start_encounter` by its path take only what is at the party's location, and name `travel`
when they refuse. The introduction, handouts, images and people are bound to no place.

**`update_quest` records a step of a quest of the game**: accepted, then completed
([ADR-0011](adr/0011-places-and-quest-of-a-game.md)). Whether the party has taken it on, or
met its objective, the dungeon master judges; the code holds the state and refuses a quest
the game does not play, a step back, a step taken already, and completing what was not
accepted. The table learns of each step from `quests_updated`. Every turn's prompt says how
the quest stands, so that the call is not forgotten. Completing it ends nothing: the group
plays on, saves or leaves as before.

In a game that plays the adventure, several quests can be accepted at the same time
([ADR-0012](adr/0012-several-quests-in-one-game.md)). One that is not available yet is refused
like one that does not exist, and the refusal does not name it. When completing a quest makes
others available, the result has them as `new_quests`, each in words with who gives it, its
handout, objective, reward and notes, and with them `new_places`, the places they add, in full,
`can_be_shown_now` and `new_tables`. The party can `travel` there from then on. The result can
be far longer than others, so the tool carries the annotation with which it reaches the model
whole. The table is sent nothing of it.

**`roll_on_table` rolls on a table of the adventure**, one the party's location
names; it refuses any other. The code rolls, and returns the row's `text`, whether
a rumour `is_true` and what it `refers_to`, where the adventure says so. All of it
is for the dungeon master, who tells it in the fiction: nothing of a table is in an
event on the table's stream. Where each row comes up only once
([`each_row_once`](adventure-package.md#table--tablesidjson)), the session holds the
rows that have come up, for the whole game and whoever told them. The code rolls
again until one comes that has not, so every row left keeps its share of the die.
When none is left, the tool refuses and says that there is nothing new to tell.

**A person can be an opponent.** When an area's encounter starts, a person of that
area whose `stat_block` is one of its monsters is one of the opponents. They have
the name the party knows them by, there and in the turn order, and their own
portrait if they have one, otherwise the monster's. If the party had not met them,
it has now, under the monster's name. A name given during the fight changes both.

**An opponent can be in disguise.** It has `seen_as` in the adventure's encounter, or in the
`opponents` the dungeon master lists. Until it shows itself, nothing the table receives says
so: its id, its name and its portrait are those of the monster it looks like. Opponents that
look the same are numbered together, and where some of them are in disguise their order is
drawn with the session's dice, so neither a number nor a place in the list tells. The result
of `start_encounter` then says for each opponent what it `really` is, a monster id, and every
turn's prompt repeats it. If it is one of the adventure's people, the party has not met them yet.

`opponent_shows_itself` ends the disguise, also for an opponent that is down. From then on the
table has its real name and portrait, in the turn order too. Its id stays, so the dungeon
master and the page follow the same opponent. The name gets a number only when another opponent
already has it. The tool refuses an opponent that is not in disguise. What a change of shape
costs is in the creature's stat block, and the dungeon master keeps to it.

**`opponent_splits` puts two opponents where one stood**, in a running fight, also before its
turn order is fixed. The result lists both with their `id`, `name`, `size` and
`current_hit_points`. The table receives both in one `encounter_updated`: the second one is
right behind the first among the `opponents` and in the `turn_order`, and `current_turn`
still points to whoever had the turn. The first keeps its id. The second one's id is the
monster's with the next free number (`old-dough-2`), and so is its name. The rules, and what
the tool refuses, are in [docs/domain/combat.md](domain/combat.md#4-an-opponents-turn).

**`effect_damage` rolls once for everyone an effect reaches**, in a fight or outside one. The
result has the `source`, the `damage_rolled` with its `damage_type`, and under `targets` for
each of them what it `takes` and what `apply_damage` would return for it. The party's changes
reach the table in one `party_updated`. When one target or the dice are refused, nothing is
rolled and nobody is hurt. What is refused is in
[docs/domain/combat.md](domain/combat.md#damage-that-comes-from-no-attack).

**Every call goes through the `ToolBox`.** It refuses an unknown tool or
arguments that do not fit the schema before any handler runs, and it compares
the party, the encounter, the people met, how the quests stand and the players' map before
and after the handler. When one differs, it publishes `party_updated`,
`encounter_updated`, `people_updated`, `quests_updated` or `sketch_updated` with the new
state. No
tool declares what it changes, so none can forget to say so.

**The opponents' state is hidden.** Their hit points, conditions, initiative
and the attacks each has made this turn are session state the `ToolBox` does
not compare, so no change to them produces an event on the table's stream. The
table learns of the opponents from `encounter_updated` — their names, their
portraits, their places in the turn order and whether they are down or have left —
and from the narration. Results go to the model, which is the dungeon master and may
know everything.

**Every roll the code makes is in the result**, under `rolls`: purpose,
expression, every die, the kept die, modifier, mode and total. The dice are
the session's, seeded when it starts (`TableSession.seed`), so a session's
opponent rolls can be reproduced. The [session journal](session-journal.md)
records them; the table never sees them.

**Handlers do no arithmetic.** They translate between the session's models and
the rules core in `src/dungeon_master/rules/`, which decides everything
[docs/domain/combat.md](domain/combat.md) gives to the code, and write the
result back. The result the model reads says what happened: damage taken, how
much the temporary hit points absorbed, failed death saves to mark, the new
hit points and conditions. For a hit by `opponent_attack`, `damage_parts` lists each part of
the damage with its `amount` and `damage_type`, so that a player can halve one the character
resists. `damage_rolled` is their sum, and it is applied as one hit.

**A refusal is a result, not an error.** It carries a reason the model reads,
so the dungeon master can correct itself rather than narrate something the
state does not support.

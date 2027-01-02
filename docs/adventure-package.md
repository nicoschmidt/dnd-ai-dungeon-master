# The adventure package, v1

The format an adventure has on disk: what the ingest pipeline writes, what the
loader reads, and what `validate-adventure` checks. It fills in what
[ADR-0003](adr/0003-adventure-content-separation.md) left to iteration work
(#4). Where the ADR's example layout says `scenes/`, this format has
`locations/` and `quests/` (see [why](#why-locations-and-quests)).

Every example on this page is original content written for this project. No
example, fixture or test may quote a published adventure (ADR-0003).

## Principles

1. **Text first, structure where code computes.** The line
   [ADR-0004](adr/0004-character-state-ownership.md) draws for characters,
   drawn again for content. A field is structured only where the engine reads
   it: revealing, the rules core, encounter setup, random tables, quest
   availability, moving between locations and areas. Everything the dungeon
   master only *reads* is prose. That keeps the schema small and the ingest
   pipeline tractable.
2. **Visibility is carried by the field.** `read_aloud`, `on_discovery` and
   handout `text` may reach the table. Every other prose field is for the
   dungeon master only. Assets carry `visibility`. There is no per-paragraph
   flag to forget.
3. **Everything revealable has an id**, so what the party knows is a set of
   ids in session state rather than a judgement the agent repeats every turn.
4. **One file per entity, and the file name is its id.** The directories are
   the index; the manifest does not list entities a second time.
5. **The book's facts, not derived values.** A stat block stores ability
   scores, not modifiers, and saving throws only where the book prints them.
   The loader derives the rest.
6. **Prose is a list of paragraphs.** Each paragraph is one Markdown string, so
   a corrected sentence is a one-paragraph diff.

## Layout

```
<adventure-id>/
├── adventure.json              the manifest
├── locations/<id>.json         settlements, sites, dungeons, with their areas
├── quests/<id>.json
├── npcs/<id>.json              a persona; combat values via a stat block
├── monsters/<id>.json          stat blocks, NPCs who can fight included
├── items/<id>.json
├── tables/<id>.json            random tables
├── rules/<id>.json             rules particular to this adventure
├── handouts/<id>.json          text the players may be given to read
└── assets/
    ├── maps/<id>.<ext>        + <id>.json
    ├── portraits/<id>.<ext>   + <id>.json
    └── art/<id>.<ext>         + <id>.json   cover, illustrations, map legend
```

Every image has a sidecar JSON of the same id beside it: the asset entry.
A map entry lives in `maps/`, a portrait in `portraits/`, every other kind in
`art/`. Anything else in the package directory is a finding of the validator;
hidden files such as `.git` are ignored.

### Ids and references

- An entity id matches `^[a-z0-9][a-z0-9-]*$` and equals its file name without
  `.json`. Names in other languages are transliterated (`ä` → `ae`, `ß` → `ss`).
- Nested ids — areas, secrets, read-aloud blocks, encounters — follow the same
  pattern and are unique within their entity: no two things in one entity have
  the same path. An area's read-aloud blocks, secrets and encounters share the
  path `<location>/<area>/<id>`; a location's areas, arrival blocks, travel
  encounters and encounters when leaving share `<location>/<id>`; a secret's `on_discovery` blocks sit
  below it, `<location>/<area>/<secret>/<id>`. The blocks of the manifest's
  `introduction` belong to no location; their path is `introduction/<id>`.
- A reference names an entity by its id, or something nested in it by a path:
  `old-mill/a3` is area `a3` of location `old-mill`, `old-mill/a3/trapdoor`
  the secret `trapdoor` in it. Inside a location, a reference to one of its own
  areas may drop the location (`a5`). A connection's `secret` may drop the
  area too: `trapdoor` is a secret of the area the connection leaves from.
- At runtime, `AdventureRepository.resolve` turns a path into what it names and
  an id into its entity, from the same walk the package checks use. An unknown
  path, or an id two kinds share, raises `UnknownContent` naming it.

### Formatting

UTF-8, two-space indentation, keys in the order the schema declares them,
newline at the end. The pipeline writes exactly that, so a re-run changes only
what changed.

## Shared building blocks

```jsonc
// Prose: Markdown paragraphs
["First paragraph.", "Second paragraph, with **emphasis**."]

// A boxed text the dungeon master reads aloud. Reaches the table.
{ "id": "arrival",
  "when": ["Only if they come by the river path."],   // optional, for the DM
  "text": ["Fog lies on the water ..."] }

// An ability check or a saving throw
{ "ability": "wisdom", "skill": "perception", "dc": 13 }
{ "ability": "constitution", "save": true, "dc": 12 }

// A dice expression, in English notation whatever the book's language
"2d6+1"

// Provenance: where in the source this came from. Never shown at the table.
// Optional on every entity and on an area, as `source`.
{ "pages": [16, 17] }

// A point or a box on an image, in fractions of its width and height (0–1)
{ "map": "valley-overview", "x": 0.42, "y": 0.61 }
{ "map": "old-mill-map", "x": 0.10, "y": 0.55, "w": 0.18, "h": 0.20 }
```

`ability` is one of `strength`, `dexterity`, `constitution`, `intelligence`,
`wisdom`, `charisma`; `skill` is a 5e skill in English, in kebab case
(`sleight-of-hand`).

## Entities

### Manifest — `adventure.json`

```json
{
  "schema_version": "1.5",
  "id": "the-old-mill",
  "title": "The Old Mill",
  "language": "en",
  "levels": { "min": 1, "max": 2 },
  "start": "crow-creek",
  "cover": "cover",
  "map_legend": "map-legend",
  "overview_maps": ["valley-overview"],
  "background": ["The world, and what happened before the adventure."],
  "synopsis": ["How the adventure is meant to unfold."],
  "introduction": [ { "id": "intro", "text": ["Read to the table at the start."] } ],
  "ending": ["How it ends, and what may come after."]
}
```

`schema_version` is `MAJOR.MINOR`, currently `1.6`. The loader refuses another
major and accepts any minor up to its own. A minor version only adds: optional
fields, or a new shape of a field that files of an earlier minor version cannot
contain. Either way a file of an earlier minor keeps its meaning. A package
declares the minor whose additions it uses, and the package checks hold it to
that.

| Version | Adds |
| --- | --- |
| 1.0 | the format |
| 1.1 | an opponent's `count` per character |
| 1.2 | an area's `region` as a list of boxes; a location's `leaving_encounters` |
| 1.3 | a connection's `direction` |
| 1.4 | a location's `tables`; a table's `each_row_once`; an opponent's `seen_as` |
| 1.5 | an attack's `further_damage` |
| 1.6 | a quest's `at_least` |

### Location — `locations/<id>.json`

A town and a quest site have one shape: a town's buildings and a ruin's rooms
are both areas.

```json
{
  "id": "old-mill",
  "name": "The Old Mill",
  "kind": "site",
  "levels": { "min": 1, "max": 2, "notes": ["Third-level characters find the cellar easy."] },
  "source": { "pages": [3, 4] },
  "map_position": { "map": "valley-overview", "x": 0.42, "y": 0.61 },
  "overview": ["Who lives here now, and why."],
  "features": [
    {
      "name": "Rotten floorboards",
      "gm_notes": ["The upper floor gives way under anyone in heavy armour."],
      "checks": [ { "ability": "dexterity", "save": true, "dc": 12 } ]
    }
  ],
  "tables": ["creek-weather"],
  "travel": {
    "gm_notes": ["Half a day along the creek."],
    "encounters": [
      {
        "id": "rats-on-the-path",
        "trigger": ["Only if the party travels after dark."],
        "opponents": [
          { "monster": "mill-rat", "count": { "per_character": 1, "plus": 1, "max": 5 } }
        ]
      }
    ]
  },
  "arrival": {
    "read_aloud": [ { "id": "arrival", "text": ["The mill wheel stands still ..."] } ],
    "gm_notes": ["The miller's dog notices the party first."]
  },
  "exits": [
    { "to": "crow-creek", "direction": "south", "gm_notes": ["The creek path."] }
  ],
  "maps": ["old-mill-map"],
  "areas": [
    {
      "id": "a3",
      "label": "A3",
      "name": "Grain store",
      "region": [ { "map": "old-mill-map", "x": 0.10, "y": 0.55, "w": 0.18, "h": 0.20 } ],
      "connections": [
        { "to": "a2", "via": "door", "direction": "north" },
        { "to": "a5", "via": "trapdoor", "direction": "under the sacks", "secret": "trapdoor" }
      ],
      "read_aloud": [ { "id": "enter", "text": ["Sacks of grain, gnawed open ..."] } ],
      "gm_notes": ["Rats everywhere. The trapdoor lies under the sacks."],
      "features": [],
      "secrets": [
        {
          "id": "trapdoor",
          "gm_notes": ["A trapdoor down to the cellar."],
          "check": { "ability": "wisdom", "skill": "perception", "dc": 13 },
          "on_discovery": [ { "id": "found", "text": ["Under the last sack: an iron ring."] } ]
        }
      ],
      "npcs": [],
      "encounters": [
        {
          "id": "rats",
          "trigger": ["When anyone moves the sacks."],
          "opponents": [ { "monster": "mill-rat", "count": "1d4+1" } ],
          "scaling": [
            { "party_size": { "max": 3 }, "opponents": [ { "monster": "mill-rat", "count": 2 } ] }
          ],
          "gm_notes": ["They flee once half of them are down."]
        }
      ],
      "treasure": [ { "text": ["A pouch with 12 sp."], "items": [] } ]
    }
  ],
  "leaving": ["What happens when the party leaves."],
  "leaving_encounters": [
    {
      "id": "angry-villagers",
      "trigger": ["When the party leaves while the wheel turns at night."],
      "opponents": [ { "monster": "villager", "count": 3 } ]
    }
  ]
}
```

- `kind` is `settlement`, `site`, `wilderness` or `dungeon`. It informs; no code
  branches on it.
- An area's `region` lists the boxes it occupies on a map, as fractions of
  the image: each box's top-left corner `x`, `y`, and its size `w`, `h`. Most
  areas have one box. An area the map shows in several places, such as a
  stairwell drawn on both floors or a hall split by a page edge, has one box
  for each, on one map or on several. A room that is not a rectangle, such as an
  L-shaped one, has several boxes that touch: those that overlap or share a
  stretch of an edge are one room on the players' map. `region` is a list since
  1.2; 1.0 and 1.1 write one box as an object, which the loader reads as a list
  of one. A package with several boxes for an area declares 1.2.
- `exits` lead to other locations, `connections` to other areas of the same
  location. A connection with `secret` is unknown to the party until that
  secret is discovered. Its `direction` (since 1.3) is where the way leaves
  the area, as the party sees it — `north`, `the west end of the corridor` —
  so the dungeon master can say where the doors are without saying what lies
  behind them.
- An encounter is a named unit the agent starts through a tool. Its `trigger`
  is prose: when it happens is the dungeon master's judgement, and v1 has no
  condition language.
- An opponent's `count` takes one of three shapes:
  - a number: `2`;
  - a dice expression, rolled when the encounter starts: `"1d4+1"`. Its
    lowest roll is at least 1;
  - since 1.1, a number per character:
    `{ "per_character": 1, "plus": 1, "max": 5 }` is "one per character plus
    one, at most five". `per_character` defaults to 1 and `plus` to 0, and
    without `max` there is no limit.
- An opponent in disguise has `seen_as` (since 1.4), the id of the monster it looks like:
  `{ "monster": "rat-keeper", "seen_as": "mill-rat" }`. In the fight, the table has it
  under that monster's name and portrait, numbered and mixed with those that really are one,
  until it shows itself. `monster` stays what it is, and gives it its numbers. What the
  creature looks like has to be a monster of the package.
- `scaling`, when present, replaces `opponents` for the first entry whose
  `party_size` (`min` and/or `max`) matches the party at the table.
- **When an encounter has both**, `scaling` applies first: it picks the list of
  opponents for the party's size. Then each count in that list is worked out
  for the same party, so a per-character count inside a scaling entry counts
  the characters too. Use the shape the book uses: a rule ("one per
  character") is a per-character count; a table of party sizes is `scaling`.
  `Encounter.opponents_for` and `Opponent.count_for` in
  `dungeon_master.adventure.models` do this.
- Encounters live where they happen: in an area, in `travel` on the way to
  the location, or, since 1.2, in `leaving_encounters` when the party leaves
  it. `leaving` stays prose: what happens on leaving that is not an
  encounter.

### Quest — `quests/<id>.json`

A quest is a goal with a giver and a reward, a location is a place. One
location can host several quests, and one quest can lead to several locations.

```json
{
  "id": "silence-the-mill",
  "name": "Silence the Mill",
  "giver": { "npc": "mayor-hollin" },
  "availability": { "initial": true },
  "targets": ["old-mill"],
  "handout": "notice-old-mill",
  "objective": ["What counts as done."],
  "reward": ["Fifty gold pieces from the mayor."],
  "gm_notes": []
}
```

- `giver` is `{ "npc": <id> }`, or `{ "area": "<location>/<area>" }` for a
  notice board.
- `availability` is `{ "initial": true }`, or `{ "after": [<quest ids>] }`:
  available once all of them are completed. With `at_least` (since 1.6), that many of them
  are enough: `{ "after": ["a", "b", "c"], "at_least": 2 }` is available once any two are
  completed. It is a number from 1 to the number of quests in `after`.
  `available` in `dungeon_master.session.quests` works it out. In a game that plays the
  adventure from its beginning, the dungeon master is not told of a quest before it is
  available, and the party cannot take it on
  ([ADR-0012](adr/0012-several-quests-in-one-game.md)). On the start screen, where the group
  chooses a single quest to play, those that are available from the start come first, and every
  other can be chosen too.
- An `id` is not changed once the quest has been played: saved games name it.
- A quest can be played when it has a place to begin: the location of its giver's `area`,
  or of the giving NPC's `home`. A game that plays it has that location and those of
  its `targets`, and each needs an arrival or an area
  ([ADR-0011](adr/0011-places-and-quest-of-a-game.md)).
- `objective`, `reward` and `gm_notes` are for the dungeon master and the game master view.
  The table sees the quest's `name`: on the start screen, when the group asks for the
  quests, in the list of saved games, and in the game once the party has accepted it.

### Handout — `handouts/<id>.json`

Text the players may read once it is revealed, such as a notice on a board.

```json
{ "id": "notice-old-mill", "name": "Notice on the board",
  "text": ["WANTED: someone brave enough to ..."], "asset": null }
```

### NPC — `npcs/<id>.json`

```json
{
  "id": "mayor-hollin",
  "name": "Mayor Hollin",
  "role": "Mayor of Crow Creek",
  "home": "crow-creek/town-hall",
  "appearance": ["For the dungeon master to narrate from."],
  "roleplaying": ["Talks fast, hates silence, owes the miller money."],
  "knows": ["What the mayor can tell the party."],
  "stat_block": "commoner",
  "portrait": null
}
```

### Monster — `monsters/<id>.json`

A stat block as the book prints it.

```json
{
  "id": "mill-rat",
  "name": "Mill Rat",
  "size": "small",
  "type": "beast",
  "alignment": "unaligned",
  "armour_class": 12,
  "armour_note": null,
  "hit_points": 7,
  "hit_dice": "2d6",
  "speed_m": { "walk": 9 },
  "ability_scores": {
    "strength": 7, "dexterity": 15, "constitution": 11,
    "intelligence": 2, "wisdom": 10, "charisma": 4
  },
  "saving_throws": {},
  "skills": {},
  "resistances": [],
  "vulnerabilities": [],
  "immunities": [],
  "condition_immunities": [],
  "senses": { "darkvision_m": 18, "passive_perception": 10 },
  "languages": [],
  "challenge": { "rating": "1/8", "xp": 25 },
  "traits": [ { "name": "Flour-Dusted", "text": ["Leaves white tracks wherever it runs."] } ],
  "attacks_per_turn": 1,
  "actions": [
    {
      "name": "Bite",
      "text": ["Melee weapon attack: +4 to hit, reach 1.5 m, one target."],
      "attack": {
        "attack_bonus": 4, "reach_m": 1.5,
        "damage_dice": 1, "damage_die": 4, "damage_modifier": 2,
        "damage_type": "piercing"
      }
    }
  ],
  "reactions": [],
  "description": ["What the creature is, for narration."],
  "portrait": "mill-rat"
}
```

- `saving_throws` and `skills` hold only the bonuses the stat block prints. The
  loader derives each ability modifier from its score and every other saving
  throw from the modifier.
- Every action has `text`. It has `attack` only where the rules core can
  resolve it; a breath weapon or an action that asks for a saving throw stays
  text in v1.
- An attack that hurts in more than one way has the first damage in its own fields
  and the rest in `further_damage` (since 1.5), one entry per type. For "5 (1d6 + 2)
  piercing damage plus 3 (1d6) fire damage":
  `"further_damage": [{ "damage_dice": 1, "damage_die": 6, "damage_type": "fire" }]`.
  An entry has a `damage_modifier` only where the book prints one. It is for damage that
  every hit deals. Damage that a saving throw halves or avoids after the hit stays in the
  action's `text`.
- Units sit in the field name (`speed_m`, `reach_m`, `range_m`). A ranged
  attack has `"range_m": { "normal": 9, "long": 36 }`.

### Item — `items/<id>.json`

```json
{ "id": "lantern-of-truth", "name": "Lantern of Truth",
  "kind": "wondrous", "rarity": "uncommon", "attunement": false,
  "description": ["What it does."] }
```

### Table — `tables/<id>.json`

The code rolls it, as it rolls everything else that is the dungeon master's
roll: seeded in tests, recorded in the session journal. The die is part of the
table because a row may cover a range of results.

```json
{
  "id": "crow-creek-rumours",
  "name": "Rumours in Crow Creek",
  "dice": "1d6",
  "each_row_once": true,
  "rows": [
    { "range": [1, 2], "text": ["The miller sold his soul."], "true": false },
    { "range": [3, 6], "text": ["There are lights in the mill at night."], "ref": "old-mill" }
  ],
  "gm_notes": []
}
```

`true` is optional and marks a rumour as true or false. `ref` is an optional
reference.

`each_row_once` (since 1.4, false by default) is for a table that is rolled on
again and again and should say something new each time, such as rumours that
several people tell. A row that has come up is passed over for the rest of the
game, as if the die were rolled again. Leave it out where a result may come
back, such as the whereabouts of a wandering monster.

A table is rolled on where a location names it in `tables` (since 1.4). The
dungeon master is told its name and `gm_notes` there, never its rows: it learns a
row when that comes up ([the tool](event-contract.md#the-dungeon-masters-tools)).
A rule's `tables` do not reach it yet.

### Rule — `rules/<id>.json`

```json
{
  "id": "roaming-owlbear",
  "name": "The roaming owlbear",
  "gm_notes": ["Whenever the party arrives at a location, roll on the table ..."],
  "tables": ["owlbear-whereabouts"],
  "monsters": ["owlbear"]
}
```

A rule is prose in v1. When one needs an engine hook, such as a roll on every
arrival, the hook is a later minor version.

### Asset entry — `assets/<kind>/<id>.json`

```json
{
  "id": "old-mill-map",
  "file": "old-mill-map.png",
  "kind": "map",
  "visibility": "gm",
  "caption": "The Old Mill, ground floor and cellar",
  "shows": "old-mill",
  "scale": "1 square = 1.5 m"
}
```

- `kind` is `map`, `portrait`, `illustration`, `handout`, `legend` or `cover`.
  A reference that expects one kind — `cover`, `map_legend`, a `map`, a
  `portrait` — must name an asset of that kind.
- `file` is the image beside the entry, named after its id.
- `visibility` is `players` or `gm`. A `players` asset reaches the table only
  once revealed, through the asset endpoint (ADR-0003); a `gm` asset never does.
  The `caption` of a `players` asset reaches the table with it.
- The map legend is one image. Its symbols are not cut out one by one.

## Maps and the party's map

A location map in a published adventure is drawn for the dungeon master: it
shows area labels, secret doors and traps. Showing it to the table, even in
part, gives those away. So the package does not mask the map. It carries the
data a game master uses to sketch a map for the players:

- on the overview map, the position of each location (`map_position`);
- on a location map, the boxes each area occupies (`region`) and how areas
  connect (`connections`), with the secret a hidden connection depends on.

From these, a client can draw a sketch of what the party has seen: the areas
it has entered, placed and sized as on the real map and in every place it
shows them, the connections it knows, and where it stands. Nothing of the
dungeon master's image reaches the table. All three fields are optional in v1. The
application draws the sketch of one location
([the players' map](event-contract.md#the-players-map)), and not yet the overview map.

## Validation

Two layers, both run by `validate-adventure <package-dir>`, which the private
content repository calls in its own CI:

1. **JSON Schema**, one per entity kind, under `schemas/adventure/v1/`: shape,
   types, enums, patterns. The validator checks each file against the model
   the schema is generated from, so the two cannot disagree.
2. **Package checks** in code, which JSON Schema cannot express: every file
   name equals its id; every reference resolves; every asset entry's file
   exists; a table's rows cover every result of its die exactly once; a dice
   count of opponents cannot roll below 1; quest
   `after` lists have no cycle, not even one that `at_least` would get around, and `at_least`
   fits the list; `schema_version` has a major the loader reads,
   and is not older than the additions the package uses (a count per character
   needs 1.1, several regions for an area or encounters when leaving 1.2, a
   connection's direction 1.3, a location's tables, rows that come up once
   or an opponent in disguise 1.4, damage of a second type 1.5, some of
   several quests 1.6).

`schema_version` is checked first. A package of a version the loader does not
read gets that one finding and nothing else, because the rest would be noise.

The Pydantic models in `dungeon_master.adventure.models` are the source of the
schema. The files under `schemas/adventure/v1/` are generated from them and
committed, so the private repository can read them without the engine, and a
test fails when they are out of date. After changing a model:

```bash
.venv/bin/python -m dungeon_master.adventure.schema
```

The two fields whose prose may reach the table — a read-aloud block's `text`
and a handout's `text` — carry `"x-visibility": "players"` in the schema.

### Running it

The command prints every finding as `<file>: <field>: <what is wrong>` and
exits 1 if there is any, 0 if the package is valid, 2 if the directory does
not exist:

```bash
pip install "dnd-ai-dungeon-master @ git+https://github.com/nicoschmidt/dnd-ai-dungeon-master@main"
validate-adventure the-old-mill
```

The engine opens a package through `FileSystemAdventureRepository`, which runs
the same two layers and refuses a package with any finding, naming the
directory and every finding.

`tests/fixtures/the-old-mill/` is a complete example package, original
content throughout, and validates green: a template for a hand-written
package, and the fixture of the validator's tests.

## Why locations and quests

ADR-0003 sketches a package with `scenes/`. Reading a whole adventure book
showed two different things behind that word. A *place* — a village whose
buildings the party can explore, a ruin with thirty numbered rooms — has the
same shape whichever role it plays. A *quest* is a goal: it is given by
someone, at a notice board or by an NPC elsewhere, becomes available only
after other quests in some books, and points at one or more places. Folding
the two into one entity would duplicate the place for every quest that leads
there. The ADR left the schema to iteration work, so this is not a change of
its decision.

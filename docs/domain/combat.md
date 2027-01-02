# The combat encounter

What iteration 001 has to adjudicate, and who adjudicates each part of it: the
code, the model, or the players with their paper sheets. This is a domain
document. The event payloads and tool argument schemas are defined in
[the event contract](../event-contract.md); this file defines what they mean.

It describes 5e mechanics in this project's own words. Rules material comes from
the System Reference Document under CC-BY-4.0, never from a book. See
`CLAUDE.md`.

## The situation

One party of player characters against **one or more opponents**. There is no
map and
no distance: whether someone can reach someone else is a question of the
fiction, which the model answers. There is no adventure either — the encounter
is framed by a short, original premise that comes with the opponent (see
[The opponent](#the-opponent)).

The encounter ends when the opponents are defeated, the party is defeated, one
side flees, or the fight is talked out of.

## Who decides what

The line follows [ADR-0002](../adr/0002-application-form-factor.md): the model
narrates, decides and asks; code does the arithmetic and owns durable state;
[ADR-0004](../adr/0004-character-state-ownership.md) decides which numbers the
system holds at all.

| Question | Decided by |
| --- | --- |
| Does the player's attack hit the opponent? | **Code**, against the opponent's hidden armour class |
| Does the opponent's attack hit a character? | **Code**, which rolls for the opponent |
| How much damage a trap, a hazard or an opponent's spell rolls | **Code**, with the dice the text gives |
| Who is in reach of it, and whether a saving throw ended it, halved it or did nothing | **Model**, from the fiction and the reported totals |
| How much damage, after resistances, temporary hit points and the 0 HP rule? | **Code** |
| Does the opponent succeed on a saving throw? | **Code**, which rolls for the opponent |
| Turn order | **Code**, from the reported and rolled initiative |
| The player's own modifiers, attack bonus, damage dice, spell save DC | **Player**, from the paper sheet |
| What a character can do: its spells and their casting time, its features, the number of its attacks | **Player**, from the paper sheet and the players' book |
| Death saving throws and their tally | **Player**, on the paper sheet's boxes |
| What the opponent does, whom it targets, when it flees | **Model** |
| Whether advantage or disadvantage applies | **Model**, from the fiction; code applies it |
| Whether an action needs a roll at all, and what a narrative action achieves | **Model** |
| How a declared action maps to the tools | **Model** |

Everything in the code column changes state only through a tool
([ADR-0002](../adr/0002-application-form-factor.md), commitment 3). Everything
in the model column is narration or a tool argument, never a state change on
its own.

The table plays by the 2024 rules. The model has neither the sheet nor the book,
only a memory that may be of another edition. It takes the number of attacks as the
player says it. About anything else that surprises it, it may ask once whether the
sheet or the book says so. When the player confirms it or names the book, it holds
for the rest of the session. A player's word changes nothing in the code column.

## Dice

- The players roll their own dice and report **totals**, with the natural d20
  result when it is a 1 or a 20. A player may let the table screen roll a die
  at their click; that roll is still the player's, and reaches the model as
  text like any other (`d20: 14 + 5 = 19`).
- The code rolls for the opponent. It never rolls for a player character. It also
  rolls [the damage of an effect](#damage-that-comes-from-no-attack), in a fight and
  outside one, and outside a fight on the adventure's tables.
- Every roll the code makes is a record: purpose, dice expression, the
  individual dice, the modifier, the total, and the mode (normal, advantage,
  disadvantage). It goes to the session journal and the game master view
  ([ADR-0006](../adr/0006-game-master-view-and-session-journal.md)), never to
  the table's stream.
- The random source is injected and seeded per session, and the seed is
  journaled. A session's opponent rolls are reproducible, and the rules core is
  tested with fixed sequences rather than with luck.

## The flow of an encounter

### 1. Start

The encounter is started with the opponents: an encounter of the adventure,
by its path, when the dungeon master judges that its trigger is met, or for a
fight the adventure does not name, each monster's identity and how many of it
there are. For an encounter of the adventure the code works out the opponents
for the party at the table, from its `scaling` and its counts, and rolls a
count given as dice. Opponents of a monster that comes more than once are
numbered, by id and by name (`mill-rat-1`, "Mill Rat 1"); one that comes once
keeps the monster's id and name. Every tool that concerns an opponent names it
by its id; `opponent` names the only one, and is refused while there are
several.

When a character attacks a creature and no encounter is running, the model
decides before any roll which creatures join, by the adventure's notes and the
trigger. If the trigger is met, the encounter begins. If it is not, the fight has
only the creatures that take part, or there is no fight: the creature runs or
falls, and the model tells the outcome. A tool that needs an encounter refuses
while none is running, and says to check this first, so that starting one is not
the way to make the call work.

Before it asks for anything, the model tells the table in one or two sentences
what turns on the party and why, as the characters see it. Then it asks every
player for **initiative**: a d20 plus their Dexterity modifier, rolled and added
at the table. An attack declared before the turn order is fixed is kept, with a
roll already reported, and taken up on that character's turn; the player may
choose something else by then.

An encounter needs a party: the code refuses to start one before the
characters are entered. It also refuses to start a second while one is
running; an encounter that has ended can be followed by a new one.

### 2. Initiative

Each reported total is recorded, together with the Dexterity modifier the
player added: a tie with the opponent cannot be decided without it, and the
model cannot see the opponent's total to know whether to ask. The modifier is
held for the encounter only, not on the character. The code rolls the
opponents' initiative when the encounter starts, one roll for each opponent,
so each takes its own place in the turn order. Once every character has a
value, the turn order is fixed for the encounter:

- highest first
- a tie between a character and the opponent goes to the higher Dexterity
  modifier; if that ties too, the character goes first
- ties between characters are resolved in the order the players reported them;
  the table can reorder them before the first turn

When several characters tie with the opponent, each is placed against the
opponent by the rule above: those whose modifier is at least the opponent's go
before it, the others after it, and each of those two groups keeps the order
the players reported. That can put a later-reported character first; the
pairwise rule against the opponent wins over the reporting order. Opponents
that tie with each other go in the order of their Dexterity modifiers, highest
first, and a character tied with several is placed before the first of them
whose modifier is not higher than its own.

A total can be recorded again, to correct it, until the order is fixed; after
that the order stands for the encounter.

The order and the current round are public. The opponents' initiative totals
are not.

### 3. A character's turn

The acting character is preselected in the client, so the model knows who is
speaking. The player declares an action in free text. The model maps it to one
of the cases below, or handles it narratively.

**Attack roll.** The player reports the attack total, and the natural roll if
it was a 1 or a 20. The code compares with the opponent's armour class:

- natural 1: a miss, whatever the total
- natural 20: a hit and a **critical hit**, whatever the total
- otherwise: a hit when the total is at least the armour class

Only on a hit does the model ask for damage. On a critical hit it reminds the
player to roll the damage dice twice; doubling is the player's arithmetic,
because the damage dice live on the sheet. The player reports the damage total
and its type.

If a player reports attack and damage together, the damage is used only if the
attack hits.

**Spell or effect with a saving throw.** The player names the ability and their
spell save DC. The code rolls the opponent's saving throw with its modifier and
reports success or failure. On a failure the player reports the damage. On a
success, an effect that deals half damage is applied **halved, rounded down, by
the code**; the model says so in the tool call rather than halving in its head.

**Healing and temporary hit points** on a character: the player reports the
amount. Healing never raises current hit points above the maximum, and a dead
character cannot be healed. Temporary hit points do not stack: the higher value
is kept.

**Anything else** — dashing, hiding, helping, dodging, talking, a skill check —
is adjudicated narratively by the model in iteration 001. It may set a
condition through a tool; it may not change a number by describing it.

The turn ends when the model ends it through a tool. The next combatant in the
order acts; every opponent that follows acts in the same answer, until it is a
character's turn again. After the last one, a new round starts. An opponent that
is down or has left the fight is passed over.

### 4. An opponent's turn

Each opponent acts on its own turn. The model decides what the opponent does
and whom it targets — including whether it attacks at all. For an attack it
names one of the opponent's declared attacks, the target character and the
mode (normal, advantage, disadvantage). The code then:

1. rolls the d20 in that mode and adds the attack's bonus
2. natural 1 misses, natural 20 is a critical hit, otherwise compare with the
   target's armour class, which the system holds
   ([ADR-0004](../adr/0004-character-state-ownership.md))
3. on a hit rolls the damage — the damage dice twice on a critical hit, the
   modifier once. An attack can deal damage of several types; each part has its
   own dice, and all of them count twice on a critical hit
4. applies the sum to the character as described under [Damage](#damage). One hit
   stays one hit, however many parts it has: one failed death saving throw, two on
   a critical hit, and the sum decides whether it kills outright

The result goes back to the model, which narrates it. The table learns the
outcome from the narration and from the status panel, not from a dice record.

A multiattack is the model calling the attack tool once per attack. The
opponent's stat block declares how many attacks it has; the code refuses more
than that in one turn. For that count to mean anything, the code accepts the
opponent's attacks only on its own turn — there are no reactions in
iteration 001 — and gives them back when the turn passes. Each opponent counts
its own attacks.

**An opponent can leave a fight that goes on**: it flees, surrenders or is driven
off. When it does is the model's decision, on whoever's turn it happens. The code
records it through `opponent_leaves`. From then on the opponent takes no turns, and
the code refuses its attacks and saving throws, attacks on it and damage to it. If
it leaves on its own turn, that turn still ends with `end_turn`. It does not come
back into the same fight. An opponent that is down cannot leave.

**An opponent can be in disguise**: the table sees it as another monster until it shows
itself. When it does is the model's decision, or follows from its stat block, and changing
shape costs what the stat block says. The code records it through `opponent_shows_itself`.
It fights with its own numbers all along.

**An opponent can split in two**, as some oozes do when they are cut. Whether it does is the
model's decision, by its stat block, which can ask for a type of damage, a size or a minimum
of hit points. The code records it through `opponent_splits`:

- In its place stand two of the same monster. Each has half the hit points it had, rounded
  down, and is one size smaller.
- The first keeps its id, its name and its conditions. The second gets an id and a name that
  no opponent of the fight has or had ("Old Dough 2"), and no conditions.
- Both act at the initiative of the one that split, the second right after it. Whose turn it
  is stays as it was. A split before the turn order is fixed rolls nothing either.
- Both count for the end of the fight.

The code refuses it for an opponent that is down, has left or is still in disguise, that has
fewer than 2 hit points, or that is tiny. Whoever splits on their own turn keeps the attacks
already made; the second one has its own.

### 5. End

The model ends the encounter with an outcome: `opponent_defeated`,
`opponent_fled`, `party_fled`, `party_defeated`, `parley`. The code refuses
`opponent_defeated` while any opponent is still standing, naming those that are, and
`party_defeated` while any character is conscious, so the outcome and the state
cannot disagree. An opponent that has left the fight is not standing any more. But
when all of them have left and none is down, they were not defeated, and the code
refuses that too: they fled.

After the end, the model may go on narrating: how the fight's aftermath looks,
what the party finds, where the story turns. The tools that touch the opponent
refuse once the encounter has ended. Damage, healing, temporary hit points and
conditions on a character still go through their tools, and a new encounter can
be started.

## Damage

Applied by the code, in this order, whoever the target is:

1. **Halving on a successful save**, rounded down, when the effect deals half
   damage on a success. It comes first: the save decides how much damage the
   effect deals, and the target's defences then apply to that.
2. **Resistance or vulnerability** from the target's stat block: halved rounded
   down, or doubled. Immunity reduces the damage to 0. Characters declare none
   in iteration 001 — a player whose character resists a type says so, and the
   model reports the reduced amount. An opponent's attack is already applied by then.
   The model names each part with its type, the player halves the one the character
   resists, and the model gives the difference back as healing.
3. **Temporary hit points** absorb damage first.
4. **Current hit points** take the rest, never below 0.

### Damage that comes from no attack

A trap, a hazard, a spell or a breath has no attack roll, but its damage is rolled all the
same, and by the code. The dungeon master calls `effect_damage` with what the damage comes
from, its dice, its type, and everyone it reaches:

- **One effect is one call and one roll**, whomever it reaches. For each target the model
  says whether it takes all of it, half or nothing. The code halves, rounding down.
- **The saving throws come first.** A player rolls for their character and reports the total,
  and the model compares it with the difficulty class. For an opponent the code rolls, through
  `opponent_saving_throw`.
- **It works in a fight and outside one**, and on anybody's turn: a trap has none. It is not
  one of an opponent's attacks, and does not count as one.
- **The dice come from the text**, never the average printed beside them. Where a text has
  none, the model chooses dice, not a number.
- **The code refuses what cannot be an effect's dice**: a die that does not exist, no dice or
  more than 40, more than 100 added. It also refuses a target that is dead, down, out of the
  fight, unknown or named twice. Every target is checked before the dice fall, so after a
  refusal nobody is hurt.
- An effect of two types is one call for each, the second without those who fell at the first.

From there on it is damage like any other, by the rules above and below. A character's
resistance is on the sheet, so the model gives the difference back as healing, as for an
opponent's attack. Damage that a player rolls, such as their own spell's, goes through
`apply_damage`.

### At 0 hit points

- **An opponent** is down. Whether it dies, collapses or surrenders is
  narration. It takes no more turns, and the code refuses its attacks and
  saving throws, attacks on it and further damage to it; conditions can still
  be set and removed.
- **A character** falls unconscious: the code sets the `unconscious` condition.
  If the damage left over after reaching 0 is at least the character's maximum
  hit points, the character dies outright, and the code sets `dead` instead.
- **Damage to a character already at 0** is a failed death saving throw — two
  on a critical hit. The model tells the player to mark it on the sheet. It
  also ends `stable`. And since all of it is left over after reaching 0, the
  rule above applies too: damage at least the character's maximum hit points
  kills outright.
- **Damage to a dead target** is refused.

Death saving throws stay on paper. The sheet has the boxes, the player rolls
and tallies, and nothing about them is arithmetic the system needs to
adjudicate anything else — by the rule in
[ADR-0004](../adr/0004-character-state-ownership.md), paper keeps them. The
player reports the outcome: stable (the model sets `stable`), dead (`dead`), or
a natural 20, which is healing of 1 hit point. Any healing on a character at 0
removes `unconscious` and `stable`.

## Conditions

The system holds active conditions for characters
([ADR-0004](../adr/0004-character-state-ownership.md)) and for each opponent.
Any condition name from the SRD can be set and removed through a tool, plus
`stable` and `dead`.

In iteration 001 the code **enforces** only what the damage rules above need:
`unconscious` at 0 hit points, `dead`, `stable`, and their removal by healing.
The mechanical effects of every other condition — advantage against a prone
target, disadvantage for a poisoned attacker — are the model's judgement,
passed as the mode of the roll. Moving an effect into code later changes no
tool contract, which is the point of designing the contracts from the domain.

## The opponent

One stat block, from the **SRD 5.2.1** under CC-BY-4.0 with the attribution
the licence requires: the **Ogre** (challenge rating 2, one attack per turn, no
special rules the code would have to ignore). The system holds, for the
opponent:

- name, armour class, hit points (the stat block's fixed value, not rolled)
- Dexterity modifier for initiative, and saving throw modifiers
- attacks: name, attack bonus, damage dice, damage modifier, damage type, and the
  same for each further part of the damage
- number of attacks per turn
- resistances, vulnerabilities, immunities
- active conditions

It is loaded through the `AdventureRepository` port
([ADR-0003](../adr/0003-adventure-content-separation.md)), from an in-memory
implementation in iteration 001. From iteration 002 an opponent comes out of an
adventure package instead, and nothing above the port changes. Active
conditions are state rather than stat block: the session holds them once the
encounter runs, not the content.

The premise that frames the fight — two or three sentences, where and why — is
original text written for this project and stored with the opponent's fixture.

Both live in `src/dungeon_master/adventure/fixtures/iteration-001/`, laid out
like an adventure package, with their provenance and the SRD's attribution
statement in `fixtures/PROVENANCE.md`. The Ogre is stored as the monster entry
of the [v1 adventure package](../adventure-package.md): the stat block's
ability scores and printed values, from which `Monster` derives the Dexterity
modifier and every saving throw the book does not print. `EncounterSetup`
holds the premise.

The Ogre's three javelins are not counted: whether it has one left to throw is
the model's judgement, like distance.

Everything about the opponent except its name and what the narration reveals is
hidden from the table. The game master view shows all of it.

The same holds for the difficulty class of a check or a saving throw the model
asks a player for: the player reports the total, the model compares it, and
the narration tells the outcome in words, never the DC.

## What the table sees

| On the table's stream | Only on the game master's stream |
| --- | --- |
| Narration | The opponents' armour class, hit points, conditions |
| Party state: every field ADR-0004 assigns to the system | Every roll record |
| Whose turn it is, and the round | Every tool call, its arguments and its result |
| That an encounter started and ended, the opponents' names and which are down or have left, the outcome | The model's plan, and which opponents are in disguise |

## The tools this implies

Named here for their meaning; the schemas are
[the event contract's](../event-contract.md#the-dungeon-masters-tools).
Every tool that changes state produces an event; which stream carries it
follows the table above.

| Tool | Changes | Notes |
| --- | --- | --- |
| `start_encounter` | encounter, opponents | rolls each opponent's initiative; returns what their stat blocks say in words |
| `record_initiative` | turn order | one call per character, with the Dexterity modifier |
| `resolve_player_attack` | nothing | returns hit, miss or critical hit |
| `opponent_saving_throw` | nothing | returns success or failure |
| `opponent_attack` | the target character | rolls, compares, applies damage |
| `apply_damage` | the target | player-reported damage; halving on a save is a flag |
| `effect_damage` | everyone the effect reaches | rolls once, applies all, half or nothing to each; bound to no turn and no count of attacks |
| `heal` | a character | capped at the maximum; clears `unconscious`, `stable` |
| `set_temporary_hit_points` | a character | keeps the higher value |
| `add_condition`, `remove_condition` | the target | |
| `end_turn` | turn order | advances to the next combatant, and the round |
| `opponent_leaves` | the opponent, encounter | out of a fight that goes on; refused for one that is down or has left |
| `opponent_shows_itself` | the opponent, encounter, turn order | ends a disguise: its real name and portrait; refused for one that is in none |
| `opponent_splits` | the opponent, encounter, turn order | two of half the hit points, one size smaller; refused for one that is down, has left, is in disguise or cannot get smaller |
| `end_encounter` | encounter | refused when the outcome contradicts the state |

A tool that refuses returns the reason to the model, so the model can correct
itself instead of narrating something the state does not support.

## Narration language

The table plays in German by default. One configuration value, `DM_LANGUAGE`
(`de` or `en`), sets the language of the narration and of everything the
screen shows, condition names included; it is fixed for the session. Prompts,
tool names, the journal and everything in this repository are English. The
dice are named as the table names them: a roll reaches the model as
`W20: 14 + 5 = 19` at a German table.

## Deliberately not in iteration 001

- Allies or summoned creatures
- Positions, distance, movement, reach, opportunity attacks — there is no map
- Reactions the code resolves, legendary actions, lair actions, recharge abilities
- Spellcasting by the opponent
- Opponent hit points rolled from hit dice
- Mechanical effects of conditions beyond those listed under
  [Conditions](#conditions)
- Concentration
- Character resistances, and anything else a character computes from the sheet
- Surviving a restart in the middle of a fight

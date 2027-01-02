# ADR-0012: A game can play the whole adventure, and its prompt stops growing with the first follow-up quest

- **Status:** accepted
- **Date:** 2027-01-02
- **Deciders:** Maintainer
- **Supersedes:** — (point 10 replaces point 11 of [ADR-0011](0011-places-and-quest-of-a-game.md) once it is built)
- **Superseded by:** —

## Context

A game today plays one quest, chosen on the start screen. Next, the group
begins the adventure where it begins, finds its quests in the story and plays
them one after the other, for months, while the adventure is still being brought
in quest by quest. So two questions are open (#187): what does such a game hold,
and what is the dungeon master given of its places?

ADR-0011 puts all places of a game into the system prompt, for now, and has the
backend warn from 100,000 characters on. It names a game with many quests as a
reason to look at this again.

What was measured for this record, with the Agent SDK this project uses (0.2.163
with its bundled CLI), against a stand-in for the API that recorded the requests:

- **The limit is reached with the first three quests.** With a town, the three quests that open an
  adventure and their places, the prompt has 99,000 characters, not the 70,000 it
  was estimated at. The largest place alone has 37,500. Of the 99,000, 26,000 are
  rules, instructions, tables and quests.
- **A whole adventure would be 340,000**, estimated for about 15 places from
  the five there are. With the largest place in full and the others
  in short it would be 96,000. An overview of a place and the way there are about
  1,100 characters, a person 200 to 1,500.
- **It would still fit the model.** The model the group played with has a context
  of a million tokens. The longest evening so far, 48 turns, began at 22,000 and
  ended at 90,000. So size is a question of cost, attention and secrets, not of
  what is possible.
- **A changed system prompt arrives with `snapshot: False`**, in a resumed agent
  session too, and also in one whose first prompt was recorded. Without it the
  first prompt is sent, as measured before.
- **A long tool result can arrive whole.** At 52,000 characters it is replaced
  by its beginning and a path, as measured before. With the tool's annotation
  `maxResultSizeChars`, 150,000 arrived whole. ADR-0011 did not know of it.

## Decision drivers

- A saved game holds for quests that do not exist yet.
- Travelling stays one turn: departure, way and arrival.
- The dungeon master never plays on with an old or cut text without anyone
  noticing.
- A person in one place can talk about another, and one who comes along is still
  the same person.
- What is built now is not thrown away with a harness of our own (#166).

## Options considered

### Option A: All places stay in the prompt, with a higher limit

- Good: nothing to build.
- Good: everybody can talk about everything.
- Bad: every request carries the whole adventure, several times per turn. It gets
  more with every quest brought in.
- Bad: the dungeon master knows every secret of the adventure from the first turn
  on, where ADR-0011 accepted it for two or three places.

### Option B: All places while they fit, the current one in full after that

- Good: nothing to build before the next quest.
- Bad: two ways to maintain and to test, and a game changes from one to the other
  in the middle, on the evening its fourth quest becomes available.

### Option C: The current place in full, by a changed system prompt

The same agent session, with `snapshot: False`.

- Good: the text stands where it is never summarised.
- Bad: it takes effect with the next turn, so arriving needs a turn nobody
  declared.
- Bad: if the CLI changes its habit, the old place stays, and nothing says so.

### Option D: The current place in full, by a new agent session at every journey

- Good: the context starts small again.
- Bad: arriving needs a turn of its own, as in Option C.
- Bad: what the dungeon master neither said nor wrote down is lost at every
  journey.

### Option E: The travel tool returns the place, and the prompt follows

The tool's result has the new place in full, so the same turn can arrive there.
From the next turn on, the system prompt has it in full and the place that was
left in short, as in Option C.

- Good: travelling stays one turn, in one agent session.
- Good: each half covers the other. If the prompt were not renewed, the text would
  still be in the conversation. If the CLI summarised the conversation, it would
  still be in the prompt.
- Good: the prompt stays at today's size for a whole adventure.
- Bad: the place's text is in the context twice after the journey.
- Bad: after each journey the conversation is processed once without the cache.
- Bad: it depends on two habits of the CLI. A test has to hold them.

## Decision

We choose **Option A for now**, and **Option E from the first quest on that
follows the three an adventure opens with**.

The three opening quests and their places are all there is to play in the current
iteration. They come to what ADR-0011 set as the limit, and a model with a context
of a million tokens takes that easily. So the group can begin its adventure
without waiting for a change it would not notice. The next quest is where the
prompt would start to grow without an end. Option E is decided here, so that this
quest does not have to wait for another record.

This is not Option B: nothing switches while a game is played. Option A is removed
when Option E is built.

### What a game holds

**1. A game can play the adventure.** It begins at the adventure's start, and
`Game` says so in a field of its own. It has no single quest. A game saved before
has neither the field nor another meaning: it plays its quest, its scene or its
fight as before. `SAVE_VERSION` stays 1.

**2. Its quests are all quests of the package that can be played**, worked out from
the package each time and not saved. So a quest that is brought in later is there
when the game is continued. The state holds only those the party has accepted or
completed, as now.

**3. A quest that is not available yet does not exist for the dungeon master.** It
is not told of it, and the tool refuses it. Whether one is available is a function
of how the game's quests stand (#189).

**4. Its places are the start and those of its available, accepted and completed
quests.** So they grow with the game. A place once in the game stays in it.

**5. The dungeon master learns of a new quest when it completes the one that opens
it.** The tool's result tells the quests that have become available, with their
text and that of the places they add, and carries the annotation measured above so
that all of it arrives. The system prompt has them from the next agent session on.

**6. Several quests can be accepted at the same time, and none is given up.** One
the party does not go on with stays accepted. That costs nothing, because another
can be taken on meanwhile.

**7. Starting with a single quest stays**, for an evening with one, and for trying
out what was brought in. It has the places of that quest only.

**8. What the package no longer has is dropped with a warning**, as today: a quest's
state too. The game cannot go on only when the place the party is at is gone. So a
quest's id is not changed once it has been played.

### What the dungeon master is given for now

**9. The system prompt has all places of the game in full** (ADR-0011, point 11). The
warning at 100,000 characters stays as it is. It will appear in this iteration, and
is expected.

### What the dungeon master is given from the first follow-up quest on

**10. The system prompt has the current place in full and the other places of the
game in short**, in every game with more than one place. "In short" is the
overview, the way there, and the people the party has met who have their home
there, in full. So somebody can talk about the other place, and a miller who
comes along to the town is still the same miller.

**11. Travelling returns the new place in full, in the same turn.** The next turn's
prompt has it, and the place that was left in short.

**12. The system prompt is put together for every turn, from the game and its
state**, still in one place in the code. It changes only when the party travels or
a quest takes a step, and is the same to the letter otherwise, so that the prompt
cache holds. A new quest (point 5) is then in it from the next turn on.

**13. A test runs the CLI against a stand-in for the API** and fails when a changed
system prompt is not sent, or when a place of 100,000 characters does not arrive
whole.

**14. The warning stays**, then for the prompt of a turn.

## Consequences

What becomes easy:

- Playing the adventure from its beginning in this iteration, without a change to
  how the dungeon master is told of its places.
- Continuing a game with an adventure that has grown. Nothing that is saved changes
  with points 10 to 14.
- A harness of our own. It takes over points 1 to 8, 10, 12 and 14. Between two
  requests of a turn it can change the prompt itself, so points 11 and 13 fall
  away.

What becomes hard, and what we accept:

- For now, the dungeon master knows the secrets of all opening quests from the
  first turn, and every request carries them.
- The iteration that brings the first follow-up quest also builds points 10 to 14.
- From then on, the dungeon master knows of another place only its overview and the
  people met there. What it has read on a visit stays in the conversation until the
  evening ends.
- From then on, the story of the evening is processed without the cache once per
  journey. At the end of the longest evening so far, that was 90,000 tokens.
- A group that fails too many of the opening quests for good may never open the
  next, because there is no state for a failed quest.

What we are committed to:

- A quest's id is as lasting as a saved game.
- The first follow-up quest is not played before points 10 to 14 are built.

Revisit point 6 if a group fails a quest for good and others depend on it: a state
for a failed quest is then an addition. Build points 10 to 14 earlier if the
dungeon master mixes up places or gives one away while the party is in another.
Revisit them if the harness of our own is built first.

## Follow-up

- #189 implements the function of point 3.
- #190 implements points 1 to 9.
- An issue for points 10 to 14, in the iteration that brings the first follow-up
  quest.

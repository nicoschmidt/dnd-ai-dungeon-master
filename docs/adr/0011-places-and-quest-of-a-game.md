# ADR-0011: The state says where the party is and how its quest stands, and only tools change it

- **Status:** proposed
- **Date:** 2026-12-24
- **Deciders:** Maintainer
- **Supersedes:** —
- **Superseded by:** —

## Context

A quest is given in one place, solved in another and rewarded in the first
again. A game today has exactly one location. It is chosen when the game starts,
the system prompt is built from it once and says that the party stays there, and
the saved game names it as what is played. So two questions are open (#154): how
does the dungeon master get the text of the next place, and what does a game keep
of the quest it plays?

One plan for later matters here. The maintainer intends to replace the Agent SDK
with a harness of the project's own, which would decide for every single request
what the model is given. So this record separates what should hold for good from
what is the simplest way for now.

What was measured for this record, with the Agent SDK this project uses (0.2.163
with its CLI 2.1.286), against a stand-in for the API that recorded the
requests:

- **A resumed agent session keeps its first system prompt.** Every turn resumes
  the session and passes the system prompt again. A different one is ignored
  without an error: the request still carries the first. That is documented, and
  has been the default for a custom prompt since CLI 2.1.265. With
  `snapshot: False` in the system prompt's options, the new one is sent.
- **A long tool result does not arrive.** Up to about 50,000 characters it is
  passed on whole. Above that, the CLI writes it to a file and gives the model
  the beginning and the path. The dungeon master has no tool to read a file, so
  the rest would be missing.
- **Places are small.** The dungeon master reads the largest location so far, one
  with 18 areas, as about 24,000 characters. The rules and instructions around it
  are 8,000. A whole adventure book of 60 pages would come to roughly 200,000.

## Decision drivers

- A secret of one place does not come out in another.
- Leaving and arriving read as one story at the table.
- What is saved does not depend on how the prompt is built, because a saved game
  is expensive to change and a prompt is not.
- As little machinery as the first quests need. Several quests in one game come
  with iteration 003.
- What is decided for good outlives the Agent SDK.

## Options considered

### How the dungeon master gets the next place

#### Option A: All places of the game in the system prompt

The places are known when the game starts. A tool records that the party
travels; the prompt stays the same.

- Good: departure, journey and arrival happen in one turn, in one story.
- Good: the prompt never changes, so neither the recorded prompt nor the prompt
  cache matters.
- Good: people in the first place can tell what they would know of the second.
- Good: the smallest change.
- Bad: the dungeon master reads the secrets of a place before the party is there.
- Bad: it grows with every place. Two or three are about as large as the one
  location played today. A whole book is not.

#### Option B: The travel tool returns the new place's text

- Good: only what is needed, when it is needed, and still in one turn.
- Bad: a place above 50,000 characters silently loses most of its text.
- Bad: the text is part of the conversation. When the CLI compacts a long one, the
  text becomes part of a summary, and paths and secrets can be lost with it. The
  system prompt is not summarised.
- Bad: the system prompt still describes the first place as the scene.

#### Option C: A new system prompt for every place, in the same agent session

- Good: the prompt holds one place at a time.
- Bad: it takes effect only with the next turn, so arriving needs a turn that
  nobody declared. That turn can fail on its own and must be repeatable, as the
  opening is.
- Bad: it depends on `snapshot: False`. Forgotten, or changed in the CLI, the
  dungeon master would go on with the old place, and nothing would say so.
- Bad: the whole conversation is sent uncached once per journey.
- With a harness of our own, the first two would not hold: the prompt could change
  between two requests of the same turn, right after the travel tool.

#### Option D: A new system prompt in a new agent session

As when a saved game is opened (ADR-0009): the new session is told the story, the
plan and the state.

- Good: one place at a time, and the context starts small again, which helps on a
  long evening.
- Good: the way there is built and tested.
- Bad: arriving needs a turn of its own, as in Option C.
- Bad: what the dungeon master neither said nor wrote down is lost at every
  journey, in the middle of an evening and not only after a pause.

### What a game keeps of its quest

#### Option E: Nothing; the plan and the story tell

- Good: no new state.
- Bad: the page has nothing to show, and whether a quest is done would have to be
  read out of prose. Quests that open after others (003) need to know it.

#### Option F: A state per quest, set by the code

- Good: cannot be forgotten.
- Bad: the code cannot see when an objective is met. It is prose, and so is what
  happens at the table.

#### Option G: A state per quest, set by the dungeon master through a tool

- Good: as with every other durable fact (ADR-0002): the model judges, the code
  records and refuses what cannot be.
- Bad: it can be forgotten, so the turn's prompt has to remind it.

## Decision

We choose **Option G** for the quest, and for the places **Option A for now**.

The part that is expensive to change is what a game keeps and how it changes:
points 1 to 10. It is the same for A, C and D and does not depend on the Agent
SDK. How the dungeon master is told about the places is points 11 to 13. Option A
is the simplest way for the two or three places of one quest, it keeps travelling
in one turn, and it depends on none of the CLI's habits measured above. It is not
meant for a whole adventure, and replacing it touches no saved game.

### For good

**1. The places of a game follow from how it was started.** A quest has the
location where it is given, and the locations of its targets. A game started as a
scene or a single fight has one location, as before. The places are worked out
from the package each time and not saved. A game cannot go anywhere else, and the
prompt says so.

**2. A quest begins where it is given:** at the location of its giver's `area`, or
of the giving NPC's `home`. A quest without such a location cannot be started.

**3. `Game` says what was chosen, the state says where the party is.** `Game` gets
the quest's id beside the location the game began at, and never changes. The
state gets the current location. In a game saved before this there is no quest,
and the current location is the one it began at. Both are additions, so
`SAVE_VERSION` stays 1.

**4. The dungeon master moves the party with a tool, when it sets out.** From then
on the party counts as being at the new location: on the way first, then
arriving. The package lists an encounter on the way with the destination, and one
when leaving with the place that is left. So the first comes after the move, the
second before it. Moving is refused for a place that is not one of the game's, for
the one the party is at, and while a fight is running. After it, the party is in
no area until the dungeon master records one.

**5. What belongs to another place is refused, not only forbidden.** The tools
that reveal a secret or a read-aloud block, enter an area or start an encounter
by its path accept only paths of the current location, and name the travel tool
when they refuse. The introduction, handouts, pictures and people belong to no
single place and stay as they are. This is the answer to the first driver: the
dungeon master knows every place, but the table gets a place's own text only
there.

**6. Every turn's prompt says where the party is**, beside the area it already
names.

**7. A quest in a game is untouched, accepted or completed.** The state holds this
by the quest's id, so that a game can have several later. The dungeon master
records a step with a tool. It is refused for a quest the game does not have, for
a step back and for completing what was not accepted. Giving up is not a state: a
group that does not go on leaves the game, which stays saved.

**8. The table sees a quest's name and state, from the moment it is accepted.** The
objective, the reward and the notes can hold secrets. They reach the table as
narration, or as the quest's handout. The game master view shows them.

**9. The journal says when the party arrives somewhere**, with the record it
already writes for a scene: once per move instead of once per session.

**10. A game that cannot go on says why** (ADR-0009, point 10). A quest the package
no longer has is a new reason. A place that is gone, or has nothing to play any
more, is a missing scene as before.

### For now

**11. The system prompt holds all places of the game**, each marked with its name.

**12. What the dungeon master is told of the adventure is put together in one
place in the code, from the game and its state.** Only what a tool returns comes
beside it. Whoever changes point 11 changes it there.

**13. The backend warns in its terminal when a game's system prompt is longer than
100,000 characters.** That is the signal that point 11 has reached its end, before
a group notices it at the table.

## Consequences

What becomes easy:

- A quest across several places, with one prompt and one agent session.
- Moving to a harness of our own: it takes over points 1 to 10 as they are.
- The sketch, the reveals and the game master view stay per place, because every
  path already begins with its location.
- Going back to a place needs nothing special.

What becomes hard, and what we accept:

- The dungeon master knows the next place's secrets from the first turn, as a
  human who has read the adventure does. The tools keep that place's texts and
  fights from coming early. They cannot stop a hint in its own words.
- Every place is sent with every request, and one turn makes several. As a rule it
  comes from the prompt cache, at a fraction of the price. After a pause longer
  than the cache lives, all of it is processed again.

What we are committed to:

- Where the party is, is state, and only a tool changes it.
- A path of a place is used only while the party is there.

Revisit points 11 to 13 if: the warning appears; the dungeon master mixes up
places, or gives one away while the party is in another; 003 lets a game have many
quests; or the harness of our own is built. The likely successor is the current
place in full, with a short overview of the others. In a harness of our own, that
is Option C without its drawbacks. With the Agent SDK it is Option D, or Option C
with `snapshot: False` held by a test against a stand-in for the API. Size will
matter more then: the subscription is reached through Claude Code's own login
([ADR-0007](0007-model-credentials.md)), so a harness of our own is expected to
run on an API key and pay for every token.

## Follow-up

- #155 implements points 1, 3 to 6, 9 and 11 to 13, for a game with several places.
- #156 implements points 2, 7, 8 and 10, and starts a game with a quest.
- #158 offers a quest only when point 2 gives it a beginning and all its places
  have something to play.

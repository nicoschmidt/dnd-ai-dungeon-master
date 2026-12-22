# ADR-0009: A saved game is a snapshot after every turn, and the dungeon master resumes from it alone

- **Status:** proposed
- **Date:** 2026-12-22
- **Deciders:** Maintainer
- **Supersedes:** —
- **Superseded by:** —

## Context

Everything a session holds lives in the memory of one process. When the backend
stops, the game is gone. Resuming a game (#67) needs an answer to two questions:
from what is the session's state restored, and what does the dungeon master
still remember?

[ADR-0006](0006-game-master-view-and-session-journal.md) left the first one
open. It decided that the journal is a record, not persistence, and that
restoring a session by replaying it would be a separate decision. This is that
decision.

A game consists of three things today:

- **The state** the tools change: the party, the encounter, the opponents, the
  initiative, the plan and the revealed paths. It is small and explicit
  ([ADR-0002](0002-application-form-factor.md), commitment 3).
- **The story** on the table's screen: the declared actions, the narration and
  the read-aloud blocks, held as the table's event log.
- **The dungeon master's memory**: the agent session, which every turn resumes
  by its id. Its transcript is a file that belongs to Claude Code.

The third one is the difficult one. The spike (#127) looked at it with the
Agent SDK, and at one game the maintainer played:

- **Transcripts expire.** Claude Code deletes them after 30 days by default.
  The setting (`cleanupPeriodDays`) belongs to the maintainer's whole Claude
  Code installation, not to this application. A group that meets once a month
  would lose the memory between two evenings.
- **A missing transcript is an error, not a fresh start.** The CLI refuses to
  resume before it calls the model.
- **A transcript does not stop where the state stops.** With the backend killed
  in the middle of a turn, the resumed agent still had the interrupted action in
  its conversation. State restored from the last finished turn would then
  contradict what the dungeon master remembers.
- **The story is small, the transcript is not.** 27 declared actions in about
  an hour made roughly 15,000 characters of actions, narration and read-aloud
  text. The agent's context grew from about 20,000 tokens to between 60,000 and
  80,000 in the same time, because it also carries every tool call and result.

## Decision drivers

- A game resumes after any pause, also after months, and after a crash.
- State, story and memory come from the same moment. They never contradict each
  other.
- One way to resume, used every time. A fallback that runs once a year is where
  the bugs are.
- The application never touches a subscription credential
  ([ADR-0007](0007-model-credentials.md)).
- State grows with every iteration. An older game should survive that.
- Adventure text and hidden state stay outside the repository
  ([ADR-0003](0003-adventure-content-separation.md)).

## Options considered

### Where the state and the story come from

#### Option A: Replay the session journal

- Good: nothing new is written; the journal already records every change.
- Bad: its format becomes a contract that every older game depends on, which
  ADR-0006 names as the price. It has changed shape once already, and it is
  meant to stay free to.
- Bad: it does not hold everything. The narration of a turn is one text, so
  where a read-aloud block stood in it is lost.
- Bad: every kind of change needs code that applies it a second time, beside the
  tool that made it.

#### Option B: A snapshot after every turn

One file per game, replaced as a whole.

- Good: restoring is reading, not recomputing. What was saved is what comes
  back.
- Good: the journal stays what it is.
- Bad: a second file format, with a version of its own.
- Bad: only the latest moment is kept, so there is no going back.

### What the dungeon master remembers

#### Option C: Resume the agent session from its transcript

- Good: the dungeon master remembers everything, also what it thought and never
  said.
- Bad: gone after 30 days, and wrong after a crash, as described above. Both
  need a fallback, so Option E has to be built anyway.

#### Option D: Keep a copy of the transcript with the saved game

Either through the SDK's `SessionStore`, or by copying the file and putting it
back.

- Good: does not expire, and a copy taken after a finished turn fits the state.
- Bad: to resume from a `SessionStore`, the Python SDK reads the maintainer's
  login from the macOS Keychain, inside the backend's process, and writes it to
  a temporary directory. ADR-0007 rules that out.
- Bad: copying the file by hand depends on a file format and a directory layout
  that are Claude Code's own and change with its versions. A game saved months
  ago would be resumed by a newer CLI, so this needs Option E as a fallback too.

#### Option E: Start a new agent session, and tell it the state and the story

- Good: depends on nothing outside the saved game. No expiry, no foreign format,
  no credential.
- Good: state, story and memory are the same moment by construction.
- Good: a smaller context than the old session's, so the first turn of the
  evening is cheaper.
- Bad: what the dungeon master thought but neither told nor wrote down is lost.
- Bad: the story grows with the campaign, and at some length has to be
  summarised.

## Decision

We choose **Option B** and **Option E**: a snapshot after every turn, and a new
agent session that is told what the snapshot holds. The transcript is never used
across a restart. Within a running session, turns resume the agent session as
they do today.

**1. One file per game, replaced after every turn.** It is written when a turn
has finished, a failed one included, and when the party is entered or changed.
The new file is written beside the old one and then takes its place in one step,
so a crash leaves the old one intact. A turn cut off by a crash is not in the
saved game; the group declares the action again. When saving fails, the table is
told and the game goes on.

**2. What it holds.**

- a format version, the game's id, and when it was started and last played
- which adventure and location are played, by id
- the session's state
- the story: the table's events that tell it, in order, with the pieces of
  narration between two other events joined into one. The party and the encounter
  are not in the story, because the state has them

It names content of the adventure by id and does not copy it: an opponent is
saved with its monster's id and its own hit points, not with its stat block. A
correction in the package therefore reaches a running game.

It does not hold settings. Model, language and credential mode are those of the
evening the game is resumed.

**3. Resuming starts a new session with the old game in it.** It has a new
session id, its own journal and a new dice seed. The story is put into the event
log first, so the page builds itself from the stream as it does after a reload.
The journal names the game it continues and starts by restating the state, so the
game master view, which renders from the journal alone, is right from the first
moment.

**4. The dungeon master is told the story once.** The first turn after resuming
carries the story word for word, the plan, what has been revealed, and the full
state of a running fight with the opponents' numbers. The system prompt is built
from the adventure as for a new game.

**5. The plan is the dungeon master's memory of what it has not said.** The
prompt tells it to write down there what it must still know next time: what a
person the party met really wants, a promise, a clock that is running.

**6. The format is versioned, and additions are free.** A new field gets a
default that says what it means for a game saved before it existed, and does not
change the version. A changed shape does, and comes with the code that lifts the
older version. The tests keep one saved game per version, on the example
package, and load all of them.

**7. A game that cannot be resumed says why.** That is the case when its
adventure is missing or refused, its location or a monster of its running fight
is no longer in the package, or its version is newer than the application. A
revealed path the package no longer has is dropped with a warning; the story
still has its text.

**8. Saved games live in `DM_SAVES_DIR`**, by default
`~/.dungeon-master/saves`. They hold adventure text and hidden state, so the
journal's rules apply: never committed, never attached to an issue, and the
backend refuses a directory inside the repository.

## Consequences

What becomes easy:

- A game resumes on any day, from one file that can be copied and backed up.
- There is one path to test, without a model: save, load, compare.
- A new piece of state, such as the areas the party has entered (#84), is saved
  by being part of the state.

What becomes hard, and what we accept:

- The dungeon master loses what it kept to itself. After a pause that is no worse
  than what a human game master forgets, but it makes the plan matter more than
  it does today.
- The saved game is one more contract. It contains events of
  [the event contract](../event-contract.md), so a changed event shape there has
  to be lifted here too.
- The story is passed on whole. For one evening that is small. For a whole
  campaign it is not, and nothing here solves that.
- There is no undo. A game has one saved state, the latest.

What we are committed to:

- Whatever must survive a pause is state or story. If it is neither, it is lost,
  and that is by design.
- Nothing in the application depends on a Claude Code transcript outliving the
  process.
- The journal stays a record. No code restores anything from it.

Revisit this decision if: the dungeon master contradicts itself after a pause
although the plan was kept; the story no longer fits well into one prompt, which
iteration 003 expects to meet and answers with a summary; or the group wants to
go back to an earlier moment.

## Follow-up

- #67 implements this record.
- #128 changes the shape of `turn_started`. It should be merged before #67, so
  that the first version of the format already has the new shape.
- #84 and #131 add to the state and the story, under point 6.
- #123 decides where a character's portrait is kept, with this record as given.
- Summarising a long story belongs to iteration 003, with context growth.

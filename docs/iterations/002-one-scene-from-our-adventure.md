# 002 — One scene from our own adventure

Written as a plan before the iteration started; the result and the
learnings were added when its milestone closed.

## Goal

The group plays one scene from the maintainer's own adventure: the AI reads the
boxed text aloud, keeps the game master's secrets, voices an NPC, reveals what
the party discovers, and can lead into a fight run by the engine from 001.

## What it proves

That the boundary between engine and content from
[ADR-0003](../adr/0003-adventure-content-separation.md) holds in practice: a
package from the private repository, validated against a public schema, loaded
through the port, with hidden and revealed information kept apart by structure
rather than by the model's discretion.

## Scope so far

Epic: #36.

- #33 — the session journal, first: the encounters of 001 were played on
  plausibility, and from 002 on the journal carries adventure text, so it is
  kept like the package ([ADR-0003](../adr/0003-adventure-content-separation.md))
- #34 — the game master view
- #4 — the v1 adventure schema
- #35 — the shape of the ingest pipeline (an ADR before any pipeline code)

#33 and #34 moved here from [001](001-one-combat-encounter.md), whose goal was
playable without them. Iteration [001a](001a-the-table-screen.md) comes between
the two.

Content work for this iteration may run while 001 is still open — the
maintainer decided so on 2026-09-26, pipeline code included. The issues still
belong to 002. The risk is known: 001 is the less exciting of the two, and an
iteration that is left half-done because the next one is more interesting is
the failure this note exists to name.

Expected further issues, written when the schema and the pipeline ADR exist:
loading a package through the filesystem implementation of the port, the reveal
mechanism, the adventure's hidden information in the game master view
([ADR-0006](../adr/0006-game-master-view-and-session-journal.md)), and one scene
brought from the scan into a package — by the pipeline, corrected by hand where
it falls short.

## Out of scope

- More than one scene, and moving between scenes.
- Persistence across a restart.
- Images and maps on the table's screen. Assets may be in the package; showing
  them waits.
- A fully automatic pipeline. A scene that needed hand correction still counts.

## Result

Milestone: [002 One scene from our own adventure](https://github.com/nicoschmidt/dnd-ai-dungeon-master/milestone/3),
and of the same title in nicoschmidt/dnd-ai-dungeon-master-content (milestone 2).

What the goal names is built. The goal itself is not yet shown at the
table: the maintainer played the arrival and the first areas of the scene
once with the real model, alone, in the review of #116 (the comment on
pull request #121). The group has not played it, and starting a scene still
takes a configured path and a terminal, which an explanation would have to
cover. The maintainer closes the iteration here; a game that starts by
itself is the goal of 002a.

What shipped, here and in the content repository:

- **The boundary.** The v1 adventure schema and `validate-adventure` (#4),
  loading a package through the filesystem implementation of the port
  (#86), and the content repository as the project's private member (#88),
  whose CI validates every package against the engine's `main`
  (nicoschmidt/dnd-ai-dungeon-master-content#3). The schema grew to 1.3 as
  the first real scene needed it: opponents counted per character (#95), an
  area in several map regions (#96), encounters when the party leaves
  (#97), and where a way leaves its area (in #116, from the play).
- **The ingest.** The shape of the pipeline, [ADR-0008](../adr/0008-ingest-pipeline.md)
  (#35), the procedure and the transcription convention (#93), the tools
  (#94) and the content repository's layout (#106). With them, the first
  scene and what it names went from the scan into a package by hand-
  corrected steps: nicoschmidt/dnd-ai-dungeon-master-content#4, #6, #7, and
  #11 for the directions.
- **The table.** The session journal (#33), the game master view (#34),
  revealing what the party discovers by path (#89), playing a scene from a
  package (#116), fights against several opponents (#114) started from the
  package and counted for the party (#115), and what the party has not yet
  discovered in the game master view (#119).

The play went well where the engine decides: reading aloud, secrets and
checks from the package worked. It found eight problems in what the model
was told and did. Six were fixed in #116's pull request, the directions
needed schema 1.3 and a content issue, and the several opponents of the
scene's encounters needed #114 and #115, which were moved ahead of #116's
merge. The model keeping its own tally of death saving throws is idea #122.
The record of the play does not mention an NPC, so "voices an NPC" is
untested.

The plan named four issues and expected more. Eighteen issues here and five
in the content repository were closed; besides the expected ones, the
additions came from ingesting the first scene (the schema issues, the
layout) and from the play (#114, #115, the directions). #82, the upgrade to
ai-dev-process 0.4.0, was the milestone's first issue, between iterations.

On its last day two iterations were planned before 003: 002a, a game that
starts by itself and is kept open, and 002b, pictures at the table.

## Moved on

Nothing. Idea #122 is in no milestone.

## Process learnings

Inputs: no issue labelled `process` in either repository since the
milestone was created. Twenty-three pull requests were merged for the
milestone, eighteen here and five in the content repository, none with a
review or a review comment on GitHub; the one comment is the record of the
play on #121. The maintainer's corrections in review were commits of their
own: four here (in #108, two in #121, one in #124) and one in the content
repository. Nothing moved on. Each learning marked `[generic]` is an issue
in nicoschmidt/ai-dev-process.

- [project] The first play with the real model found, in one evening,
  eight problems that no test could find, all in the prompt and the tool
  results, none in the rules core. It came late because a scene could not be
  played before #116. Nothing in `CLAUDE.md` changes: the tests keep the
  model out, and playing is part of reviewing a change to what the dungeon
  master is told, as it was in #121.
- [project] The project board was not opened during 002; asked about it,
  the maintainer did not recognise it. `CLAUDE.md` does not name it, so
  nothing changes there. The maintainer can close it on GitHub.
- [generic] A follow-up that a retro names without an issue is lost. The
  retro of 001b said the four issues carried into 002 would get their
  `Needs:` line before 002 started, and that this needed no issue because it
  changed no file. None of the four has one, and nobody noticed: the next
  issue was picked by its number. Process issue: nicoschmidt/ai-dev-process#51.
- [generic] The content repository's milestone `000 Setting up` stayed open
  for nine days after its only issue was closed, while five pull requests
  were merged there. The rule names the case; nothing points at it. Process issue: nicoschmidt/ai-dev-process#52.

What worked and stays: the content repository was named by issue number
only, and `check-no-adventure-content.sh` passed on every pull request here;
work across both repositories was merged in the order its pull requests
stated; and corrections in review as commits of their own left a record the
retro could read without a single review comment.

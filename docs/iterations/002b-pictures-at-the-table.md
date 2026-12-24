# 002b — Pictures at the table

Milestone: [002b Pictures at the table](https://github.com/nicoschmidt/dnd-ai-dungeon-master/milestone/5),
and one of the same title in nicoschmidt/dnd-ai-dungeon-master-content

## Goal

The group sees what its characters see: the handouts, maps and pictures it is
given, and the faces of its characters, its opponents and the people it meets.

## Result

All four issues here are built, in four pull requests, and the one in the content
repository, nicoschmidt/dnd-ai-dungeon-master-content#12.

- **What the party is given.** Handouts and pictures appear in the story when the
  dungeon master shows them, open large, and can be opened again (#131).
- **Faces.** Opponents and the people the party has met have their portraits in
  the state pane, small or large (#132). Players can give their characters one
  ([ADR-0010](../adr/0010-character-portraits.md), #123).
- **A map.** A sketch of the areas the party has been in, drawn without the dungeon
  master's own map (#84).

The maintainer played all four with the real model, alone: a picture shown at the
right moment, a person met, fought and then named, characters with portraits, and
ten areas of one location with the sketch following, also after a restart. The
single fight from the start screen, left open by 002a, was played too and opened
as it should.

Not shown, and the maintainer closes the iteration with it open:

- The group has not played it, so the done criterion, "without anyone explaining
  the tool", is untested, as it was after 002 and 002a.
- With the real model, no handout has been given to the party, only a picture, and
  no secret way has been found while the sketch was there. Tests cover both.

## Moved on

- Nothing from the milestone. The two cases not yet seen with the real model are for
  the first play of 003.

## Process learnings

Inputs: no issue labelled `process` in either repository since the milestone was
created, no review or review comment on GitHub, and one comment on an issue that
changed its criteria (#132). The corrections in review were three commits of their
own, all in #147. What was played with the real model is read from the session
journals on the maintainer's machine.

- [project] A criterion can be wrong, and only playing shows it. #132 wanted a
  person to appear once the party learns who they are. At the table that was too
  late: the party had met someone and saw nothing. Nothing in `CLAUDE.md` changes;
  002 and 002a learned the same.
- [project] What has to happen in a certain turn belongs in that turn's prompt, as
  002a learned. In #132 the dungeon master said a person's name and did not give it
  to the table until every turn's prompt reminded it. The sketch had such a reminder
  from the start, and the areas were recorded in its first play. This is about the
  code, not the process.
- [project] After a rebuild, a page that is still open runs the old client, and a
  finished feature looks broken (#146). Instructions for a test now say to build,
  restart and reload. Nothing in `CLAUDE.md` changes.
- [generic] Two of the four pull requests, #149 and #151, were merged with the place
  for the maintainer's result empty, although the play had happened. That is
  nicoschmidt/ai-dev-process#53, which now has these two cases as well.

# 002a — A game that starts by itself and is kept

Milestone: [002a A game that starts by itself and is kept](https://github.com/nicoschmidt/dnd-ai-dungeon-master/milestone/4)

## Goal

The group opens the application, chooses a new game or a saved one, and the
dungeon master tells the story from there: no terminal, nobody has to know what
to type first, and nothing is lost when the evening ends.

## Result

All six issues are built, in six pull requests.

- **Starting.** Entering the party starts the opening (#128). A start screen
  lists the adventures, their scenes and the built-in fight, and replaces two
  environment variables and a restart (#129). It can also start a single fight
  of an adventure (#130).
- **Keeping.** [ADR-0009](../adr/0009-saved-games.md) decides how a game is
  saved and continued (#127). Every game saves itself after every turn and is
  continued from the start screen, also in the middle of a fight (#67). A moment
  can be saved under a name, and any saved game opened from a running one (#135).

The maintainer played with the real model, alone: openings, and continuing a
fight after a stop, between two turns and during an answer. The state was right
each time, and the dungeon master carried on without opening the scene again.

Three things are not shown. The maintainer closes the iteration with them open:

- The group has not played it, so the done criterion, "without anyone explaining
  the tool", is untested, as it was after 002.
- Somebody still starts the backend in a terminal. The group at the page needs
  none.
- No single fight has been started with the real model. That was a criterion of
  #130, and its pull request was merged with the place for the result empty.

Added while it ran: #135, within the hour after the milestone was planned, when the
maintainer asked in the review of ADR-0009 for games saved under a name.

## Moved on

- The single fight with the real model: to the play that #84 asks for in 002b,
  as a comment there.

## Process learnings

Inputs: no issue labelled `process` in either repository since the milestone was
created, no review or review comment on GitHub, and one comment on an issue
(#135, an amended criterion). The corrections in review were six commits of
their own: one in #136, four in #141 and one in #142.

- [project] Playing found again what no test could. In the review of #141 it
  found a turn cut off by Ctrl+C and saved as finished, a plan that was never
  written, a narration that gave away what creatures were waiting for, and the
  maintainer's claude.ai connectors in the agent's sight. Nothing in `CLAUDE.md`
  changes; 002 learned the same.
- [project] The plan was asked for in the system prompt from the start and never
  written. It was there once the prompt of the opening turn asked for it. What
  has to happen in a certain turn belongs in that turn's prompt. This is about
  the code, not the process, so `CLAUDE.md` stays as it is.
- [generic] A pull request was merged while a criterion of its issue was open:
  the text still said "to be filled in by the maintainer". Nothing pointed at it
  before or after the merge. An issue in nicoschmidt/ai-dev-process, linked from
  the pull request of this retro.

What worked and stays: an ADR before the code. The maintainer's wish for named
saves came while ADR-0009 was a draft and cost a commit there, not a rebuild of
#67.

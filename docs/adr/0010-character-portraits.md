# ADR-0010: A character's portrait is an image in a directory, and the character holds its id

- **Status:** proposed
- **Date:** 2026-12-24
- **Deciders:** Maintainer
- **Supersedes:** —
- **Superseded by:** —

## Context

Players want to see their characters as they see opponents and the people they
meet (#132): with a face. They bring the image themselves (#123). So the system
has to keep something about a character that it did not keep before, and
[ADR-0004](0004-character-state-ownership.md) asks for a record for every such
step. Three questions are open: whether a portrait belongs to the character
state, where the image is kept, and whether the party file carries it.

What is there today:

- The whole party is sent with every `party_updated`, after each change of a hit
  point. The event log keeps every one of them, and so does the journal.
- A party file is a `PartyEntry` as JSON. The group saves it from the browser and
  loads it again on another evening.
- A saved game is one JSON file. It names the adventure's content by id and does
  not copy it ([ADR-0009](0009-saved-games.md)).
- Adventure images are files beside their JSON, because base64 in JSON makes it
  unreadable ([ADR-0003](0003-adventure-content-separation.md)).

An image from a phone or an image generator has between 0.5 and 10 MB. It may
show a real person.

## Decision drivers

- A portrait is there again on the next evening, in a saved game and in a party
  file, without anyone choosing it again.
- Events, journal, saved games and party files stay small and readable.
- As little code as possible: one way to keep an image, and no special cases
  around it.
- An image a player brings stays on this computer.

## Options considered

### Option A: The image inside the character, as base64

- Good: a party file and a saved game are complete on their own, also on another
  computer.
- Bad: every change of a hit point would send, log and journal all the portraits
  again. To avoid that, the character has to be split into a part that travels
  and one that does not.
- Bad: party files and saved games grow from kilobytes to megabytes, once per
  save. Scaling the images down first helps, and is more code.

### Option B: One directory of images, and the character holds the id

An uploaded image is stored once, under an id made from its content. The
character, the party file, the saved game and the events carry only the id.

- Good: everything that carries a character stays as it is, with one short field
  more.
- Good: the same image twice is one file, and an id never changes its meaning. So
  a saved game shows the portrait it was saved with, also after the character got
  a new one.
- Bad: a party file or a saved game taken to another computer has no portraits
  there, unless the directory is copied too.
- Bad: images nobody uses any more stay in the directory.

### Option C: The image with each saved game, in a directory per game

- Good: a game can be copied as a whole.
- Bad: a saved game is no longer one file, which ADR-0009 decided.
- Bad: the party file, which exists without any game, still has no answer.

## Decision

We choose **Option B**. It is the only one that leaves the events, the saved
games and the party file as they are, and what it costs matters only on a second
computer.

**1. A portrait belongs to the character, as an id.** By ADR-0004's rule, a
portrait would stay on paper: nothing is computed with it. But that rule settles
which of two places holds a value, and a sheet of paper cannot show a face on the
screen. So this is a crossing of its own kind: the field is for display only. No
rule reads it, and the dungeon master is not told of it. It is no precedent for
other fields.

**2. The images live in `DM_PORTRAITS_DIR`**, by default
`~/.dungeon-master/portraits`. The backend refuses a directory inside the
repository, as it does for the journal and the saved games. The id is a hash of
the image's content, and the file is named after it.

**3. Uploading comes before entering the party.** The party form sends an image
as soon as it is chosen and gets its id. The party is then entered with the ids,
as JSON like today. An image may be a PNG, a JPEG or a WebP of up to 10 MB. The
backend decides that by the content, not by the name. An SVG is refused, because
it can contain a script.

**4. The party file carries the id, not the image.** Loaded on the same computer,
it brings the portraits back. Where the image is missing, the initials stand in
its place, and nothing is refused. A party file without the field loads as
before.

**5. The saved game carries the id as part of the character.** A game saved
before this has none, which is ADR-0009's rule for a new field.

**6. Nothing is deleted by the application.** A saved game or a party file
somewhere may still need the image, and the backend cannot know.

## Consequences

What becomes easy:

- The state pane, the turn order and the narration show a portrait with what they
  already receive.
- A generated portrait (#134) would only need to be put into the same directory.
- An image is in no event, journal or prompt, so it does not leave this computer
  except to the browsers at the table.

What becomes hard, and what we accept:

- To move to another computer, the group copies the directory along with the
  saved games.
- The directory grows. At a few megabytes per character that takes years to
  matter, and it can be tidied by hand.
- A portrait is changed where the party is changed, so not after the first fight
  of a game has begun.
- HEIC, the format of iPhone photos, is refused, because most browsers do not
  show it.

What we are committed to:

- The id is made from the content. An image is never changed in place.
- Whatever shows a character copes with a missing image.

Revisit this decision if: the group regularly plays on more than one computer; or
a second kind of file that players bring appears, such as a character sheet
(#19).

## Follow-up

- #123 implements this.

# Architecture Decision Records

Each file records one architecturally significant decision: its context, the
options considered, the choice made, and the consequences accepted with it.

## Rules

- ADRs are numbered sequentially and never renumbered.
- An accepted ADR is immutable. To change a decision, write a new ADR and
  mark the old one `superseded by ADR-XXXX`.
- Statuses: `proposed`, `accepted`, `rejected`, `superseded by ADR-XXXX`.
- Write the ADR before the code that implements the decision.
- Copy `0000-template.md` to start a new one.

## Index

| # | Title | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | accepted |
| [0002](0002-application-form-factor.md) | Application form factor | accepted |
| [0003](0003-adventure-content-separation.md) | Adventure content separation | accepted |
| [0004](0004-character-state-ownership.md) | Character state ownership | accepted |
| [0005](0005-concrete-web-stack.md) | Concrete web stack | accepted |
| [0006](0006-game-master-view-and-session-journal.md) | A separate game master view, fed by a session journal | accepted |
| [0007](0007-model-credentials.md) | The agent runs on the maintainer's subscription or on an API key, switchable | accepted |
| [0008](0008-ingest-pipeline.md) | A model transcribes the pages, a model structures the transcription, a human corrects both | accepted |
| [0009](0009-saved-games.md) | Games are saved as snapshots, and the dungeon master resumes from the snapshot alone | accepted |
| [0010](0010-character-portraits.md) | A character's portrait is an image in a directory, and the character holds its id | accepted |
| [0011](0011-places-and-quest-of-a-game.md) | The state says where the party is and how its quest stands, and only tools change it | accepted |
| [0012](0012-several-quests-in-one-game.md) | A game can play the whole adventure, and its prompt stops growing with the first follow-up quest | accepted |

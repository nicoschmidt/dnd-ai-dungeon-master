"""The backend's configuration: environment variables prefixed `DM_`, or `.env`.

`.env` sits in the repository root and is never committed (`.gitignore`);
`.env.example` names every variable without a value. Credentials are typed as
`SecretStr`, so they never appear in a repr, a log line or an error message
by accident (ADR-0007).
"""

from pathlib import Path
from typing import Literal

from pydantic import DirectoryPath, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

CredentialMode = Literal["subscription", "api_key"]
Language = Literal["de", "en"]


class Settings(BaseSettings):
    # Empty values mean "the default", so a copied .env.example works unchanged.
    model_config = SettingsConfigDict(
        env_prefix="DM_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    credential_mode: CredentialMode = Field(
        default="subscription",
        description="What pays for the model: the maintainer's own Claude login, or an API key.",
    )
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        description=(
            "A Claude Console API key, used only in api_key mode. Its own variable, so an "
            "ANTHROPIC_API_KEY exported for some other project never counts by accident."
        ),
    )
    model: str = "claude-opus-5"
    language: Language = Field(
        default="de",
        description=(
            "What the table reads: the narration and every string of the client. Fixed "
            "for the session; a different language is a restart."
        ),
    )
    dungeon_master: Literal["agent", "stand_in"] = Field(
        default="agent",
        description="`stand_in` answers without a model: for development without credentials.",
    )
    adventures_dir: DirectoryPath | None = Field(
        default=None,
        description=(
            "The directory the adventure packages are in, outside the repository (ADR-0003). "
            "The start screen lists them, beside the built-in fight."
        ),
    )
    client_dist: Path = Path("client") / "dist"
    agent_dir: Path = Field(
        default=Path.home() / ".dungeon-master" / "agent",
        description=(
            "The agent's working directory, outside the repository. Claude Code keeps the "
            "session transcripts it resumes from under a key derived from it."
        ),
    )
    game_master_view: bool = Field(
        default=True,
        description=(
            "Whether the game master's stream runs. Off, `/gm` says so and nothing hidden "
            "leaves the backend (ADR-0006)."
        ),
    )
    journal_dir: Path = Field(
        default=Path.home() / ".dungeon-master" / "journal",
        description=(
            "Where each session's journal is written, one file per session. Outside the "
            "repository: the journal holds adventure text, and the backend refuses to start "
            "with a directory inside the repository's working tree (ADR-0006)."
        ),
    )
    saves_dir: Path = Field(
        default=Path.home() / ".dungeon-master" / "saves",
        description=(
            "Where the saved games are. Outside the repository, like the journal and for the "
            "same reason: they hold adventure text (ADR-0009)."
        ),
    )
    portraits_dir: Path = Field(
        default=Path.home() / ".dungeon-master" / "portraits",
        description=(
            "Where the characters' portraits are, one image each. Outside the repository: "
            "they are the players' own (ADR-0010)."
        ),
    )

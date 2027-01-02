"""The arguments of every tool the dungeon master may call.

Their meaning is docs/domain/combat.md's; the descriptions here are what the
model reads, so they say what to pass rather than how the code works.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..rules.damage import DamageType
from ..rules.dice import Mode
from ..rules.encounter import Outcome
from ..rules.saving_throws import Ability
from ..session.party import Condition
from ..session.state import QuestState

OPPONENT = "opponent"
OPPONENT_DESCRIPTION = (
    f"The opponent's id, as start_encounter returned it. {OPPONENT!r} names the only "
    "opponent, and is refused while there are several."
)
TARGET_DESCRIPTION = (
    f"A character's id, or an opponent's id. {OPPONENT!r} names the only opponent, and is "
    "refused while there are several."
)


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpponentsOfAKind(Arguments):
    monster: str = Field(description="The monster's id in the adventure.")
    count: int = Field(default=1, ge=1, le=30, description="How many of it there are.")
    seen_as: str | None = Field(
        default=None,
        description="Only for one in disguise: the id of the monster it looks like. The "
        "players' screen shows it as that until opponent_shows_itself.",
    )


class StartEncounter(Arguments):
    """Either an encounter of the adventure, by its path, or the opponents themselves."""

    encounter: str | None = Field(
        default=None,
        description="The full path of an encounter in the adventure: old-mill/a3/rats. "
        "The code works out its opponents for the party.",
    )
    opponents: list[OpponentsOfAKind] | None = Field(
        default=None,
        min_length=1,
        description="For a fight the adventure does not name: each monster once, with how "
        "many of it. Several of one monster are numbered: mill-rat-1, mill-rat-2.",
    )

    @model_validator(mode="after")
    def _one_of_them(self) -> Self:
        if (self.encounter is None) == (self.opponents is None):
            raise ValueError("give either encounter or opponents")
        return self


class RecordInitiative(Arguments):
    character_id: str
    total: int = Field(description="The initiative total the player reported.")
    dexterity_modifier: int = Field(
        description="The Dexterity modifier the player added. Decides a tie with the opponent."
    )


class ResolvePlayerAttack(Arguments):
    character_id: str = Field(description="The attacking character.")
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent attacked. " + OPPONENT_DESCRIPTION
    )
    total: int = Field(description="The attack total the player reported.")
    natural_roll: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="The d20 as it fell, when the player reported a natural 1 or 20.",
    )


class OpponentSavingThrow(Arguments):
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent who saves. " + OPPONENT_DESCRIPTION
    )
    ability: Ability
    dc: int = Field(ge=1, description="The spell save DC the player named, or the DC of the effect.")
    mode: Mode = "normal"


class OpponentAttack(Arguments):
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent who attacks. " + OPPONENT_DESCRIPTION
    )
    attack: str = Field(description="The name of one of the opponent's declared attacks.")
    target_id: str = Field(description="The character the opponent attacks.")
    mode: Mode = "normal"


class ApplyDamage(Arguments):
    target: str = Field(description=TARGET_DESCRIPTION)
    amount: int = Field(ge=0, description="The damage total the player reported.")
    damage_type: DamageType
    halved_on_save: bool = Field(
        default=False,
        description="True when the target saved against an effect that deals half damage. "
        "Pass the full amount; the code halves it.",
    )
    critical: bool = Field(default=False, description="True when the damage came from a critical hit.")


class EffectTarget(Arguments):
    target: str = Field(description=TARGET_DESCRIPTION)
    takes: Literal["all", "half", "nothing"] = Field(
        description="What the effect does to this target, after its saving throw if there is "
        "one: all of the damage, half of it, or nothing. The code halves."
    )


class EffectDamage(Arguments):
    source: str = Field(
        min_length=1, description="What the damage comes from, such as: falling millstone."
    )
    dice: str = Field(
        description="The dice as the text gives them, in English notation: 4d8 or 2d6+3. Never "
        "the average printed beside them."
    )
    damage_type: DamageType
    targets: list[EffectTarget] = Field(
        min_length=1, description="Everyone the effect reaches, each once. One roll for all."
    )


class Heal(Arguments):
    character_id: str
    amount: int = Field(ge=0, description="The healing the player reported.")


class SetTemporaryHitPoints(Arguments):
    character_id: str
    amount: int = Field(ge=0)


class AddCondition(Arguments):
    target: str = Field(description=TARGET_DESCRIPTION)
    condition: Condition


class RemoveCondition(Arguments):
    target: str = Field(description=TARGET_DESCRIPTION)
    condition: Condition


class EndTurn(Arguments):
    pass


class OpponentLeaves(Arguments):
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent who leaves. " + OPPONENT_DESCRIPTION
    )


class OpponentShowsItself(Arguments):
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent in disguise. " + OPPONENT_DESCRIPTION
    )


class OpponentSplits(Arguments):
    opponent_id: str = Field(
        default=OPPONENT, description="The opponent that splits. " + OPPONENT_DESCRIPTION
    )


class EndEncounter(Arguments):
    outcome: Outcome


class Reveal(Arguments):
    path: str = Field(
        description="The full path of a secret or a read-aloud block, as the adventure "
        "names it: old-mill/a3/trapdoor, or old-mill/a3/enter. Or the id of a handout or "
        "a picture you can show: notice-old-mill."
    )


class IntroducePerson(Arguments):
    person_id: str = Field(description="The person's id, as the adventure names it: miller-tobin.")
    known_as: str | None = Field(
        default=None,
        description="Only while the party does not know their name: what it would call them by "
        "sight, in the table's language and without an article, such as: Thin man.",
    )


class Travel(Arguments):
    location_id: str = Field(description="The id of the place the party sets out for: old-mill.")


class UpdateQuest(Arguments):
    quest_id: str = Field(description="The quest's id, as the adventure names it: old-mill-lights.")
    state: QuestState = Field(
        description="accepted, when the party takes the quest on. completed, when its objective "
        "is met and its reward is settled."
    )


class EnterArea(Arguments):
    path: str = Field(description="The area's path, as the adventure names it: old-mill/a3.")


class RollOnTable(Arguments):
    table_id: str = Field(description="The table's id, as the adventure names it: mill-rumours.")


class UpdatePlan(Arguments):
    plan: str = Field(
        min_length=1,
        description="What you intend next, what you are holding back, and what you "
        "expect the party to do. Replaces the previous plan.",
    )

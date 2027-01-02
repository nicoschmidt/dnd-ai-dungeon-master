"""The v1 adventure package, as models: the source of its JSON Schema.

`docs/adventure-package.md` specifies the format; these models are its binding
form. `python -m dungeon_master.adventure.schema` turns them into the files
under `schemas/adventure/v1/`. What JSON Schema cannot express — references,
file names, table coverage — is checked in `package.py`.

Two rules shape every model here:

- **Text first, structure where code computes.** A field is structured only
  where the engine reads it. Everything the dungeon master only reads is
  `Prose`: a list of Markdown paragraphs.
- **Visibility is carried by the field.** Only a `ReadAloud` block's text and
  a handout's text may reach the table; both are marked `x-visibility:
  players` in the schema. Every other prose field is for the dungeon master.

A stat block keeps the book's values. `Monster` derives ability modifiers and
unprinted saving throws from them, so the rules core reads what it always did.

`EncounterSetup` is iteration 001's built-in fight and not part of the
package: a package's encounters live in the location where they happen.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from ..rules.attacks import AttackProfile, DamagePart
from ..rules.damage import DamageType, Defences
from ..rules.encounter import Size
from ..rules.saving_throws import Ability

SCHEMA_VERSION = "1.6"

ID_PATTERN = r"^[a-z0-9][a-z0-9-]*$"
REFERENCE_PATTERN = r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$"
DICE_PATTERN = r"^[1-9][0-9]*d[1-9][0-9]*([+-][0-9]+)?$"

Id = Annotated[str, Field(pattern=ID_PATTERN)]
Reference = Annotated[
    str,
    Field(
        pattern=REFERENCE_PATTERN,
        description="An entity id, or a path to something nested in one: old-mill/a3/trapdoor.",
    ),
]
DiceExpression = Annotated[
    str, Field(pattern=DICE_PATTERN, description="English dice notation: 2d6+1.")
]
Paragraph = Annotated[str, Field(min_length=1, description="One Markdown paragraph.")]
Prose = tuple[Paragraph, ...]
Name = Annotated[str, Field(min_length=1)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Metres = Annotated[float, Field(ge=0)]

# What the table may see. The marker lands in the generated schema, so the
# ingest pipeline and the content repository can read it too.
_PLAYERS = {"x-visibility": "players"}

Skill = Literal[
    "acrobatics",
    "animal-handling",
    "arcana",
    "athletics",
    "deception",
    "history",
    "insight",
    "intimidation",
    "investigation",
    "medicine",
    "nature",
    "perception",
    "performance",
    "persuasion",
    "religion",
    "sleight-of-hand",
    "stealth",
    "survival",
]

Condition = Literal[
    "blinded",
    "charmed",
    "deafened",
    "exhaustion",
    "frightened",
    "grappled",
    "incapacitated",
    "invisible",
    "paralyzed",
    "petrified",
    "poisoned",
    "prone",
    "restrained",
    "stunned",
    "unconscious",
]

ABILITIES: tuple[Ability, ...] = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)


class _Content(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# Shared building blocks.


class ReadAloud(_Content):
    """A boxed text the dungeon master reads aloud. Its text reaches the table."""

    id: Id
    when: Prose = Field(default=(), description="When to read it. For the dungeon master.")
    text: Prose = Field(min_length=1, json_schema_extra=_PLAYERS)


class Check(_Content):
    """An ability check, a skill check (with `skill`) or a saving throw (with `save`)."""

    ability: Ability
    skill: Skill | None = None
    save: bool = False
    dc: int = Field(ge=1)


class Source(_Content):
    """Where in the source this came from. Never shown at the table."""

    pages: tuple[Annotated[int, Field(ge=1)], ...] = Field(min_length=1)


class Point(_Content):
    """A point on an image, in fractions of its width and height."""

    map: Id = Field(description="The asset id of the image.")
    x: Fraction
    y: Fraction


class Region(Point):
    """A box on an image: its top-left corner, width and height, in fractions."""

    w: Fraction
    h: Fraction


def _as_list(value: object) -> object:
    """Read a 1.0 or 1.1 region, one box or null, as a list."""
    if value is None:
        return ()
    if isinstance(value, dict):
        return (value,)
    return value


Regions = Annotated[
    tuple[Region, ...],
    BeforeValidator(_as_list, json_schema_input_type=list[Region] | Region | None),
]


class Levels(_Content):
    min: int = Field(ge=1, le=20)
    max: int = Field(ge=1, le=20)
    notes: Prose = ()


class Feature(_Content):
    """Something about a place that matters for play: a hazard, a mechanism."""

    name: Name
    gm_notes: Prose = ()
    checks: tuple[Check, ...] = ()


class PerCharacter(_Content):
    """A number of opponents that grows with the party, as a book states it.

    per_character opponents for each character, plus plus, at most max: "one per
    character plus one, at most five" is 1, 1 and 5. Since schema 1.1.
    """

    per_character: int = Field(default=1, ge=1, description="Opponents for each character.")
    plus: int = Field(default=0, ge=0, description="Opponents added to that.")
    max: int | None = Field(default=None, ge=1, description="The most there are, however large the party.")


def _require_party_size(party_size: int) -> None:
    if party_size < 1:
        raise ValueError(f"a party has at least one character, not {party_size}")


class Opponent(_Content):
    monster: Id
    count: Annotated[int, Field(ge=1)] | DiceExpression | PerCharacter = Field(
        default=1,
        description=(
            "A number, a dice expression rolled when the encounter starts, "
            "or a number per character (since 1.1)."
        ),
    )
    seen_as: Id | None = Field(
        default=None,
        description="The monster it looks like until it shows itself, for one in disguise "
        "(since 1.4).",
    )

    def count_for(self, party_size: int) -> int | str:
        """How many of this opponent there are for a party of that size.

        A fixed count is itself, and a per-character count is worked out. A dice
        count stays a dice expression: it is rolled where the encounter starts.
        """
        _require_party_size(party_size)
        count = self.count
        if not isinstance(count, PerCharacter):
            return count
        number = count.per_character * party_size + count.plus
        return number if count.max is None else min(number, count.max)


class PartySize(_Content):
    min: int | None = Field(default=None, ge=1)
    max: int | None = Field(default=None, ge=1)

    def matches(self, party_size: int) -> bool:
        return (self.min is None or party_size >= self.min) and (
            self.max is None or party_size <= self.max
        )


class Scaling(_Content):
    """Replaces the encounter's opponents when the party's size matches."""

    party_size: PartySize
    opponents: tuple[Opponent, ...] = Field(min_length=1)


class Encounter(_Content):
    """A named unit the agent starts through a tool. When it happens is the DM's judgement."""

    id: Id
    trigger: Prose = ()
    opponents: tuple[Opponent, ...] = Field(min_length=1)
    scaling: tuple[Scaling, ...] = Field(
        default=(), description="The first entry whose party_size matches replaces opponents."
    )
    gm_notes: Prose = ()

    def opponents_for(self, party_size: int) -> tuple[Opponent, ...]:
        """The opponents for a party of that size: the first matching scaling entry's, or the default.

        Their counts are still to be worked out for the same party, with
        ``Opponent.count_for``: scaling picks the list, a per-character count in
        it then counts the characters.
        """
        _require_party_size(party_size)
        for scaling in self.scaling:
            if scaling.party_size.matches(party_size):
                return scaling.opponents
        return self.opponents


class Treasure(_Content):
    text: Prose = ()
    items: tuple[Id, ...] = ()


# The manifest.


class Manifest(_Content):
    """adventure.json: what the adventure is, and where it starts."""

    schema_version: str = Field(
        pattern=r"^[0-9]+\.[0-9]+$",
        description="MAJOR.MINOR. The loader refuses another major and any minor above its own.",
    )
    id: Id
    title: Name
    language: str = Field(pattern=r"^[a-z]{2}$", description="ISO 639-1, the book's language.")
    levels: Levels
    start: Id = Field(description="The location the adventure starts in.")
    cover: Id | None = None
    map_legend: Id | None = None
    overview_maps: tuple[Id, ...] = ()
    background: Prose = ()
    synopsis: Prose = ()
    introduction: tuple[ReadAloud, ...] = ()
    ending: Prose = ()


# Locations and their areas.


class Arrival(_Content):
    read_aloud: tuple[ReadAloud, ...] = ()
    gm_notes: Prose = ()


class Travel(_Content):
    """The way to this location."""

    gm_notes: Prose = ()
    encounters: tuple[Encounter, ...] = ()


class Exit(_Content):
    """A way to another location."""

    to: Reference = Field(description="A location, or an area of one.")
    direction: str | None = None
    gm_notes: Prose = ()


class Connection(_Content):
    """A way to another area of the same location."""

    to: Reference = Field(description="An area of this location; the location may be dropped.")
    via: str | None = Field(default=None, description="A door, a trapdoor, a ladder.")
    direction: str | None = Field(
        default=None,
        description="Where the way leaves the area, as the party sees it: north, the west end.",
    )
    secret: Reference | None = Field(
        default=None,
        description="The secret the party must discover first. A bare id is in this area.",
    )


class Secret(_Content):
    """Something the party does not know until it is discovered."""

    id: Id
    gm_notes: Prose = ()
    check: Check | None = None
    on_discovery: tuple[ReadAloud, ...] = ()


class Area(_Content):
    """A room, a building, a clearing: one numbered place of a location."""

    id: Id
    label: str | None = Field(default=None, description="As the map prints it: A3.")
    name: Name
    source: Source | None = None
    region: Regions = Field(
        default=(),
        description=(
            "The boxes the area occupies, one for each place a map shows it, on one map "
            "or on several. Boxes that touch are one place, such as an L-shaped room. "
            "A list since 1.2; 1.0 and 1.1 write one box as an object."
        ),
    )
    connections: tuple[Connection, ...] = ()
    read_aloud: tuple[ReadAloud, ...] = ()
    gm_notes: Prose = ()
    features: tuple[Feature, ...] = ()
    secrets: tuple[Secret, ...] = ()
    npcs: tuple[Id, ...] = ()
    encounters: tuple[Encounter, ...] = ()
    treasure: tuple[Treasure, ...] = ()


class Location(_Content):
    """A settlement, a site, a stretch of wilderness or a dungeon, with its areas."""

    id: Id
    name: Name
    kind: Literal["settlement", "site", "wilderness", "dungeon"] = Field(
        description="Informs; no code branches on it."
    )
    levels: Levels | None = None
    source: Source | None = None
    map_position: Point | None = None
    overview: Prose = ()
    features: tuple[Feature, ...] = ()
    tables: tuple[Id, ...] = Field(
        default=(), description="The tables that are rolled on here (since 1.4)."
    )
    travel: Travel | None = None
    arrival: Arrival | None = None
    exits: tuple[Exit, ...] = ()
    maps: tuple[Id, ...] = ()
    areas: tuple[Area, ...] = ()
    leaving: Prose = ()
    leaving_encounters: tuple[Encounter, ...] = Field(
        default=(),
        description="Encounters that happen when the party leaves the location (since 1.2).",
    )


# Quests and handouts.


class NpcGiver(_Content):
    npc: Id


class AreaGiver(_Content):
    area: Reference = Field(description="<location>/<area>, such as a notice board.")


class InitiallyAvailable(_Content):
    initial: Literal[True]


class AvailableAfter(_Content):
    after: tuple[Id, ...] = Field(
        min_length=1, description="Available once all are completed, or `at_least` of them."
    )
    at_least: int | None = Field(
        default=None,
        description="How many of the quests in `after` have to be completed, from 1 to all of "
        "them (since 1.6). Without it, all.",
    )


class Quest(_Content):
    """A goal with a giver and a reward. It may point at several locations."""

    id: Id
    name: Name
    source: Source | None = None
    giver: NpcGiver | AreaGiver | None = None
    availability: InitiallyAvailable | AvailableAfter
    targets: tuple[Reference, ...] = Field(default=(), description="Locations, or areas of them.")
    handout: Id | None = None
    objective: Prose = ()
    reward: Prose = ()
    gm_notes: Prose = ()


class Handout(_Content):
    """Text the players may read once it is revealed. Its text reaches the table."""

    id: Id
    name: Name
    source: Source | None = None
    text: Prose = Field(min_length=1, json_schema_extra=_PLAYERS)
    asset: Id | None = None


# People and creatures.


class Npc(_Content):
    """A persona. Its combat values, if it fights, are a stat block in monsters/."""

    id: Id
    name: Name
    role: str | None = None
    source: Source | None = None
    home: Reference | None = Field(default=None, description="A location, or an area of one.")
    appearance: Prose = ()
    roleplaying: Prose = ()
    knows: Prose = ()
    stat_block: Id | None = None
    portrait: Id | None = None


class Speed(_Content):
    walk: Metres = 0
    burrow: Metres | None = None
    climb: Metres | None = None
    fly: Metres | None = None
    swim: Metres | None = None
    hover: bool = False


class AbilityScores(_Content):
    strength: int = Field(ge=1, le=30)
    dexterity: int = Field(ge=1, le=30)
    constitution: int = Field(ge=1, le=30)
    intelligence: int = Field(ge=1, le=30)
    wisdom: int = Field(ge=1, le=30)
    charisma: int = Field(ge=1, le=30)


class Senses(_Content):
    blindsight_m: Metres | None = None
    darkvision_m: Metres | None = None
    tremorsense_m: Metres | None = None
    truesight_m: Metres | None = None
    passive_perception: int


class Challenge(_Content):
    rating: str = Field(pattern=r"^(0|1/8|1/4|1/2|[1-9]|[12][0-9]|30)$")
    xp: int = Field(ge=0)


class Range(_Content):
    normal: Metres
    long: Metres | None = None


class FurtherDamage(_Content):
    """Damage a hit deals beside its first: the 1d6 fire in "5 piercing plus 3 (1d6) fire"."""

    damage_dice: int = Field(ge=1, description="How many damage dice: the 1 in 1d6.")
    damage_die: Literal[4, 6, 8, 10, 12, 20] = Field(description="Their sides: the 6 in 1d6.")
    damage_modifier: int = Field(default=0, description="Only where the stat block prints one.")
    damage_type: DamageType


class Attack(_Content):
    """What the rules core needs to resolve an action as an attack."""

    attack_bonus: int
    reach_m: Metres | None = None
    range_m: Range | None = None
    damage_dice: int = Field(ge=1, description="How many damage dice: the 2 in 2d8 + 4.")
    damage_die: Literal[4, 6, 8, 10, 12, 20] = Field(description="Their sides: the 8 in 2d8 + 4.")
    damage_modifier: int = Field(description="The 4 in 2d8 + 4.")
    damage_type: DamageType
    further_damage: tuple[FurtherDamage, ...] = Field(
        default=(),
        description="What the same hit deals beside it, one entry per type (since 1.5).",
    )


class Trait(_Content):
    name: Name
    text: Prose = Field(min_length=1)


class Action(Trait):
    """An action as the stat block prints it, with `attack` where code can resolve it."""

    attack: Attack | None = None


class Monster(_Content):
    """A stat block as the book prints it. Modifiers and unprinted saves are derived."""

    id: Id
    name: Name
    source: Source | None = None
    size: Size
    type: Name = Field(description="As printed: beast, humanoid (goblinoid).")
    alignment: Name
    armour_class: int = Field(ge=0)
    armour_note: str | None = Field(default=None, description="natural armour, chain mail")
    hit_points: int = Field(ge=1, description="The stat block's fixed value, not rolled.")
    hit_dice: DiceExpression | None = None
    speed_m: Speed
    ability_scores: AbilityScores
    saving_throws: dict[Ability, int] = Field(
        default_factory=dict, description="Only the bonuses the stat block prints."
    )
    skills: dict[Skill, int] = Field(
        default_factory=dict, description="Only the bonuses the stat block prints."
    )
    resistances: tuple[DamageType, ...] = ()
    vulnerabilities: tuple[DamageType, ...] = ()
    immunities: tuple[DamageType, ...] = ()
    condition_immunities: tuple[Condition, ...] = ()
    senses: Senses
    languages: tuple[Name, ...] = ()
    challenge: Challenge
    traits: tuple[Trait, ...] = ()
    attacks_per_turn: int = Field(default=1, ge=1)
    actions: tuple[Action, ...] = ()
    reactions: tuple[Trait, ...] = ()
    description: Prose = ()
    portrait: Id | None = None

    def ability_modifier(self, ability: Ability) -> int:
        return (getattr(self.ability_scores, ability) - 10) // 2

    def saving_throw(self, ability: Ability) -> int:
        """The printed bonus where the stat block has one, the ability modifier otherwise."""
        return self.saving_throws.get(ability, self.ability_modifier(ability))

    @property
    def dexterity_modifier(self) -> int:
        """For initiative, and a tie in it."""
        return self.ability_modifier("dexterity")

    @property
    def attacks(self) -> tuple[Action, ...]:
        """The actions the rules core can resolve as attacks."""
        return tuple(a for a in self.actions if a.attack is not None)

    def attack(self, name: str) -> AttackProfile:
        """One of the attacks, for the rules core. Fails naming the ones there are."""
        for action in self.attacks:
            if action.name.casefold() == name.casefold():
                assert action.attack is not None
                return AttackProfile(
                    name=action.name,
                    bonus=action.attack.attack_bonus,
                    damage_dice=action.attack.damage_dice,
                    damage_sides=action.attack.damage_die,
                    damage_modifier=action.attack.damage_modifier,
                    damage_type=action.attack.damage_type,
                    further_damage=tuple(
                        DamagePart(
                            dice=part.damage_dice,
                            sides=part.damage_die,
                            modifier=part.damage_modifier,
                            type=part.damage_type,
                        )
                        for part in action.attack.further_damage
                    ),
                )
        known = ", ".join(a.name for a in self.attacks) or "none"
        raise KeyError(f"{self.name} has no attack {name!r}. Attacks: {known}.")

    @property
    def defences(self) -> Defences:
        return Defences(
            resistances=frozenset(self.resistances),
            vulnerabilities=frozenset(self.vulnerabilities),
            immunities=frozenset(self.immunities),
        )


# Things, tables, rules, images.


class Item(_Content):
    id: Id
    name: Name
    source: Source | None = None
    kind: Name = Field(description="weapon, armour, potion, wondrous, gear ...")
    rarity: Literal["common", "uncommon", "rare", "very-rare", "legendary", "artifact"] | None = (
        None
    )
    attunement: bool = False
    description: Prose = ()


class TableRow(_Content):
    range: tuple[int, int] = Field(description="The results this row covers, both inclusive.")
    text: Prose = Field(min_length=1)
    true: bool | None = Field(default=None, description="Whether a rumour is true.")
    ref: Reference | None = None


class RandomTable(_Content):
    """A random table. The code rolls it; its rows cover every result of the die once."""

    id: Id
    name: Name
    source: Source | None = None
    dice: DiceExpression
    each_row_once: bool = Field(
        default=False,
        description="Whether a row comes up only once in a game, as a rumour does (since 1.4).",
    )
    rows: tuple[TableRow, ...] = Field(min_length=1)
    gm_notes: Prose = ()


class Rule(_Content):
    """A rule particular to this adventure. Prose in v1."""

    id: Id
    name: Name
    source: Source | None = None
    gm_notes: Prose = Field(min_length=1)
    tables: tuple[Id, ...] = ()
    monsters: tuple[Id, ...] = ()


AssetKind = Literal["map", "portrait", "illustration", "handout", "legend", "cover"]


class AssetEntry(_Content):
    """The sidecar of an image: what it shows and who may see it."""

    id: Id
    file: str = Field(
        pattern=r"^[a-z0-9][a-z0-9-]*\.[a-z0-9]+$", description="The image beside this entry."
    )
    kind: AssetKind
    visibility: Literal["players", "gm"] = Field(
        description="A players asset reaches the table once revealed; a gm asset never does."
    )
    caption: str | None = None
    shows: Reference | None = None
    scale: str | None = None


# Iteration 001's built-in fight.


class EncounterSetup(_Content):
    """The fight before it starts: who the opponent is, and where and why it happens."""

    id: str = Field(pattern=ID_PATTERN)
    opponent_id: str = Field(pattern=ID_PATTERN)
    premise: str = Field(
        min_length=1,
        description="Two or three sentences the dungeon master narrates from. Never read aloud verbatim.",
    )

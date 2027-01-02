"""The adventure as the dungeon master reads it: its places, people and quests, in words.

The system prompt is made of these (`orchestration.prompt`), and so is what a tool returns of
a place or a quest that has come into the game since. Never a stat block: those come with
a fight.
"""

from collections.abc import Sequence

from .models import (
    Check,
    Encounter,
    Handout,
    Location,
    Npc,
    NpcGiver,
    Opponent,
    Quest,
    ReadAloud,
)
from .paths import secret_path
from .repository import AdventureRepository
from .showing import showable


def describe_quest(
    adventure: AdventureRepository, quest: Quest, places: Sequence[Location]
) -> str:
    """The quest: who gives it, its handout, objective, reward and notes.

    Whoever gives it is described here only if no area of the `places` has them: a package may
    give an NPC a location as home, without an area.
    """
    lines = []
    if isinstance(quest.giver, NpcGiver):
        giver = adventure.npc(quest.giver.npc)
        lines.append(f"Given by: {giver.name} (id {giver.id}), at {giver.home}.")
        if giver.id not in [id for place in places for area in place.areas for id in area.npcs]:
            lines += _person("About", giver)
    elif quest.giver is not None:
        lines.append(f"Given at: {quest.giver.area}.")
    if quest.handout is not None:
        handout = adventure.handout(quest.handout)
        lines.append(
            f"Handout {handout.id}, {handout.name}: «{as_text(handout.text)}» Call reveal with "
            "its id when the characters read or receive it, before you narrate what it says."
        )
    lines += paragraph("Objective", quest.objective)
    lines += paragraph("Reward", quest.reward)
    lines += paragraph("Notes", quest.gm_notes)
    return "\n".join(lines)


def describe_location(
    adventure: AdventureRepository, location: Location, *, reached: bool = False
) -> str:
    """The location and what it names, as the dungeon master reads it.

    Its overview, features, arrival, exits, what happens on leaving, and its
    areas; each area's notes, features, secrets, encounters and people, and the
    people's roles, manner and knowledge. The way there only when it is `reached`
    in the game: a scene begins after it. Never a stat block, never another
    location's content.
    """
    lines = [f"# {location.name} ({location.kind}, id {location.id})"]
    lines += paragraph("Overview", location.overview)
    lines += _features(location.features)
    if location.travel and reached:
        lines += paragraph("The way there, after travel", location.travel.gm_notes)
        for encounter in location.travel.encounters:
            told = describe_encounter(adventure, f"{location.id}/{encounter.id}", encounter)
            lines.append(f"On the way there: {told}")
    if location.arrival:
        lines.append("Arrival:")
        lines += read_aloud_blocks(f"{location.id}", location.arrival.read_aloud)
        lines += paragraph("Notes", location.arrival.gm_notes)
    for exit in location.exits:
        direction = f" ({exit.direction})" if exit.direction else ""
        lines.append(f"Exit to {exit.to}{direction}: {as_text(exit.gm_notes)}".rstrip(": "))
    lines += paragraph("When the party leaves", location.leaving)
    for encounter in location.leaving_encounters:
        told = describe_encounter(adventure, f"{location.id}/{encounter.id}", encounter)
        lines.append(f"When the party leaves: {told}")
    for area in location.areas:
        prefix = f"{location.id}/{area.id}"
        label = f"{area.label} " if area.label else ""
        lines += ["", f"## {label}{area.name} — path {prefix}"]
        for connection in area.connections:
            seen = ", ".join(filter(None, [connection.via, connection.direction]))
            hidden = (
                f", hidden until {secret_path(location.id, area.id, connection.secret)} "
                "is revealed"
                if connection.secret
                else ""
            )
            lines.append(f"Way to {connection.to}: {seen or 'a way'}{hidden}.")
        lines += read_aloud_blocks(prefix, area.read_aloud) or [
            "No read-aloud block: describe it from its notes."
        ]
        lines += paragraph("Notes", area.gm_notes)
        lines += _features(area.features)
        for secret in area.secrets:
            check = f" Found with: {_check(secret.check)}." if secret.check else ""
            lines.append(f"Secret {prefix}/{secret.id}: {as_text(secret.gm_notes)}{check}")
            lines += read_aloud_blocks(
                f"{prefix}/{secret.id}", secret.on_discovery, "  On discovery, "
            )
        for encounter in area.encounters:
            lines.append(describe_encounter(adventure, f"{prefix}/{encounter.id}", encounter))
        for npc_id in area.npcs:
            lines += _person("Person here", adventure.npc(npc_id))
        for treasure in area.treasure:
            lines += paragraph("Treasure", treasure.text)
    return "\n".join(lines)


def _person(heading: str, npc: Npc) -> list[str]:
    role = f", {npc.role}" if npc.role else ""
    return [
        f"{heading}: {npc.name}{role} (id {npc.id}).",
        *paragraph("  Appearance", npc.appearance),
        *paragraph("  Manner", npc.roleplaying),
        *paragraph("  Knows", npc.knows),
    ]


def as_text(prose: tuple[str, ...]) -> str:
    return " ".join(prose)


def paragraph(heading: str, prose: tuple[str, ...]) -> list[str]:
    return [f"{heading}: {as_text(prose)}"] if prose else []


def read_aloud_blocks(prefix: str, blocks: tuple[ReadAloud, ...], lead: str = "") -> list[str]:
    lines = []
    for block in blocks:
        when = f" (when: {as_text(block.when)})" if block.when else ""
        lines.append(f"{lead}read-aloud block {prefix}/{block.id}{when}: «{as_text(block.text)}»")
    return lines


def _features(features) -> list[str]:
    lines = []
    for feature in features:
        checks = "".join(f" Check: {_check(c)}." for c in feature.checks)
        lines.append(f"Feature, {feature.name}: {as_text(feature.gm_notes)}{checks}".rstrip(": "))
    return lines


def _check(check: Check) -> str:
    ability = check.ability.capitalize()
    if check.save:
        return f"{ability} saving throw DC {check.dc}"
    if check.skill:
        return f"{ability} ({check.skill.replace('-', ' ').title()}) check DC {check.dc}"
    return f"{ability} check DC {check.dc}"


def describe_encounter(adventure: AdventureRepository, path: str, encounter: Encounter) -> str:
    opponents = ", ".join(_opponent(adventure, o) for o in encounter.opponents)
    trigger = f" Starts when: {as_text(encounter.trigger)}" if encounter.trigger else ""
    notes = f" {as_text(encounter.gm_notes)}" if encounter.gm_notes else ""
    return f"Encounter {path}: {opponents}.{trigger}{notes}"


def _opponent(adventure: AdventureRepository, opponent: Opponent) -> str:
    count = opponent.count
    if not isinstance(count, (int, str)):
        most = f", at most {count.max}" if count.max is not None else ""
        plus = f" plus {count.plus}" if count.plus else ""
        count = f"{count.per_character} per character{plus}{most}"
    name = adventure.monster(opponent.monster).name
    look = adventure.monster(opponent.seen_as).name if opponent.seen_as else None
    disguise = f", in disguise, seen as {look} (monster id {opponent.seen_as})" if look else ""
    return f"{count} × {name} (monster id {opponent.monster}){disguise}"


def can_be_shown(
    adventure: AdventureRepository,
    places: Sequence[Location],
    quests: Sequence[Quest] | None = None,
) -> list[str]:
    """The handouts and pictures a game at `places` can show, one line each.

    In a game that plays the adventure, `quests` are the ones it has so far: the handout of
    any other quest would tell of it, and is left out.
    """
    others = set()
    if quests is not None:
        others = {q.handout for q in adventure.quests()} - {q.handout for q in quests}
    return [
        f"- {item.id}: handout, {item.name}"
        if isinstance(item, Handout)
        else f"- {item.id}: {item.kind}, {item.caption or 'without a caption'}"
        for item in showable(adventure, places)
        if not (isinstance(item, Handout) and item.id in others)
    ]


def tables_to_roll_on(adventure: AdventureRepository, places: Sequence[Location]) -> list[str]:
    """The tables of the places, without their rows, and where each can be rolled on."""
    listed = []
    for id in dict.fromkeys(id for place in places for id in place.tables):
        table = adventure.table(id)
        at = ", ".join(place.name for place in places if id in place.tables)
        where = f" Only at {at}." if len(places) > 1 else ""
        once = " Each row comes up once in the game." if table.each_row_once else ""
        listed.append(f"- {id}: {table.name}.{where}{once} {as_text(table.gm_notes)}".rstrip())
    return listed

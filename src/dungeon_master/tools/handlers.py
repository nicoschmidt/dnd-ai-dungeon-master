"""What each tool does to the session state.

Handlers translate between the session's state and the rules core, and write
the rules' result back. They do no arithmetic of their own. Every roll the
code makes goes back to the model in the result, under `rolls`, where the
`ToolBox` journals it.

The opponent's state is hidden: handlers change it, but the `ToolBox` never
publishes it, and results that only concern the opponent change nothing the
table sees.
"""

from collections.abc import Set
from dataclasses import asdict, dataclass
from itertools import count as counting_from

from ..adventure.library import playable
from ..adventure.models import (
    AssetEntry,
    Encounter as EncounterContent,
    Handout,
    Monster,
    Npc,
    ReadAloud,
    Secret,
)
from ..adventure.paths import Nested, nested, with_article
from ..adventure.repository import AdventureRepository, UnknownContent
from ..adventure.showing import Showable, image_of, portrait_of, revealed_item, shown_images
from ..adventure.stat_block import in_words
from ..adventure.telling import (
    can_be_shown,
    describe_location,
    describe_quest,
    tables_to_roll_on,
)
from ..rules import attacks, damage, healing, saving_throws
from ..rules.dice import (
    RandomSource,
    RollRecord,
    roll_d20,
    roll_effect,
    roll_expression,
    shuffled,
)
from ..rules.encounter import (
    CharacterStatus,
    OpponentStatus,
    check_attack_allowed,
    check_outcome,
    join_behind,
    next_turn,
    split_in_two,
)
from ..rules.initiative import InitiativeEntry, turn_order
from ..rules.results import Refused
from ..rules.tables import roll_on_table as roll_among
from ..session.holding import Holding
from ..session.party import Character
from ..session.state import (
    Acquaintance,
    Combatant,
    DrawnRow,
    Encounter,
    EncounterOpponent,
    OpponentState,
    SessionState,
)
from . import schemas
from .context import ToolContext
from .result import ToolResult



def reveal(context: ToolContext, args: schemas.Reveal) -> ToolResult:
    """Add a secret, with its `on_discovery` blocks, or a read-aloud block to what the party knows.

    Or show the party a handout or an image, by its id.

    The result holds the text that may now reach the table: the block's, or
    the secret's `on_discovery` blocks'. A secret's own notes stay hidden. Its
    `note` tells the dungeon master that the table reads that text itself, so
    the narration carries on from it rather than retelling it.
    """
    try:
        found = revealed_item(context.adventure, args.path)
    except UnknownContent as error:
        return ToolResult.refused(str(error))
    if not isinstance(found, Nested):
        return _show(context, args.path, found)
    if found.kind not in ("secret", "read-aloud block"):
        kind = with_article(found.kind)
        reason = f"{args.path!r} names {kind}, not a secret or a read-aloud block."
        if found.kind == "area":
            reason += " " + _what_an_area_holds(found)
        return ToolResult.refused(reason)
    if elsewhere := _elsewhere(context, found):
        return elsewhere
    if args.path in context.state.revealed:
        return ToolResult.refused(f"{args.path!r} is already revealed.")
    if isinstance(found.item, Secret):
        blocks = [(f"{args.path}/{b.id}", b) for b in found.item.on_discovery]
    else:
        assert isinstance(found.item, ReadAloud)
        blocks = [(args.path, found.item)]
    revealed = [args.path, *(path for path, _ in blocks if path != args.path)]
    context.state.revealed.extend(revealed)
    return ToolResult.done(
        revealed=revealed,
        read_aloud=[{"path": path, "text": list(block.text)} for path, block in blocks],
        note=READ_ALOUD_NOTE if blocks else NOTHING_READ_NOTE,
    )


def _show(context: ToolContext, id: str, item: Showable) -> ToolResult:
    revealed = context.state.revealed
    if isinstance(item, AssetEntry):
        if image_of(context.adventure, item) is None:
            return ToolResult.refused(
                f"{id!r} is for you alone. Tell the party what they see, in your own words."
            )
        shown = id in shown_images(context.adventure, revealed)
    else:
        shown = id in revealed
    if shown:
        return ToolResult.refused(f"{id!r} is already revealed.")
    revealed.append(id)
    text = list(item.text) if isinstance(item, Handout) else []
    return ToolResult.done(revealed=[id], text=text, note=SHOWN_NOTE)


SHOWN_NOTE = (
    "The table now sees it, and can open it again at any time. Do not repeat its text or "
    "describe the picture: carry on from there."
)
READ_ALOUD_NOTE = (
    "The table now reads these blocks word for word. Do not repeat or retell them: "
    "carry on from where they end."
)
NOTHING_READ_NOTE = "Nothing is read out: tell the party what they found, in your own words."


def _what_an_area_holds(area: Nested) -> str:
    """What there is to reveal in an area, for the refusal of the area itself."""
    paths = [
        f"{n.path} ({n.kind})"
        for n in nested(area.location)
        if n.area is area.item and n.secret is None and n.kind in ("secret", "read-aloud block")
    ]
    if not paths:
        return "It holds no block or secret: describe it in your own words, from its notes."
    return f"To reveal in it: {', '.join(paths)}."


def _elsewhere(context: ToolContext, found: Nested) -> ToolResult | None:
    """The refusal of what belongs to another location than the party's (ADR-0011, point 5)."""
    here, there = context.location, found.location
    if here is None or there is None or here.id == there.id:
        return None
    reason = f"{found.path!r} belongs to {there.name}, and the party is at {here.name}."
    if there.id in [place.id for place in context.places]:
        return ToolResult.refused(f"{reason} It can come only after travel to {there.id!r}.")
    return ToolResult.refused(f"{reason} {there.name} is not part of this game.")


def travel(context: ToolContext, args: schemas.Travel) -> ToolResult:
    """Move the party to another location of the game. It is then in no area."""
    state, here = context.state, context.location
    try:
        there = context.adventure.location(args.location_id)
    except UnknownContent as error:
        return ToolResult.refused(str(error))
    if here is not None and there.id == here.id:
        return ToolResult.refused(f"The party is at {there.name} already.")
    if not playable(there):
        return ToolResult.refused(f"{there.name} has nothing to play: no arrival and no areas.")
    if there.id not in [place.id for place in context.places]:
        others = ", ".join(place.id for place in context.places if place is not here)
        ways = f"The party can go to: {others}." if others else "The party stays where it is."
        return ToolResult.refused(f"{there.name} is not part of this game. {ways}")
    if state.encounter is not None and state.encounter.outcome is None:
        return ToolResult.refused(
            "A fight is running. It has to be over first: end it with end_encounter."
        )
    state.location, state.area = there.id, None
    inside = f"{there.id}/"
    exits = here.exits if here else ()
    told = {
        "the_way": [
            *(note for exit in exits if exit.to == there.id for note in exit.gm_notes),
            *(there.travel.gm_notes if there.travel else ()),
        ],
        "already_revealed": [path for path in state.revealed if path.startswith(inside)],
        "areas_known": [path for path in state.entered if path.startswith(inside)],
        "encounters_played": {p: how for p, how in state.played.items() if p.startswith(inside)},
    }
    return ToolResult.done(
        location=there.id,
        **{key: value for key, value in told.items() if value},
        note=ON_THE_WAY_NOTE.format(name=there.name),
    )


ON_THE_WAY_NOTE = (
    "The party has set out, and counts as being at {name}. Tell the way there first, in this same "
    "answer: how long it is and what it is like is under the_way, if the adventure says so. "
    "If a fight on the way starts, start it before the party arrives, but none that is under "
    "encounters_played only because the party passes by again. Then open the place: reveal its "
    "arrival's block, or, when the party knows the place, say in your own "
    "words how it finds it now. The party is in none of its areas yet."
)


def update_quest(context: ToolContext, args: schemas.UpdateQuest) -> ToolResult:
    """Record a step of a quest: accepted, then completed (ADR-0011, point 7).

    When others are available once it is completed, the result has them (ADR-0012, point 5).
    """
    quest = next((quest for quest in context.quests if quest.id == args.quest_id), None)
    if quest is None:
        known = ", ".join(repr(quest.id) for quest in context.quests)
        plays = f"It plays {known}." if known else "It has none."
        return ToolResult.refused(f"No quest {args.quest_id!r} in this game. {plays}")
    stands = context.state.quests.get(quest.id)
    if stands == args.state:
        return ToolResult.refused(f"{quest.name!r} is already {stands}.")
    if stands == "completed":
        return ToolResult.refused(f"{quest.name!r} is completed. There is no step back from that.")
    if stands is None and args.state == "completed":
        return ToolResult.refused(
            f"The party has not accepted {quest.name!r}. If it has taken it on in the fiction, "
            "record that first."
        )
    before = context.holds()
    context.state.quests[quest.id] = args.state
    added = _added_since(context, before)
    note = f"{QUEST_NOTES[args.state]} {NEW_QUESTS_NOTE}" if added else QUEST_NOTES[args.state]
    return ToolResult.done(quest=quest.id, state=args.state, note=note, **added)


def _added_since(context: ToolContext, before: Holding) -> dict[str, list[str]]:
    """The quests the game has now and had not before, and what comes with them.

    The dungeon master reads it as it reads the system prompt, which has it only from the
    next agent session on.
    """
    adventure, now = context.adventure, context.holds()
    had = {quest.id for quest in before.quests}
    quests = [quest for quest in now.quests if quest.id not in had]
    if not quests:
        return {}
    known = {place.id for place in before.places}
    shown = can_be_shown(adventure, before.places, before.quests)
    tables = tables_to_roll_on(adventure, before.places)
    added = {
        "new_quests": [
            f"{quest.name} (quest id {quest.id})\n{describe_quest(adventure, quest, now.places)}"
            for quest in quests
        ],
        "new_places": [
            describe_location(adventure, place, reached=True)
            for place in now.places
            if place.id not in known
        ],
        "can_be_shown_now": [
            line for line in can_be_shown(adventure, now.places, now.quests) if line not in shown
        ],
        "new_tables": [
            line for line in tables_to_roll_on(adventure, now.places) if line not in tables
        ],
    }
    return {key: value for key, value in added.items() if value}


QUEST_NOTES = {
    "accepted": "The players' screen now shows the quest by its name, and nothing else of it.",
    "completed": "The players' screen now shows the quest as completed. The game is not over: go "
    "on for as long as the group wants to.",
}


NEW_QUESTS_NOTE = (
    "The party can now take on what is under new_quests, and from now on also travel to what is "
    "under new_places, if there is any. All of it is for you alone, like your instructions, and "
    "counts as part of them. Announce none of it: let the characters come across each quest in "
    "the fiction, where it is given and in their own time."
)


def introduce_person(context: ToolContext, args: schemas.IntroducePerson) -> ToolResult:
    """Add someone to the people the party has met, or name someone it knew only by sight."""
    try:
        person = context.adventure.npc(args.person_id)
    except UnknownContent as error:
        return ToolResult.refused(str(error))
    met = _met(context.state, person)
    if met is None:
        context.state.people.append(Acquaintance(id=person.id, known_as=args.known_as))
    elif met.known_as is None:
        return ToolResult.refused(f"{person.name} is already introduced by name.")
    else:
        met.known_as = args.known_as
    shown_as = args.known_as or person.name
    _rename_opponent(context, person, shown_as)
    has_portrait = portrait_of(context.adventure, person) is not None
    return ToolResult.done(shown_as=shown_as, picture_shown=has_portrait)


def _met(state: SessionState, person: Npc) -> Acquaintance | None:
    return next((p for p in state.people if p.id == person.id), None)


def _rename_opponent(context: ToolContext, person: Npc, name: str) -> None:
    """In a fight, the person has the name the party knows them by."""
    state = context.state
    if state.encounter is None:
        return
    opponent = next((o for o in state.opponents if o.person == person.id), None)
    # Who is in disguise is nobody the party knows, until they show themselves.
    if opponent is not None and opponent.seen_as is None:
        _rename(context, opponent, name)


def _rename(context: ToolContext, opponent: OpponentState, name: str) -> None:
    """The table has the opponent under this name from now on, in the turn order too."""
    state = context.state
    assert state.encounter is not None  # only called in a fight
    opponent.name = name
    state.encounter.opponents = _public(context)
    for place in state.encounter.turn_order:
        if place.kind == "opponent" and place.id == opponent.id:
            place.name = name


def enter_area(context: ToolContext, args: schemas.EnterArea) -> ToolResult:
    """Record where the party is now, and that it has been there."""
    location = context.location
    areas = [n.path for n in nested(location) if n.kind == "area"] if location else []
    if args.path not in areas:
        for place in context.places:
            for found in nested(place):
                if found.path == args.path and (elsewhere := _elsewhere(context, found)):
                    return elsewhere
        known = ", ".join(areas) or "none"
        return ToolResult.refused(f"No area {args.path!r} at this location. Areas: {known}.")
    state = context.state
    state.area = args.path
    if args.path not in state.entered:
        state.entered.append(args.path)
    return ToolResult.done(area=args.path)


def roll_on_table(context: ToolContext, args: schemas.RollOnTable) -> ToolResult:
    """Roll on a table of the location, and remember the row if it comes up only once.

    What has come up counts for the whole game, wherever and by whomever it was told.
    """
    here = context.location.tables if context.location else ()
    if args.table_id not in here:
        known = ", ".join(here) or "none"
        return ToolResult.refused(f"No table {args.table_id!r} at this location. Tables: {known}.")
    table = context.adventure.table(args.table_id)
    drawn = context.state.drawn
    gone = {d.row.range for d in drawn if d.table.id == table.id} if table.each_row_once else set()
    left = [row for row in table.rows if row.range not in gone]
    if not left:
        return ToolResult.refused(f"Every row of {table.id!r} has come up. {NO_ROW_LEFT}")
    roll = roll_among(context.dice, table.name, table.dice, [row.range for row in left])
    row = next(r for r in left if r.range[0] <= roll.total <= r.range[1])
    if table.each_row_once:
        drawn.append(DrawnRow(table, row))
    known = {"is_true": row.true, "refers_to": row.ref}
    return ToolResult.done(
        table=table.id,
        text=list(row.text),
        **{key: value for key, value in known.items() if value is not None},
        note=ROW_NOTE,
        rolls=_rolls(roll),
    )


ROW_NOTE = (
    "This is for you alone. Tell it in the fiction, a rumour in the words of whoever speaks. "
    "Never say whether it is true, and keep to yourself what it says to the dungeon master, "
    "such as where to read on."
)
NO_ROW_LEFT = (
    "There is nothing new: whoever is asked knows only what the party has heard already. "
    "Do not make up another row."
)


def update_plan(context: ToolContext, args: schemas.UpdatePlan) -> ToolResult:
    context.state.plan = args.plan
    return ToolResult.done()


# Looking things up, with the reason a lookup fails.


def _rolls(*records: RollRecord | None) -> list[dict]:
    return [asdict(r) for r in records if r is not None]


def _character(state: SessionState, character_id: str) -> Character | ToolResult:
    character = state.character(character_id)
    if character is None:
        known = ", ".join(c.id for c in state.party) or "none"
        return ToolResult.refused(f"No character {character_id!r}. Characters: {known}.")
    return character


def _running(state: SessionState) -> Encounter | ToolResult:
    """An encounter that has started and not ended."""
    if state.encounter is None:
        return ToolResult.refused(f"No encounter has started. {BEFORE_A_FIGHT}")
    if state.encounter.outcome is not None:
        return ToolResult.refused(f"The encounter has ended. {BEFORE_A_FIGHT}")
    return state.encounter


# A refusal that names only the missing fight makes starting one look like the
# way to repair it (#160).
BEFORE_A_FIGHT = (
    "Do not start one only to make this call work. Check first whether what an encounter's "
    '"starts when" says has come true. If it has, start that encounter by its path. If it has '
    "not, call start_encounter with only the creatures that take part, by their monster ids, or "
    "tell the outcome in the fiction without a fight."
)


def _fight(state: SessionState) -> Encounter | ToolResult:
    """A running encounter whose turn order is fixed: the fight itself."""
    encounter = _running(state)
    if isinstance(encounter, ToolResult):
        return encounter
    if encounter.round == 0:
        missing = ", ".join(c.name for c in state.party if c.id not in state.initiative)
        return ToolResult.refused(
            f"The turn order is not fixed yet. Initiative still missing for: {missing}."
        )
    return encounter


def _opponent_list(state: SessionState) -> str:
    return ", ".join(f"{o.id} ({o.name})" for o in state.opponents)


def _opponent(state: SessionState, opponent_id: str) -> OpponentState | ToolResult:
    """The opponent an id names, or the only one for `opponent`, in a running encounter."""
    encounter = _running(state)
    if isinstance(encounter, ToolResult):
        return encounter
    if opponent_id == schemas.OPPONENT:
        if len(state.opponents) == 1:
            return state.opponents[0]
        return ToolResult.refused(
            f"There are {len(state.opponents)} opponents: name one by its id. "
            f"Opponents: {_opponent_list(state)}."
        )
    opponent = state.opponent(opponent_id)
    if opponent is None:
        return ToolResult.refused(
            f"No opponent {opponent_id!r}. Opponents: {_opponent_list(state)}."
        )
    return opponent


def _standing(state: SessionState, opponent_id: str) -> OpponentState | ToolResult:
    """An opponent that may still act and be fought: neither down nor out of the fight."""
    opponent = _opponent(state, opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    if opponent.down:
        return ToolResult.refused(f"{opponent.name} is down: it takes no more part in the fight.")
    if opponent.left:
        return ToolResult.refused(f"{opponent.name} has left the fight and takes no more part.")
    return opponent


def _acting(encounter: Encounter) -> Combatant:
    assert encounter.current_turn is not None
    return encounter.turn_order[encounter.current_turn]


def _turn_goes_on(state: SessionState) -> dict[str, str]:
    """In a fight, a `note` whose turn is still running: nothing ends it but end_turn."""
    encounter = _fight(state)
    if isinstance(encounter, ToolResult):
        return {}
    acting = _acting(encounter)
    if acting.kind == "character":
        done = "call end_turn and play every opponent that follows in the same answer"
    else:
        done = "call end_turn before you finish this answer or ask a player to act"
    return {
        "note": f"It is still {acting.name}'s turn. When it is done, {done}. If the fight is "
        "over, call end_encounter instead."
    }


def _can_act(state: SessionState, encounter: Encounter) -> list[bool]:
    """For each place in the turn order, whether it still takes turns."""
    out = {o.id for o in state.opponents if not o.standing}
    return [not (c.kind == "opponent" and c.id in out) for c in encounter.turn_order]


def _public(context: ToolContext) -> list[EncounterOpponent]:
    return [
        EncounterOpponent(
            id=o.id,
            name=o.name,
            down=o.down,
            left=o.left,
            portrait=_portrait_of_opponent(context.adventure, o),
        )
        for o in context.state.opponents
    ]


def _portrait_of_opponent(adventure: AdventureRepository, opponent: OpponentState) -> str | None:
    if opponent.seen_as is not None:
        return portrait_of(adventure, opponent.seen_as)
    own = portrait_of(adventure, adventure.npc(opponent.person)) if opponent.person else None
    return own or portrait_of(adventure, opponent.monster)


# Characters: hit points and conditions.


def _hit_points(character: Character) -> damage.HitPoints:
    return damage.HitPoints(
        character.current_hit_points,
        character.max_hit_points,
        character.temporary_hit_points,
    )


def _ordered(current: list, after: Set[str]) -> list:
    # Existing conditions keep their order; new ones follow, sorted, so the
    # party snapshot does not depend on set iteration order.
    return [c for c in current if c in after] + sorted(c for c in after if c not in current)


def _write_back(
    character: Character, hit_points: damage.HitPoints, conditions: Set[str] | None = None
) -> None:
    character.temporary_hit_points = hit_points.temporary
    character.current_hit_points = hit_points.current
    if conditions is not None:
        character.conditions = _ordered(character.conditions, conditions)


def _state_of(character: Character) -> dict:
    return {
        "target": character.id,
        "current_hit_points": character.current_hit_points,
        "max_hit_points": character.max_hit_points,
        "temporary_hit_points": character.temporary_hit_points,
        "conditions": list(character.conditions),
    }


def _state_of_opponent(opponent: OpponentState) -> dict:
    return {
        "target": opponent.id,
        "name": opponent.name,
        "current_hit_points": opponent.current_hit_points,
        "max_hit_points": opponent.monster.hit_points,
        "conditions": list(opponent.conditions),
        "defeated": opponent.down,
    }


def _damage_character(
    character: Character, amount: int, damage_type: damage.DamageType, **flags: bool
) -> damage.DamageResult | Refused:
    result = damage.apply_damage(
        _hit_points(character),
        set(character.conditions),
        amount,
        damage_type,
        kind="character",
        **flags,
    )
    if not isinstance(result, Refused):
        _write_back(character, result.hit_points, result.conditions)
    return result


def _damage_report(result: damage.DamageResult) -> dict:
    return {
        "damage_taken": result.taken,
        "absorbed_by_temporary_hit_points": result.absorbed,
        "death_save_failures": result.death_save_failures,
        "killed": result.killed,
    }


# The encounter.


def start_encounter(context: ToolContext, args: schemas.StartEncounter) -> ToolResult:
    state = context.state
    if not state.party:
        return ToolResult.refused("The party has not been entered yet: there is nobody to fight.")
    if state.encounter is not None and state.encounter.outcome is None:
        names = ", ".join(o.name for o in state.encounter.opponents)
        return ToolResult.refused(f"An encounter against {names} is already running.")
    rolls: list[RollRecord] = []
    here: list[Npc] = []
    path: str | None = None
    if args.encounter is not None:
        try:
            found = context.adventure.resolve(args.encounter)
        except UnknownContent as error:
            return ToolResult.refused(str(error))
        if not isinstance(found, Nested) or not isinstance(found.item, EncounterContent):
            kind = found.kind if isinstance(found, Nested) else "entity"
            return ToolResult.refused(
                f"{args.encounter!r} names {with_article(kind)}, not an encounter."
            )
        if elsewhere := _elsewhere(context, found):
            return elsewhere
        path = found.path
        if state.played.get(path) == "opponent_defeated":
            return ToolResult.refused(ALREADY_DEFEATED.format(path=path))
        counts = _counted(context, found.item, len(state.party), rolls)
        here = [context.adventure.npc(id) for id in found.area.npcs] if found.area else []
    else:
        assert args.opponents is not None  # the schema asks for one of the two
        listed = [(group.monster, group.seen_as) for group in args.opponents]
        twice = sorted({kind[0] for kind in listed if listed.count(kind) > 1})
        if twice:
            return ToolResult.refused(
                f"List each monster once, with how many of it there are: {', '.join(twice)}."
            )
        counts = {(group.monster, group.seen_as): group.count for group in args.opponents}
    kinds: list[_Kind] = []
    for (monster_id, seen_as), count in counts.items():
        try:
            monster = context.adventure.monster(monster_id)
            look = context.adventure.monster(seen_as) if seen_as else monster
        except UnknownContent as error:
            return ToolResult.refused(str(error))
        kinds += [_Kind(monster, look)] * count

    opponents: list[OpponentState] = []
    people = list(here)
    for alike in _by_look(kinds, context.dice):
        numbered = len(alike) > 1
        for n, kind in enumerate(alike, start=1):
            monster, look = kind.monster, kind.look
            name = f"{look.name} {n}" if numbered else look.name
            person = next((p for p in people if p.stat_block == monster.id), None)
            if person is not None:
                people.remove(person)
                if not kind.disguised:
                    name = _met_in_fight(state, person, monster.name)
            initiative = roll_d20(context.dice, f"{name}: initiative", monster.dexterity_modifier)
            rolls.append(initiative)
            opponents.append(
                OpponentState(
                    id=f"{look.id}-{n}" if numbered else look.id,
                    name=name,
                    monster=monster,
                    size=monster.size,
                    current_hit_points=monster.hit_points,
                    initiative=initiative,
                    person=person.id if person else None,
                    seen_as=look if kind.disguised else None,
                )
            )
    state.opponents = opponents
    state.initiative = {}
    state.encounter = Encounter(opponents=_public(context))
    state.fight = path
    disguises = any(o.seen_as for o in opponents)
    return ToolResult.done(
        opponents=[
            {
                "id": o.id,
                "name": o.name,
                **({"really": o.monster.id} if disguises else {}),
                **({"person": o.person} if o.person else {}),
                "attacks": [a.name for a in o.monster.attacks],
                "attacks_per_turn": o.monster.attacks_per_turn,
            }
            for o in opponents
        ],
        monsters={kind.monster.id: in_words(kind.monster) for kind in kinds},
        waiting_for_initiative=[c.name for c in state.party],
        rolls=_rolls(*rolls),
        note=f"{FIGHT_BEGINS_NOTE} {IN_DISGUISE_NOTE}" if disguises else FIGHT_BEGINS_NOTE,
    )


ALREADY_DEFEATED = (
    "The encounter {path!r} was played, and its opponents were defeated. It does not come again. "
    "If others turn on the party here, or one that got away, start that fight with monster ids."
)


@dataclass(frozen=True)
class _Kind:
    """What an opponent is, and the monster it looks like: itself, unless it is in disguise."""

    monster: Monster
    look: Monster

    @property
    def disguised(self) -> bool:
        return self.look.id != self.monster.id


def _by_look(kinds: list[_Kind], dice: RandomSource) -> list[list[_Kind]]:
    """The opponents that look the same together, as they are listed and numbered.

    Where some of them are in disguise, their order is drawn, so that it does not say who.
    """
    looks: dict[str, list[_Kind]] = {}
    for kind in kinds:
        looks.setdefault(kind.look.id, []).append(kind)
    return [
        shuffled(dice, alike) if len({kind.monster.id for kind in alike}) > 1 else alike
        for alike in looks.values()
    ]


IN_DISGUISE_NOTE = (
    "Some of them are in disguise: the players' screen has each under its name here, and only "
    "you know what it really is, a monster id. Keep that to yourself, and speak of each as what "
    "it looks like, until you call opponent_shows_itself."
)


FIGHT_BEGINS_NOTE = (
    "The players' screen now lists these opponents. Before you ask for initiative, tell the "
    "table in one or two sentences what turns on the party and why, as the characters see it, "
    "unless you have just told it. Keep an attack that was already declared, with its roll, for "
    "that character's turn. What monsters says is for you alone, to play them by: tell what they "
    "do, never a number, a trait or an action by its name. The code rolls and counts their "
    "attacks, so take no number for one from there."
)


def _met_in_fight(state: SessionState, person: Npc, seen_as: str) -> str:
    """What the party knows the person by. A fight is a meeting too, if it is the first."""
    met = _met(state, person)
    if met is None:
        met = Acquaintance(id=person.id, known_as=seen_as)
        state.people.append(met)
    return met.known_as or person.name


def _counted(
    context: ToolContext, encounter: EncounterContent, party_size: int, rolls: list[RollRecord]
) -> dict[tuple[str, str | None], int]:
    """How many of each monster the encounter has for the party: a dice count is rolled.

    By the monster's id and what it is seen as. One listed twice counts once, with both
    counts added up.
    """
    counts: dict[tuple[str, str | None], int] = {}
    for opponent in encounter.opponents_for(party_size):
        count = opponent.count_for(party_size)
        if isinstance(count, str):
            name = context.adventure.monster(opponent.monster).name
            roll = roll_expression(context.dice, f"{name}: how many", count)
            rolls.append(roll)
            count = roll.total
        kind = (opponent.monster, opponent.seen_as)
        counts[kind] = counts.get(kind, 0) + count
    return counts


def record_initiative(context: ToolContext, args: schemas.RecordInitiative) -> ToolResult:
    state = context.state
    encounter = _running(state)
    if isinstance(encounter, ToolResult):
        return encounter
    if encounter.round > 0:
        return ToolResult.refused("The turn order is already fixed for this encounter.")
    character = _character(state, args.character_id)
    if isinstance(character, ToolResult):
        return character

    state.initiative[character.id] = InitiativeEntry(
        character.id, "character", args.total, args.dexterity_modifier
    )
    missing = [c.name for c in state.party if c.id not in state.initiative]
    if missing:
        return ToolResult.done(recorded=character.name, waiting_for=missing)

    names = {c.id: c.name for c in state.party} | {o.id: o.name for o in state.opponents}
    order = turn_order(
        [
            *(state.initiative[c.id] for c in state.party if c.id in state.initiative),
            *(
                InitiativeEntry(
                    o.id, "opponent", o.initiative.total, o.monster.dexterity_modifier
                )
                for o in state.opponents
            ),
        ]
    )
    encounter.turn_order = [Combatant(kind=e.kind, id=e.id, name=names[e.id]) for e in order]
    current, round = next_turn(_can_act(state, encounter), None, 0)
    encounter.current_turn = current
    encounter.round = round
    for opponent in state.opponents:
        opponent.attacks_this_turn = 0
    return ToolResult.done(
        recorded=character.name,
        turn_order=[c.name for c in encounter.turn_order],
        round=round,
        acting=_acting(encounter).name,
    )


def end_turn(context: ToolContext, args: schemas.EndTurn) -> ToolResult:
    state = context.state
    encounter = _fight(state)
    if isinstance(encounter, ToolResult):
        return encounter
    current, round = next_turn(_can_act(state, encounter), encounter.current_turn, encounter.round)
    encounter.current_turn = current
    encounter.round = round
    for opponent in state.opponents:
        opponent.attacks_this_turn = 0
    return ToolResult.done(round=round, acting=_acting(encounter).name)


def opponent_leaves(context: ToolContext, args: schemas.OpponentLeaves) -> ToolResult:
    state = context.state
    opponent = _standing(state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    opponent.left = True
    assert state.encounter is not None
    state.encounter.opponents = _public(context)
    standing = [o.name for o in state.opponents if o.standing]
    note = _turn_goes_on(state) if standing else {"note": NOBODY_STANDS_NOTE}
    return ToolResult.done(left=opponent.name, still_standing=standing, **note)


NOBODY_STANDS_NOTE = (
    "No opponent is left in the fight. If nothing else keeps it going, call end_encounter."
)


def opponent_shows_itself(
    context: ToolContext, args: schemas.OpponentShowsItself
) -> ToolResult:
    """End a disguise: the table has the opponent's own name and portrait from now on.

    Also for one that is down or has left, since a creature may change back when it falls.
    """
    state = context.state
    opponent = _opponent(state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    if opponent.seen_as is None:
        return ToolResult.refused(
            f"{opponent.name} is not in disguise: the players already see what it is."
        )
    looked_like = opponent.name
    opponent.seen_as = None
    if opponent.person is None:
        name = _free_name(state, opponent.monster.name)
    else:
        person = context.adventure.npc(opponent.person)
        name = _met_in_fight(state, person, opponent.monster.name)
    _rename(context, opponent, name)
    turn = _turn_goes_on(state).get("note")
    return ToolResult.done(
        id=opponent.id,
        looked_like=looked_like,
        shown_as=name,
        picture_shown=_portrait_of_opponent(context.adventure, opponent) is not None,
        note=f"{SHOWN_NOTE} {turn}" if turn else SHOWN_NOTE,
    )


SHOWN_NOTE = "Tell the change in this same answer: the players' screen shows it already."


def _free_name(state: SessionState, name: str) -> str:
    """The monster's name, numbered when another opponent has it already.

    From the names the table has, so a number never tells that more are still in disguise.
    """
    taken = {o.name for o in state.opponents}
    if not taken & {name, f"{name} 1"}:
        return name
    return next(free for n in counting_from(2) if (free := f"{name} {n}") not in taken)


def opponent_splits(context: ToolContext, args: schemas.OpponentSplits) -> ToolResult:
    """Two of the same monster stand where one stood.

    The first keeps its id, its name and its conditions. The second one has none of them.
    """
    state = context.state
    opponent = _standing(state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    if opponent.seen_as is not None:
        return ToolResult.refused(
            f"{opponent.name} is in disguise. Call opponent_shows_itself first: a creature "
            "splits as what it really is."
        )
    half = split_in_two(opponent.current_hit_points, opponent.size)
    if isinstance(half, Refused):
        return ToolResult.refused(f"{opponent.name} cannot split. {half.reason}")
    opponent.current_hit_points = half.hit_points
    opponent.size = half.size
    id, name = _another(state, opponent.monster)
    second = OpponentState(
        id=id,
        name=name,
        monster=opponent.monster,
        size=half.size,
        current_hit_points=half.hit_points,
        initiative=opponent.initiative,
    )
    _join_behind(context, second, opponent)
    turn = _turn_goes_on(state).get("note")
    return ToolResult.done(
        split=opponent.name,
        opponents=[
            {"id": o.id, "name": o.name, "size": o.size, "current_hit_points": o.current_hit_points}
            for o in (opponent, second)
        ],
        note=f"{SPLIT_NOTE} {turn}" if turn else SPLIT_NOTE,
    )


SPLIT_NOTE = "Tell the split in this same answer: the players' screen shows both already."


def _another(state: SessionState, monster: Monster) -> tuple[str, str]:
    """The id and the name of one more of a monster, that nobody in this fight has or had.

    An id is never given up. A numbered name is given up only when a disguise ends, and its
    number is in the id too. So a number that is free in both was never taken.
    """
    ids = {o.id for o in state.opponents}
    names = {o.name for o in state.opponents}
    return next(
        (id, name)
        for n in counting_from(2)
        if (id := f"{monster.id}-{n}") not in ids and (name := f"{monster.name} {n}") not in names
    )


def _join_behind(context: ToolContext, newcomer: OpponentState, other: OpponentState) -> None:
    """Add an opponent to the running fight, at another's initiative and right behind it."""
    state = context.state
    encounter = state.encounter
    assert encounter is not None  # only called in a fight
    state.opponents.insert(state.opponents.index(other) + 1, newcomer)
    encounter.opponents = _public(context)
    if encounter.current_turn is None:
        return  # the order is not fixed yet: record_initiative puts them side by side
    place = next(
        i
        for i, c in enumerate(encounter.turn_order)
        if c.kind == "opponent" and c.id == other.id
    )
    at, encounter.current_turn = join_behind(place, encounter.current_turn)
    encounter.turn_order.insert(at, Combatant(kind="opponent", id=newcomer.id, name=newcomer.name))


def end_encounter(context: ToolContext, args: schemas.EndEncounter) -> ToolResult:
    state = context.state
    encounter = _running(state)
    if isinstance(encounter, ToolResult):
        return encounter
    refused = check_outcome(
        args.outcome,
        [OpponentStatus(o.name, o.current_hit_points, o.left) for o in state.opponents],
        [CharacterStatus(c.name, c.current_hit_points, set(c.conditions)) for c in state.party],
    )
    if refused:
        return ToolResult.refused(refused.reason)
    encounter.outcome = args.outcome
    if state.fight is not None:
        state.played[state.fight] = args.outcome
        state.fight = None
    return ToolResult.done(outcome=args.outcome)


# Attacks and saving throws.


def resolve_player_attack(context: ToolContext, args: schemas.ResolvePlayerAttack) -> ToolResult:
    fight = _fight(context.state)
    if isinstance(fight, ToolResult):
        return fight
    character = _character(context.state, args.character_id)
    if isinstance(character, ToolResult):
        return character
    opponent = _standing(context.state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    outcome = attacks.resolve_player_attack(
        args.total, args.natural_roll, opponent.monster.armour_class
    )
    return ToolResult.done(
        attacker=character.name,
        target=opponent.name,
        outcome=outcome,
        **_turn_goes_on(context.state),
    )


def opponent_saving_throw(context: ToolContext, args: schemas.OpponentSavingThrow) -> ToolResult:
    fight = _fight(context.state)
    if isinstance(fight, ToolResult):
        return fight
    opponent = _standing(context.state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    result = saving_throws.opponent_saving_throw(
        context.dice,
        args.ability,
        opponent.monster.saving_throw(args.ability),
        args.dc,
        args.mode,
    )
    return ToolResult.done(
        opponent=opponent.name, success=result.success, rolls=_rolls(result.roll)
    )


def opponent_attack(context: ToolContext, args: schemas.OpponentAttack) -> ToolResult:
    fight = _fight(context.state)
    if isinstance(fight, ToolResult):
        return fight
    opponent = _standing(context.state, args.opponent_id)
    if isinstance(opponent, ToolResult):
        return opponent
    monster = opponent.monster
    acting = _acting(fight)
    if acting.id != opponent.id:
        return ToolResult.refused(f"It is {acting.name}'s turn, not {opponent.name}'s.")
    try:
        profile = monster.attack(args.attack)
    except KeyError as error:
        return ToolResult.refused(error.args[0])
    refused = check_attack_allowed(opponent.attacks_this_turn, monster.attacks_per_turn)
    if refused:
        return ToolResult.refused(refused.reason)
    target = _character(context.state, args.target_id)
    if isinstance(target, ToolResult):
        return target
    if "dead" in target.conditions:
        return ToolResult.refused(f"{target.name} is dead.")

    result = attacks.opponent_attack(context.dice, profile, target.armour_class, args.mode)
    opponent.attacks_this_turn += 1
    report: dict = {
        "attacker": opponent.name,
        "attack": profile.name,
        "outcome": result.outcome,
        "damage_rolled": result.damage,
    }
    if result.parts:
        report["damage_parts"] = [
            {"amount": part.amount, "damage_type": part.type} for part in result.parts
        ]
        # One hit, however many parts: the sum is applied at once. The type decides nothing
        # here, since a character's resistances are on the sheet (ADR-0004).
        damaged = _damage_character(
            target,
            result.damage,
            profile.damage_type,
            critical=result.outcome == "critical_hit",
        )
        assert not isinstance(damaged, Refused)  # the target is alive and the damage not negative
        report |= _damage_report(damaged)
    return ToolResult.done(
        **report,
        **_state_of(target),
        rolls=_rolls(*result.rolls),
        **_turn_goes_on(context.state),
    )


# Damage, healing and conditions.


def apply_damage(context: ToolContext, args: schemas.ApplyDamage) -> ToolResult:
    target = _damageable(context.state, args.target)
    if isinstance(target, ToolResult):
        return target
    report = _damage(
        context,
        target,
        args.amount,
        args.damage_type,
        halved_on_save=args.halved_on_save,
        critical=args.critical,
    )
    if isinstance(report, Refused):
        return ToolResult.refused(report.reason)
    return ToolResult.done(**report, **_turn_goes_on(context.state))


def effect_damage(context: ToolContext, args: schemas.EffectDamage) -> ToolResult:
    """Roll an effect's damage once, and apply it to everyone it reaches.

    All or nothing: every target is checked before the dice fall, so a refusal leaves nobody
    hurt and the same call can be made again, corrected.
    """
    state = context.state
    reached: list[tuple[Character | OpponentState, schemas.EffectTarget]] = []
    for named in args.targets:
        target = _damageable(state, named.target)
        if isinstance(target, ToolResult):
            return ToolResult.refused(f"{target.reason} {NOBODY_HURT}")
        if "dead" in target.conditions:
            return ToolResult.refused(f"{target.name} is dead. {NOBODY_HURT}")
        if any(target is other for other, _ in reached):
            return ToolResult.refused(f"{target.name} is named twice. {NOBODY_HURT}")
        reached.append((target, named))
    roll = roll_effect(context.dice, f"{args.source}: {args.damage_type} damage", args.dice)
    if isinstance(roll, Refused):
        return ToolResult.refused(f"{roll.reason} {NOBODY_HURT}")

    amount = max(0, roll.total)
    reports = []
    for target, named in reached:
        report = _damage(
            context,
            target,
            0 if named.takes == "nothing" else amount,
            args.damage_type,
            halved_on_save=named.takes == "half",
        )
        assert not isinstance(report, Refused)  # alive, and the amount is not negative
        reports.append({"takes": named.takes} | report)
    return ToolResult.done(
        source=args.source,
        damage_rolled=amount,
        damage_type=args.damage_type,
        targets=reports,
        rolls=_rolls(roll),
        **_turn_goes_on(state),
    )


NOBODY_HURT = "Nothing was rolled, and nobody took damage."


def _damageable(state: SessionState, target: str) -> Character | OpponentState | ToolResult:
    """Whom damage can be applied to: a character, or an opponent still in the fight."""
    character = state.character(target)
    if character is not None:
        return character
    opponent = _standing(state, target)
    if isinstance(opponent, ToolResult):
        return _not_a_character(state, target, opponent)
    return opponent


def _damage(
    context: ToolContext,
    target: Character | OpponentState,
    amount: int,
    damage_type: damage.DamageType,
    **flags: bool,
) -> dict | Refused:
    """Apply damage to a character or an opponent: what it did, and how the target is now."""
    if isinstance(target, Character):
        result = _damage_character(target, amount, damage_type, **flags)
        if isinstance(result, Refused):
            return result
        return _damage_report(result) | _state_of(target)
    result = damage.apply_damage(
        damage.HitPoints(target.current_hit_points, target.monster.hit_points),
        set(target.conditions),
        amount,
        damage_type,
        kind="opponent",
        defences=target.monster.defences,
        **flags,
    )
    if isinstance(result, Refused):
        return result
    target.current_hit_points = result.hit_points.current
    encounter = context.state.encounter
    assert encounter is not None  # an opponent is only found in a fight
    encounter.opponents = _public(context)
    return {"damage_taken": result.taken} | _state_of_opponent(target)


def _not_a_character(state: SessionState, target: str, refusal: ToolResult) -> ToolResult:
    """A target that is no character: the opponent lookup's refusal, naming the characters too."""
    if target == schemas.OPPONENT or state.opponent(target) is not None:
        return refusal
    characters = ", ".join(c.id for c in state.party) or "none"
    opponents = _opponent_list(state) if state.encounter and not state.encounter.outcome else "none"
    return ToolResult.refused(
        f"No character or opponent {target!r}. Characters: {characters}. Opponents: {opponents}."
    )


def heal(context: ToolContext, args: schemas.Heal) -> ToolResult:
    character = _character(context.state, args.character_id)
    if isinstance(character, ToolResult):
        return character
    result = healing.heal(_hit_points(character), set(character.conditions), args.amount)
    if isinstance(result, Refused):
        return ToolResult.refused(result.reason)
    _write_back(character, result.hit_points, result.conditions)
    return ToolResult.done(healed=result.healed, **_state_of(character))


def set_temporary_hit_points(
    context: ToolContext, args: schemas.SetTemporaryHitPoints
) -> ToolResult:
    character = _character(context.state, args.character_id)
    if isinstance(character, ToolResult):
        return character
    result = healing.set_temporary_hit_points(_hit_points(character), args.amount)
    if isinstance(result, Refused):
        return ToolResult.refused(result.reason)
    _write_back(character, result)
    return ToolResult.done(**_state_of(character))


def _change_conditions(context: ToolContext, target: str, change) -> ToolResult:
    state = context.state
    character = state.character(target)
    if character is None:
        opponent = _opponent(state, target)
        if isinstance(opponent, ToolResult):
            return _not_a_character(state, target, opponent)
        opponent.conditions = change(opponent.conditions)
        return ToolResult.done(**_state_of_opponent(opponent))
    character.conditions = change(character.conditions)
    return ToolResult.done(**_state_of(character))


def add_condition(context: ToolContext, args: schemas.AddCondition) -> ToolResult:
    return _change_conditions(
        context,
        args.target,
        lambda current: current if args.condition in current else [*current, args.condition],
    )


def remove_condition(context: ToolContext, args: schemas.RemoveCondition) -> ToolResult:
    return _change_conditions(
        context, args.target, lambda current: [c for c in current if c != args.condition]
    )

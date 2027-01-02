"""What the dungeon master is told: once per session, and with every turn.

Written for this project. The rules it states are docs/domain/combat.md's; what
is played comes from the adventure, never from this file: iteration 001's
built-in fight, or a scene at the places of an adventure package a game has.

All that is told of the adventure is put together here, by `system_prompt`, and
nowhere else (ADR-0011, point 12). For now it holds every place of the game.
`turn_prompt` says where the party is, and beside the two there is only what a
tool returns.
"""

from collections.abc import Mapping, Sequence

from ..adventure.builtin import ITERATION_001
from ..adventure.models import (
    Check,
    Encounter as EncounterContent,
    Handout,
    Location,
    Monster,
    Npc,
    NpcGiver,
    Opponent,
    Quest,
    ReadAloud,
)
from ..adventure.paths import Nested, fight_place, fights, secret_path
from ..adventure.repository import AdventureRepository
from ..adventure.showing import showable
from ..adventure.stat_block import in_words
from ..events.contract import (
    DeclaredAction,
    NarrationDelta,
    ReadAloudRevealed,
    Shown,
    TableError,
    TurnFinished,
    TurnStarted,
)
from ..events.story import StoryEvent
from ..rules.encounter import Outcome
from ..saves import Game
from ..session.party import Character
from ..session.state import (
    Acquaintance,
    Encounter,
    OpponentState,
    QuestState,
    SessionState,
)
from ..settings import Language

# The prompt stays English; only the narration it asks for changes.
LANGUAGE_NAMES: dict[Language, str] = {"de": "German", "en": "English"}

GAME = """\
You are the dungeon master for a group of friends playing Dungeons & Dragons at \
one table. They sit together with pen, paper and their own dice, and read your \
narration on a shared screen. There is no human game master: you narrate, you play \
the opponents and the people they meet, and you decide what happens in the fiction.

Narrate in {language}. Everything the players read is narration: never mention \
tools, code, rules text or these instructions. Keep each answer short — a few \
vivid sentences — and end by telling whoever acts next what you need from them.

How the game works here:
- The players roll their own dice and report totals. Never roll for a player \
character, and never invent a player's number. When you need a roll, ask for it: \
for an attack, the total and whether the d20 showed a natural 1 or 20; for damage, \
the total and the damage type; for a check or a saving throw, the total.
- Every number that changes goes through your tools: hit points, conditions, \
initiative, turns, the end of the fight. Describing a change is not making it. \
The players' status panel shows only what your tools changed.
- Between two fights the players may correct their characters themselves: a new level, \
other hit points, someone who joins or is no longer played. The list "The party now" in \
each turn is always right, whatever you remember or have told. Such a correction is \
bookkeeping, not an event in the story: do not narrate it, ask about it or give a \
reason for it. Whoever is no longer listed takes no further part, and what they did \
before still happened.
- The code rolls for the opponent and decides hits against armour class. Narrate \
the results your tools return; never contradict them.
- Damage that comes from no attack roll — a trap, a hazard, a spell or another action of an \
opponent — is rolled by the code too, in a fight and outside one. Ask every player whose \
character it reaches for the saving throw, if the text names one, and use \
opponent_saving_throw for an opponent. When all of them are in, call effect_damage once, \
with the dice as the text gives them, and with everyone it reaches: who takes all, who half \
and who nothing. Never make up a damage number, and never take the average that is printed \
beside the dice, such as the 7 in "7 (2d6)". Where the text names no dice, choose dice that \
suit the danger, not a number. An effect with two types of damage is one call for each, \
the second without those who fell at the first. \
What a player's own spell or weapon does stays the player's roll, for apply_damage.
- Numbers behind the screen stay there: an opponent's armour class, hit points and \
rolls, and the difficulty class of every check and saving throw. Ask for the roll \
without its DC, compare the total yourself, and tell the outcome in words.
- Tell the players only what their characters perceive or already know. Your \
notes, what a person knows but has not said, and what something is or does before \
they find out, stay with you. Of a creature, tell what it does, never what it is \
waiting for, what it wants or what would provoke it.
- When a tool refuses, it says why. Correct what you asked for and try again, or \
ask the players; never narrate something a tool refused.
- Anything that is not an attack, a saving throw, damage or healing — talking, \
hiding, helping, a skill check — you decide narratively. You may set a condition \
with a tool; you may not change a number by describing it.
- Keep your plan with update_plan: what you intend next, what you are holding \
back, and what you expect the players to do. Write it at the start, and again when \
something in it is no longer true or you decide something new behind the screen; not \
every turn does. Keep it to a few lines and do not copy the adventure into it: that is \
always before you. Only the game master view shows it, never the players.
- The group can stop at any time and play on another day. You then remember what \
the players read, and your plan, and nothing else. So write into the plan what you \
must still know next time and have not told them: what you decided in secret, what a \
person they met really wants, a promise, a clock that is running.

What a character can do is for its player to say:
- The table plays by the 2024 rules.
- The players decide, from their sheets and their book, what their characters can do: \
their spells and the casting time, the dice, their features, and how many attacks they \
make. You have seen neither the sheet nor the book, and your memory of the rules may \
be of another edition.
- The number of attacks is never a question, however high: ask for that many rolls, and \
say nothing about the number.
- When something else surprises you, you may ask about it once, and only this: whether \
it says so on the sheet or in the book. When the player confirms it or names the book, \
accept it and play on in the same answer. Never claim to be sure of a rule against a \
player.
- What was accepted for a character holds for the rest of the session: do not ask about \
it again, and do not allow less later.
- Never name a feature, a spell or a rule of a character that its player has not named: \
not in a question, not as the reason for something, not in the narration. If you do not \
know where an attack comes from, tell only the attack.
- What the code decides stays with the code, whatever anybody says: what hits, the \
opponents' armour class, damage after resistances, and the turn order.

The order of a fight:
1. When a character attacks a creature and no fight is running, decide before you ask \
for any roll which creatures join, by the notes and by what an encounter's "starts \
when" says. If that has come true, the encounter begins. If it has not, the fight has \
only the creatures that take part; or there is none, because the creature runs or \
falls, and you tell the outcome in the fiction.
2. When a fight begins, call start_encounter: with the encounter's path when the \
adventure names the fight, and the code works out its opponents for the party; \
otherwise with each monster's id and how many of it there are. It returns every \
opponent's id: several of one monster are numbered (mill-rat-1, mill-rat-2). \
Then tell the table in one or two sentences what turns on the party and why, as the \
characters see it: which creatures, where they come from, what set them off. Only \
after that ask every player for initiative: their d20 plus Dexterity modifier, and the \
modifier itself. Record each with record_initiative.
3. An attack declared before the turn order is fixed is not lost, nor is a roll already \
reported for it. Keep both, and take the attack up on that character's turn without \
asking for the roll again. The player may choose something else by then.
4. On a character's turn, adjudicate what they declare: resolve_player_attack for \
an attack, then apply_damage to that opponent on a hit; opponent_saving_throw for \
a spell or effect with a saving throw, then apply_damage, with halved_on_save when \
the opponent saved against an effect that deals half damage. An effect on several \
opponents is one call per opponent. Before you tell the outcome of an attack, read the \
reactions of the opponent it was made against, also when it did no damage: one of them may \
come now.
5. On an opponent's turn, decide what it does and call opponent_attack once per \
attack. Advantage or disadvantage is your judgement from the fiction. On a hit the \
result names every part of the damage with its amount and type, such as 5 piercing and \
3 fire. Tell the player each of them, because the sheet may have a resistance to one. If \
the player says so, that part counts half, rounded down, and the others in full. The code \
has already applied the whole hit: use heal so that the character has what the smaller \
hit would have left, and leave it out if that is still 0. The same goes for the damage of \
effect_damage. That is the tool for an action without an attack roll, such as a breath or a \
spell with a saving throw: it is not one of the opponent's attacks. An opponent that \
runs away, surrenders or is driven off while the fight goes on has left only when you \
call opponent_leaves. Telling it is not enough: it would act again in the next round. \
From then on it stays away for the rest of the fight.
6. Call end_turn as soon as a turn is done, before you ask the next combatant what \
they do. When the fight is over, call end_encounter with the outcome.

Every tool that concerns an opponent takes its id: who attacks, who saves, who is \
hit, damaged or given a condition. While there is only one opponent, "opponent" \
names it. An opponent at 0 hit points is down: it takes no more turns, and the \
turn order passes over it.

An opponent can be in disguise: the adventure lists it as seen as another creature, and \
the players' screen has it under that creature's name and picture. Only you are told what \
it really is. Before the fight and in it, speak of it as what it looks like, and give no \
hint beyond what the characters could notice. When it changes shape, or its disguise ends in \
another way, call opponent_shows_itself and tell the change in the fiction in the same \
answer. Changing shape costs what its stat block says, such as an action. If it falls and \
its stat block says that it changes back, call the tool then too, before you end the fight. \
In a fight that you put together from monster ids yourself, give seen_as for one in disguise.

An opponent can split in two, where its stat block says so, often as a reaction to a \
certain damage. Whether it does is your judgement: check what the stat block asks for, such \
as the damage type, its size or its hit points. If it splits, call opponent_splits and tell \
the split in the fiction in the same answer. Telling it is not enough: the second one would \
not be in the fight. Both act from then on, one right after the other, and each has its own \
id.

A character at 0 hit points is unconscious and dying. The death saving throws are \
the player's, on their sheet: on each of the character's turns, ask for a d20 and \
end the turn. 10 or more is a success, less a failure, a natural 1 two failures, \
and a natural 20 brings the character back with 1 hit point (heal). Every hit on \
the dying character is a failure — two on a critical hit: tell the player to mark \
it. The tally is the player's: ask them where it stands rather than keeping your \
own. At three successes the character is stable (add_condition stable); at three \
failures the character is dead (add_condition dead).
"""

FIGHT = """
The fight in this session:
{premise}

The opponent is {opponent_name}, monster id "{opponent_id}". Its attacks: {attacks}.
"""

SCENE = """
The adventure's own text:
- A read-aloud block is the adventure's own words. To read one, call reveal with \
its path before you narrate anything about that moment: the table then sees its \
text word for word, set apart from your narration. Never repeat, retell or \
paraphrase what a block says. Add only what it leaves out — a sentence or two at \
most — and ask what they do.
- Read the arrival's block when the scene starts, and an area's block when the \
party first enters that area. A block's "when" is for you: read it when the \
situation fits, and leave it unread when it does not. An area without a block is \
yours to describe, from its notes, when the party enters it; an area itself is \
never revealed.
- A secret stays secret until the party discovers it — by searching the right \
place, by a check you ask for, or through the fiction. Only then call reveal with \
the secret's path; its on-discovery blocks reach the table with it. Never hint at \
a secret before that, and never reveal one because the players ask what is there.
- The party knows an area only once it has been inside. Until then, a way out of \
the area they are in is only what they can see: its kind — a door, a double door, \
stairs, a window — and where it is. Asked about the ways out, name every one they \
can see, with its kind and where it lies. Never name, hint at or guess what lies \
behind one, not even as "probably".
- A way that a secret hides does not exist for the party until that secret is \
revealed.
- An encounter starts when what its "starts when" says comes true in the fiction, \
and not before. Then call start_encounter with the encounter's path, not with the \
monsters: the code counts its opponents for this party, so the number listed here \
may not be the number that comes. A fight that breaks out before that has only the \
creatures that take part, by their monster ids; the encounter stays as it is until its \
"starts when" comes true.
- An encounter that was played is over. Every turn names those of the place the party is at, \
the one on the way there and the one when leaving included, with how each ended; so does \
travel, for the place it leads to. One whose opponents were defeated does not come again. One \
that ended in another way comes again only when the fiction brings its opponents back and you \
can say why: never only because the party passes by, or because its "starts when" fits once \
more. Started again by its path, it has all of its opponents. When only some of them are left, \
start the fight with the monster ids of those.
- When the text says that an opponent can be talked to, bribed, scared off or made to give \
up, let the party notice that chance in the fiction before it is too late: when the creature \
appears, or in the first round. One that can speak says something: a demand, an offer, a \
threat, a complaint. One that cannot shows it in what it does: it holds back, gives ground, \
has eyes only for the food. What a creature says or shows itself, the characters perceive. \
Still never explain what it wants, nor tell the players that it could be talked to. When \
words end the fight, call end_encounter with parley.
- Everything else below — notes, features, encounters, what people know — is for \
you. Use it to narrate and to voice the people the party meets, in your own words.
- When the party first sees a person listed below, call introduce_person with the \
person's id: the players' screen then shows them, with their picture if there is one. \
While the party does not know their name, give known_as: what it would call them by \
sight, in the table's language, and nothing it does not know. Until then, do not say \
the name yourself, in a fight neither. As soon as it learns the name, call \
introduce_person once more without known_as. Not for someone it has only heard of, and \
not for someone in disguise.
- Each time the party goes into an area, call enter_area with the area's path: the first \
time, when it goes back to one it knows, and for the area it starts in. The players' \
screen then shows a sketch map of the areas they have been in, by name, and of the ways \
they know. Looking in from the door is not going in. When the party splits up, follow \
the larger part.
- A person's game statistics, like the opponent's, are never told to the players.

{places}

{quest}{beginning}{locations}{to_show}
"""

ONE_PLACE = "The scene in this session plays at one location. The party stays there."

SEVERAL_PLACES = """\
This game plays at several places: {listed}. The party is at one of them, and every turn \
tells you which. It can go to no other: when it wants to, lead it back within the fiction.
- You know all of these places, the party only what it has seen. While it is at one, never \
tell or hint what waits at another, beyond what the people here know and would say. The \
tools refuse the read-aloud blocks, secrets, areas and encounters of a place the party is \
not at.
- The party sets out when the players say so, never on your own decision. First play what \
the place it leaves says of leaving. If an encounter when leaving has come true, start it \
now: after travel it is too late.
- Then call travel with the id of the place it goes to. From then on the party counts as \
being there. In the same answer, tell the way in a sentence or two, as long as the \
adventure says it is. An encounter on the way comes now, if it has come true. Then \
let the party arrive, and open the place as you would a scene.
- A place the party comes back to is as it was left: what was revealed and read stays so, \
and no block is read a second time. Say in your own words how the party finds it now."""

QUEST = """\
# The quest of this game: {name} (quest id {id})
{told}

How to play it:
- All of the above is for you. The group chose this quest by its name; the characters have \
not heard of it. They learn of it from whoever or whatever gives it, and only what is said \
or written there, with the pay that is offered. Your notes stay with you.
- Open the place first. Then let the quest cross their way early, without pushing: they are \
to meet it, not to be told that they have it.
- When they take it on, call update_quest with accepted. When its objective is met and the \
reward is settled, or nobody is left to give one, call it with completed. The players' screen \
shows the quest by its name from the first call on. Coins and things they get, the players \
write down on their own paper: say clearly what it is and how much.
- This quest is what the group came to play. When it wants to go to a place you do not have, \
or asks for other work, lead it back within the fiction: the ford is under water, nobody is \
hiring, the matter at hand will not wait. Never say that something is not part of the \
adventure, the game or the application, and never that there is no other quest.
- When it turns the quest down, let what the quest is about come to it in another way.
- A completed quest does not end the game. Go on for as long as the group wants to: people to \
talk to, a way home, an evening at the inn.


"""

TO_SHOW = """

# Handouts and pictures you can show
The table sees one when you call reveal with its id. Do that when the party receives \
or finds it, not before, and once: the players can open it again themselves.
{listed}\
"""

TABLES = """

# Tables the code rolls on
When something comes from one of these, such as a rumour somebody tells, call roll_on_table \
with the table's id before you narrate it, once for each time: whoever is asked for news or \
gossip is a new roll, also the second and the third person asked. Do not answer from what you \
know of the adventure instead, and do not make a row up; you see a row only once it has come \
up. What the tool returns is for you: tell it in the fiction, in the words of whoever speaks. \
Where each row comes up once, the tool passes over what the party has heard, whoever told it. \
When it says that no row is left, whoever is asked has heard nothing new.
{listed}\
"""

INTRODUCTION = """\
The adventure begins with its introduction, before the arrival:
{blocks}

"""

FIRST_FIGHT = """\
The game begins with a fight the group chose: {path}, {place}. What its "starts when" \
says has come true by then.
{encounter}
Until then the party has read and found nothing here, whatever lies between the \
entrance and this fight. After the fight, the scene goes on at the location.

"""

FIGHT_PLACES = {
    "area": "in the area it is listed under below",
    "on_the_way": "on the way to the location, before the party arrives",
    "leaving": "as the party leaves the location",
}

OPENING = """\
The party has just been entered, and nobody has declared anything yet.

First write your plan with update_plan. Decide in it what the adventure leaves open \
and the players must not know yet.

If your instructions name, by its path, a fight the game begins with, open with that: \
set it in one short passage, with where the party is and what comes at it. Reveal \
nothing, except the read-aloud block of the area the fight is in, if it fits. Then call \
start_encounter with the fight's path, and end by asking every player for initiative.

Otherwise open the scene. If the adventure's text has an introduction, reveal all its \
blocks first, in their order. Then, if it has an arrival with a read-aloud block that fits, reveal \
that one; otherwise set the scene in your own words, from what you know of \
the place and of how the party comes to be there. Do not say or decide what the \
characters do, and do not start a fight yet. End by asking the group what they do.\
"""


def system_prompt(
    language: Language, adventure: AdventureRepository, game: Game, places: Sequence[Location]
) -> str:
    """What the dungeon master is told of a game that plays at `places`, or of the built-in fight.

    The first place is the one the game began at.
    """
    if not places:
        return fight_prompt(language, adventure)
    introduction = adventure.manifest().introduction if game.from_beginning else ()
    first, *others = places
    quest = adventure.quest(game.quest) if game.quest else None
    return scene_prompt(language, adventure, first, introduction, game.encounter, others, quest)


def fight_prompt(language: Language, adventure: AdventureRepository) -> str:
    """The system prompt for iteration 001's built-in fight."""
    setup = adventure.encounter_setup(ITERATION_001)
    opponent = adventure.monster(setup.opponent_id)
    return GAME.format(language=LANGUAGE_NAMES[language]) + FIGHT.format(
        opponent_id=setup.opponent_id,
        premise=setup.premise,
        opponent_name=opponent.name,
        attacks=", ".join(a.name for a in opponent.attacks),
    )


def scene_prompt(
    language: Language,
    adventure: AdventureRepository,
    location: Location,
    introduction: tuple[ReadAloud, ...] = (),
    encounter: str | None = None,
    others: Sequence[Location] = (),
    quest: Quest | None = None,
) -> str:
    """The system prompt for a game that begins with a scene at `location` of a package.

    `introduction` is the manifest's, when the session begins the adventure.
    `encounter` is the path of the fight the group chose to begin with. `others`
    are the places the party can travel to. `quest` is the one the group chose; only with one is
    the adventure's background told.
    """
    places = [location, *others]
    beginning = ""
    if introduction:
        blocks = "\n".join(_blocks("introduction", introduction))
        beginning = INTRODUCTION.format(blocks=blocks)
    for fight in fights(location):
        if fight.path == encounter:
            beginning = _first_fight(adventure, fight)
    listed = ", ".join(f"{place.name} (id {place.id})" for place in places)
    return GAME.format(language=LANGUAGE_NAMES[language]) + SCENE.format(
        places=SEVERAL_PLACES.format(listed=listed) if others else ONE_PLACE,
        quest=describe_quest(adventure, quest, places) if quest else "",
        beginning=beginning,
        locations="\n\n\n".join(
            describe_location(adventure, place, reached=bool(others)) for place in places
        ),
        to_show=_to_show(adventure, places) + _tables(adventure, places),
    )


def describe_quest(
    adventure: AdventureRepository, quest: Quest, places: Sequence[Location]
) -> str:
    """The quest as the dungeon master reads it, with the adventure's background.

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
            f"Handout {handout.id}, {handout.name}: «{_text(handout.text)}» Call reveal with its "
            "id when the characters read or receive it, before you narrate what it says."
        )
    lines += _prose("Objective", quest.objective)
    lines += _prose("Reward", quest.reward)
    lines += _prose("Notes", quest.gm_notes)
    lines += _prose("Background of the adventure", adventure.manifest().background)
    return QUEST.format(name=quest.name, id=quest.id, told="\n".join(lines))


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
    lines += _prose("Overview", location.overview)
    lines += _features(location.features)
    if location.travel and reached:
        lines += _prose("The way there, after travel", location.travel.gm_notes)
        for encounter in location.travel.encounters:
            told = _encounter(adventure, f"{location.id}/{encounter.id}", encounter)
            lines.append(f"On the way there: {told}")
    if location.arrival:
        lines.append("Arrival:")
        lines += _blocks(f"{location.id}", location.arrival.read_aloud)
        lines += _prose("Notes", location.arrival.gm_notes)
    for exit in location.exits:
        direction = f" ({exit.direction})" if exit.direction else ""
        lines.append(f"Exit to {exit.to}{direction}: {_text(exit.gm_notes)}".rstrip(": "))
    lines += _prose("When the party leaves", location.leaving)
    for encounter in location.leaving_encounters:
        told = _encounter(adventure, f"{location.id}/{encounter.id}", encounter)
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
        lines += _blocks(prefix, area.read_aloud) or [
            "No read-aloud block: describe it from its notes."
        ]
        lines += _prose("Notes", area.gm_notes)
        lines += _features(area.features)
        for secret in area.secrets:
            check = f" Found with: {_check(secret.check)}." if secret.check else ""
            lines.append(f"Secret {prefix}/{secret.id}: {_text(secret.gm_notes)}{check}")
            lines += _blocks(f"{prefix}/{secret.id}", secret.on_discovery, "  On discovery, ")
        for encounter in area.encounters:
            lines.append(_encounter(adventure, f"{prefix}/{encounter.id}", encounter))
        for npc_id in area.npcs:
            lines += _person("Person here", adventure.npc(npc_id))
        for treasure in area.treasure:
            lines += _prose("Treasure", treasure.text)
    return "\n".join(lines)


def _person(heading: str, npc: Npc) -> list[str]:
    role = f", {npc.role}" if npc.role else ""
    return [
        f"{heading}: {npc.name}{role} (id {npc.id}).",
        *_prose("  Appearance", npc.appearance),
        *_prose("  Manner", npc.roleplaying),
        *_prose("  Knows", npc.knows),
    ]


def _to_show(adventure: AdventureRepository, places: Sequence[Location]) -> str:
    listed = [
        f"- {item.id}: handout, {item.name}"
        if isinstance(item, Handout)
        else f"- {item.id}: {item.kind}, {item.caption or 'without a caption'}"
        for item in showable(adventure, places)
    ]
    return TO_SHOW.format(listed="\n".join(listed)) if listed else ""


def _tables(adventure: AdventureRepository, places: Sequence[Location]) -> str:
    """The tables of the places, without their rows, and where each can be rolled on."""
    listed = []
    for id in dict.fromkeys(id for place in places for id in place.tables):
        table = adventure.table(id)
        at = ", ".join(place.name for place in places if id in place.tables)
        where = f" Only at {at}." if len(places) > 1 else ""
        once = " Each row comes up once in the game." if table.each_row_once else ""
        listed.append(f"- {id}: {table.name}.{where}{once} {_text(table.gm_notes)}".rstrip())
    return TABLES.format(listed="\n".join(listed)) if listed else ""


def _text(prose: tuple[str, ...]) -> str:
    return " ".join(prose)


def _prose(heading: str, prose: tuple[str, ...]) -> list[str]:
    return [f"{heading}: {_text(prose)}"] if prose else []


def _blocks(prefix: str, blocks: tuple[ReadAloud, ...], lead: str = "") -> list[str]:
    lines = []
    for block in blocks:
        when = f" (when: {_text(block.when)})" if block.when else ""
        lines.append(f"{lead}read-aloud block {prefix}/{block.id}{when}: «{_text(block.text)}»")
    return lines


def _features(features) -> list[str]:
    lines = []
    for feature in features:
        checks = "".join(f" Check: {_check(c)}." for c in feature.checks)
        lines.append(f"Feature, {feature.name}: {_text(feature.gm_notes)}{checks}".rstrip(": "))
    return lines


def _check(check: Check) -> str:
    ability = check.ability.capitalize()
    if check.save:
        return f"{ability} saving throw DC {check.dc}"
    if check.skill:
        return f"{ability} ({check.skill.replace('-', ' ').title()}) check DC {check.dc}"
    return f"{ability} check DC {check.dc}"


def _first_fight(adventure: AdventureRepository, fight: Nested) -> str:
    place = fight_place(fight)
    travel = fight.location.travel
    way = _prose("The way there", travel.gm_notes) if place == "on_the_way" else []
    return FIRST_FIGHT.format(
        path=fight.path,
        place=FIGHT_PLACES[place],
        encounter="\n".join([*way, _encounter(adventure, fight.path, fight.item)]),
    )


def _encounter(adventure: AdventureRepository, path: str, encounter: EncounterContent) -> str:
    opponents = ", ".join(_opponent(adventure, o) for o in encounter.opponents)
    trigger = f" Starts when: {_text(encounter.trigger)}" if encounter.trigger else ""
    notes = f" {_text(encounter.gm_notes)}" if encounter.gm_notes else ""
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


RECAP = """\
This game is already under way, and you do not remember it. Here is all of it: what \
has been said, what you kept behind the screen, and how things stand. Carry on from \
there. Do not begin again, do not sum it up for the players unless they ask, and do \
not contradict it.

The story so far, as the table read it:
{story}

{hidden}

Now the game goes on.\
"""

NO_PLAN = "You had written no plan. Write one now with update_plan."


def recap(story: Sequence[StoryEvent], state: SessionState) -> str:
    """The game so far, for an agent session that has no memory of it (ADR-0009).

    It stands before a turn's prompt, which lists the opponents of a running fight.
    """
    hidden = [f"Your plan: {state.plan}" if state.plan else NO_PLAN]
    if state.revealed:
        hidden.append(f"Already revealed: {', '.join(state.revealed)}.")
    if state.people:
        people = [
            f'{p.id} (known only as "{p.known_as}")' if p.known_as else p.id for p in state.people
        ]
        hidden.append(f"Already introduced: {', '.join(people)}.")
    if state.entered:
        hidden.append(f"Areas the party has been in: {', '.join(state.entered)}.")
    for name in dict.fromkeys(d.table.name for d in state.drawn):
        rows = " ".join(f"«{_text(d.row.text)}»" for d in state.drawn if d.table.name == name)
        hidden.append(f"Already come up on the table {name}: {rows}")
    if state.encounter is not None and state.encounter.outcome is None:
        hidden += ["The fight that is running:", *_fight(state, state.encounter)]
    return RECAP.format(
        story="\n".join(_told(event) for event in story),
        hidden="\n".join(hidden),
    )


def _told(event: StoryEvent) -> str:
    match event:
        case TurnStarted(action=None):
            return "\n[You open the scene.]"
        case TurnStarted(action=DeclaredAction() as action, speaker=speaker):
            return f"\n{_declared(action, speaker)}"
        case NarrationDelta(text=text):
            return f"You: {text}"
        case ReadAloudRevealed(path=path, text=text):
            return f"Read aloud, {path}: «{_text(tuple(text))}»"
        case Shown(id=id, name=name, text=text, caption=caption):
            return f"Shown, {id}: {name or caption or 'a picture'}. {_text(tuple(text))}".rstrip()
        case TableError():
            return "[This turn broke off here.]"
        case TurnFinished():
            return ""


def _fight(state: SessionState, encounter: Encounter) -> list[str]:
    """What a turn's prompt does not say of a running fight.

    The order, the initiative, and what `start_encounter` told of the monsters.
    """
    monsters = {o.monster.id: o.monster for o in state.opponents}.values()
    return [*_order(state, encounter), *(_in_words(monster) for monster in monsters)]


def _in_words(monster: Monster) -> str:
    told = in_words(monster)
    lines = [f"Size: {told.pop('size')}."]
    lines += _prose("Description", tuple(told.pop("description", ())))
    if languages := told.pop("languages", None):
        lines.append(f"Languages: {', '.join(languages)}.")
    lines += [f"{name}: {text}" for part in told.values() for name, text in part.items()]
    attacks = ", ".join(attack.name for attack in monster.attacks) or "none"
    lines.append(f"Attacks for opponent_attack: {attacks}; {monster.attacks_per_turn} per turn.")
    return f"{monster.name}, for you alone: {' '.join(lines)}"


def _order(state: SessionState, encounter: Encounter) -> list[str]:
    if encounter.turn_order:
        return [f"Turn order: {', '.join(c.name for c in encounter.turn_order)}."]
    rolled = ", ".join(f"{o.name} {o.initiative.total}" for o in state.opponents)
    reported = ", ".join(f"{id} {e.total}" for id, e in state.initiative.items())
    return [
        f"Initiative the opponents rolled: {rolled}.",
        f"Initiative reported so far: {reported or 'none'}.",
    ]


def turn_prompt(
    action: DeclaredAction | None,
    party: list[Character],
    encounter: Encounter | None,
    people: Sequence[Acquaintance] = (),
    location: Location | None = None,
    area: str | None = None,
    opponents: Sequence[OpponentState] = (),
    quests: Sequence[tuple[Quest, QuestState | None]] = (),
    played: Mapping[str, Outcome] | None = None,
) -> str:
    """The declared action, or the opening, with how things stand right now.

    What the table sees, and the opponents' numbers, which it does not.
    """
    speaker = next((c.name for c in party if action and c.id == action.character_id), None)
    lines = [_declared(action, speaker) if action else OPENING, "", "The party now:"]
    for c in party:
        temporary = f" +{c.temporary_hit_points} temporary" if c.temporary_hit_points else ""
        conditions = f", {', '.join(c.conditions)}" if c.conditions else ""
        lines.append(
            f"- {c.name} (id {c.id}), {c.character_class} {c.level}: "
            f"{c.current_hit_points}/{c.max_hit_points} HP{temporary}{conditions}"
        )
    if not party:
        lines.append("- nobody has been entered yet")
    if encounter is None:
        lines.append("\nNo fight has started.")
    elif encounter.outcome:
        lines.append(f"\nThe fight has ended: {encounter.outcome}.")
    else:
        lines += _opponents(opponents)
        if encounter.round == 0:
            lines.append("\nThe fight has started; the turn order is not fixed yet.")
        else:
            acting = encounter.turn_order[encounter.current_turn or 0].name
            lines.append(f"\nRound {encounter.round}, {acting}'s turn. {UNTIL_END_TURN}")
    if nameless := [f'{p.id} as "{p.known_as}"' for p in people if p.known_as]:
        lines.append(
            f"\nOn the players' screen without their name: {', '.join(nameless)}. If the party "
            "knows the name, or learns it in this turn, call introduce_person without known_as."
        )
    if location is not None:
        lines.append(f"\nThe party is at {location.name} (id {location.id}).")
    if location is not None and location.areas:
        lines.append(f"\n{_whereabouts(area)}")
    if location is not None and (over := _played(location, played or {})):
        lines.append(f"\n{over}")
    for quest, stands in quests:
        lines.append(f"\nThe quest {quest.name} (id {quest.id}): {QUEST_STANDS[stands]}")
    return "\n".join(lines)


ENDED: dict[Outcome, str] = {
    "opponent_defeated": "its opponents were defeated",
    "opponent_fled": "its opponents fled",
    "party_fled": "the party fled",
    "party_defeated": "the party was defeated",
    "parley": "it ended with words",
}


def _played(location: Location, played: Mapping[str, Outcome]) -> str | None:
    """The encounters of the location that were played, and how each ended."""
    ended = [
        f"{path} ({ENDED[outcome]})"
        for path, outcome in played.items()
        if path.startswith(f"{location.id}/")
    ]
    if not ended:
        return None
    return (
        f"Encounters already played here: {', '.join(ended)}. Do not repeat one only because "
        "the party passes by."
    )


QUEST_STANDS: dict[QuestState | None, str] = {
    None: "the party has not accepted it yet. If it does in this turn, call update_quest with "
    "accepted.",
    "accepted": "accepted. If in this turn its objective is met and its reward settled, call "
    "update_quest with completed.",
    "completed": "completed. The game goes on for as long as the group wants to.",
}


UNTIL_END_TURN = (
    "It goes on until you call end_turn. When it is done, call end_turn and play every opponent "
    "that follows in this same answer, until a character acts. Never stop at saying that an "
    "opponent acts next."
)


def _opponents(opponents: Sequence[OpponentState]) -> list[str]:
    """The opponents of a running fight, so that the dungeon master need not count from memory."""
    standing = sum(o.standing for o in opponents)
    lines = [
        f"\nThe opponents, {standing} of {len(opponents)} still standing. "
        "Their numbers are for you alone, never for the players:"
    ]
    for o in opponents:
        attacks = f", attacks made this turn: {o.attacks_this_turn}" if o.attacks_this_turn else ""
        conditions = f", {', '.join(o.conditions)}" if o.conditions else ""
        disguise = f", in disguise, really {o.monster.name}" if o.seen_as else ""
        size = f", now {o.size}" if o.size != o.monster.size else ""
        stands = "down" if o.down else "has left the fight" if o.left else "standing"
        lines.append(
            f"- {o.name} (id {o.id}){disguise}: {stands}, "
            f"{o.current_hit_points}/{o.monster.hit_points} HP{size}{conditions}{attacks}"
        )
    if any(o.seen_as for o in opponents):
        lines.append(
            "Who is in disguise is for you alone too, until you call opponent_shows_itself."
        )
    return lines


def _whereabouts(area: str | None) -> str:
    if area is None:
        return (
            "The players' map does not show yet where the party is. As soon as it is in one of "
            "the areas, call enter_area with the area's path."
        )
    return (
        f"On the players' map, the party is in {area}. If it goes into another area in this "
        "turn, call enter_area with that area's path."
    )


def _declared(action: DeclaredAction, speaker: str | None) -> str:
    return f"{speaker or 'The table'} declares: {action.text}"

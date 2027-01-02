"""The dungeon master's tool surface: every tool, its arguments and its handler.

The names and meanings are docs/domain/combat.md's. Which tools change state
is not declared here: the `ToolBox` compares the state before and after every
call, so a handler cannot change the party without the table hearing of it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import handlers, schemas
from .context import ToolContext
from .result import ToolResult


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    arguments: type[schemas.Arguments]
    handler: Callable[[ToolContext, Any], ToolResult]
    long_result: bool = False
    """Whether its result can hold the text of whole places, which has to arrive uncut."""


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "start_encounter",
        "Start the encounter against the named opponent. The code rolls the opponent's initiative.",
        schemas.StartEncounter,
        handlers.start_encounter,
    ),
    ToolSpec(
        "record_initiative",
        "Record a character's initiative total and Dexterity modifier, as the player reported them. "
        "One call per character.",
        schemas.RecordInitiative,
        handlers.record_initiative,
    ),
    ToolSpec(
        "resolve_player_attack",
        "Resolve a character's attack against the opponent from the reported total. "
        "Returns hit, miss or critical hit. Ask for damage only on a hit.",
        schemas.ResolvePlayerAttack,
        handlers.resolve_player_attack,
    ),
    ToolSpec(
        "opponent_saving_throw",
        "Roll the opponent's saving throw against the DC a player named. Returns success or failure.",
        schemas.OpponentSavingThrow,
        handlers.opponent_saving_throw,
    ),
    ToolSpec(
        "opponent_attack",
        "Make one of the opponent's attacks against a character. The code rolls, compares "
        "with the character's armour class and applies the damage. One call per attack, also "
        "when it deals damage of several types: the result names each part.",
        schemas.OpponentAttack,
        handlers.opponent_attack,
    ),
    ToolSpec(
        "apply_damage",
        "Apply damage a player reported to the opponent or a character.",
        schemas.ApplyDamage,
        handlers.apply_damage,
    ),
    ToolSpec(
        "effect_damage",
        "Roll the damage of an effect that has no attack roll, and apply it: a trap, a hazard, "
        "an opponent's spell or breath. One call and one roll for everyone it reaches, in a "
        "fight or outside one. Have the saving throws made first.",
        schemas.EffectDamage,
        handlers.effect_damage,
    ),
    ToolSpec(
        "heal",
        "Heal a character by the amount the player reported. Never above the maximum.",
        schemas.Heal,
        handlers.heal,
    ),
    ToolSpec(
        "set_temporary_hit_points",
        "Give a character temporary hit points. The higher of old and new is kept.",
        schemas.SetTemporaryHitPoints,
        handlers.set_temporary_hit_points,
    ),
    ToolSpec(
        "add_condition",
        "Give the opponent or a character a condition.",
        schemas.AddCondition,
        handlers.add_condition,
    ),
    ToolSpec(
        "remove_condition",
        "Remove a condition from the opponent or a character.",
        schemas.RemoveCondition,
        handlers.remove_condition,
    ),
    ToolSpec(
        "end_turn",
        "End the current combatant's turn. The next one in the order acts.",
        schemas.EndTurn,
        handlers.end_turn,
    ),
    ToolSpec(
        "opponent_leaves",
        "Take one opponent out of a fight that goes on: it has fled, surrendered or been driven "
        "off. It takes no more turns and cannot be attacked. Refused for one that is down.",
        schemas.OpponentLeaves,
        handlers.opponent_leaves,
    ),
    ToolSpec(
        "opponent_shows_itself",
        "End an opponent's disguise when it changes shape or is found out. The players' screen "
        "then has its real name and picture. Its id stays the same. Refused for one that is not "
        "in disguise.",
        schemas.OpponentShowsItself,
        handlers.opponent_shows_itself,
    ),
    ToolSpec(
        "opponent_splits",
        "Split an opponent in two, when its stat block says that it does. Each of the two has "
        "half its hit points and is one size smaller. The second one acts right behind the "
        "first. Returns the ids of both.",
        schemas.OpponentSplits,
        handlers.opponent_splits,
    ),
    ToolSpec(
        "end_encounter",
        "End the encounter with an outcome. Refused when the outcome contradicts the state.",
        schemas.EndEncounter,
        handlers.end_encounter,
    ),
    ToolSpec(
        "reveal",
        "Reveal a secret the party has discovered, or a read-aloud block you read to them, or "
        "show them a handout or a picture. "
        "Returns the text that may now reach the table. Refused for anything already revealed.",
        schemas.Reveal,
        handlers.reveal,
    ),
    ToolSpec(
        "introduce_person",
        "Put a person of the adventure on the players' screen, with their picture, as soon as the "
        "party meets them: with known_as while it does not know their name, and once more without "
        "it when it learns the name. Refused for someone the party knows by name.",
        schemas.IntroducePerson,
        handlers.introduce_person,
    ),
    ToolSpec(
        "enter_area",
        "Record that the party goes into an area, a known one again included. The players' map "
        "then shows the area with its name, and that they are there.",
        schemas.EnterArea,
        handlers.enter_area,
    ),
    ToolSpec(
        "travel",
        "Move the party to another place of this game, when it sets out. From then on it counts "
        "as being there: first on the way, then arriving. Play what the place it leaves says of "
        "leaving before you call it. Refused while a fight is running.",
        schemas.Travel,
        handlers.travel,
    ),
    ToolSpec(
        "update_quest",
        "Record that the party has accepted a quest of this game, or completed it. The "
        "players' screen then shows the quest by its name, and how it stands. Refused for a step "
        "back, and for completing a quest that was not accepted. When completing one makes "
        "others available, returns those, with the places they add to the game.",
        schemas.UpdateQuest,
        handlers.update_quest,
        long_result=True,
    ),
    ToolSpec(
        "roll_on_table",
        "Roll on one of the location's tables, anew for each person asked for news. The code "
        "rolls, and passes over rows that have already come up where each comes up only once. "
        "Returns the row, for you alone. Refused when no row is left.",
        schemas.RollOnTable,
        handlers.roll_on_table,
    ),
    ToolSpec(
        "update_plan",
        "Write down your current plan. It is shown only in the game master view, never to the table.",
        schemas.UpdatePlan,
        handlers.update_plan,
    ),
)

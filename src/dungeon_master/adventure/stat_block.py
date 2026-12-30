"""What a stat block says in words, for whoever plays the creature.

The numbers the rules core works with are not here, but the printed texts name some of them
too: all of it is for the dungeon master alone.
"""

from typing import Any

from .models import Monster


def in_words(monster: Monster) -> dict[str, Any]:
    """Its size, description, languages, traits, actions and reactions, as far as it has them."""
    told = {
        "size": monster.size,
        "description": list(monster.description),
        "languages": list(monster.languages),
        "traits": _named(monster.traits),
        "actions": _named(monster.actions),
        "reactions": _named(monster.reactions),
    }
    return {part: said for part, said in told.items() if said}


def _named(parts) -> dict[str, str]:
    return {part.name: " ".join(part.text) for part in parts}

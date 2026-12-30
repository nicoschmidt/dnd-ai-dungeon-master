"""An opponent in disguise, until it shows itself (#161).

On `old-mill/a4/nest` of the example package in `tests/fixtures/the-old-mill/` (original
content): two Mill Rats and a Rat Keeper who is seen as a third, with fixed dice.
"""

import json
import shutil
from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from images import give_a_portrait
from table_client import client, frames

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.journal import Journal, OpponentUpdated, StateEvent
from dungeon_master.orchestration.prompt import recap, scene_prompt, turn_prompt
from dungeon_master.rules.dice import shuffled
from dungeon_master.saves.game import CannotContinue, SavedState, restore, snapshot
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
NEST = "old-mill/a4/nest"
BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}
KEEPER_FIRST = (0, 1)
"""The draws that put the Rat Keeper before the two rats it is listed after."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    package = tmp_path / "adventures" / "mill"
    shutil.copytree(EXAMPLE, package)
    return package


class Fight:
    """The nest, with the Rat Keeper drawn as the first of the three."""

    def __init__(self, adventure=ADVENTURE, order=KEEPER_FIRST, **start) -> None:
        self.adventure = adventure
        self.published: list = []
        self.journal = Journal("test")
        self.dice = FixedDice(*order, 10, 10, 10)
        self.state = SessionState(
            party=[Character(id="brann", **BRANN, current_hit_points=28)], location="old-mill"
        )
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=adventure,
            dice=self.dice,
            journal=self.journal,
        )
        self.started = self.call("start_encounter", **(start or {"encounter": NEST}))
        assert self.started.ok, self.started.reason

    def call(self, tool: str, **arguments):
        return self.tools.call(tool, arguments)

    def fix_the_order(self) -> None:
        self.call("record_initiative", character_id="brann", total=20, dexterity_modifier=1)

    def show(self, id: str = "mill-rat-1"):
        return self.call("opponent_shows_itself", opponent_id=id)

    def sent(self) -> str:
        """Everything the table was sent."""
        return "".join(event.model_dump_json() for event in self.published)

    def names(self) -> list[str]:
        return [o.name for o in self.state.encounter.opponents]

    def order(self) -> list[str]:
        return [c.name for c in self.state.encounter.turn_order]


def tells(text: str) -> bool:
    return "rat-keeper" in text.lower() or "rat keeper" in text.lower()


# Before it shows itself.


def test_the_table_has_it_as_what_it_looks_like(package: Path) -> None:
    portraits = [give_a_portrait(package, f"monsters/{id}") for id in ("mill-rat", "rat-keeper")]
    fight = Fight(FileSystemAdventureRepository(package))
    fight.fix_the_order()
    fight.call("apply_damage", target="mill-rat-1", amount=3, damage_type="slashing")

    opponents = fight.state.encounter.opponents
    assert [(o.id, o.name) for o in opponents] == [
        ("mill-rat-1", "Mill Rat 1"),
        ("mill-rat-2", "Mill Rat 2"),
        ("mill-rat-3", "Mill Rat 3"),
    ]
    assert {o.portrait for o in opponents} == {portraits[0]}
    assert sorted(fight.order()) == ["Brann", "Mill Rat 1", "Mill Rat 2", "Mill Rat 3"]
    assert not tells(fight.sent())


@pytest.mark.parametrize(
    ("order", "place"),
    [((0, 1), 0), ((1, 0), 0), ((0, 0), 1), ((1, 1), 1), ((2, 0), 2), ((2, 1), 2)],
)
def test_its_place_and_number_are_drawn(order: tuple[int, int], place: int) -> None:
    fight = Fight(order=order)

    really = [o["really"] for o in fight.started.data["opponents"]]
    assert really.index("rat-keeper") == place
    assert really.count("mill-rat") == 2
    assert fight.dice.unused == []


def test_every_order_can_be_drawn() -> None:
    drawn = {tuple(shuffled(FixedDice(a, b), "xyz")) for a in range(3) for b in range(2)}

    assert len(drawn) == 6


def test_without_a_disguise_nothing_is_drawn() -> None:
    fight = Fight(order=(), opponents=[{"monster": "mill-rat", "count": 3}])

    assert fight.dice.unused == []
    assert all("really" not in o for o in fight.started.data["opponents"])
    assert "disguise" not in fight.started.data["note"]


def test_a_fight_put_together_by_the_dungeon_master_can_have_one() -> None:
    disguised = {"monster": "rat-keeper", "seen_as": "mill-rat"}
    fight = Fight(order=(), opponents=[disguised, {"monster": "villager"}])

    assert fight.names() == ["Mill Rat", "Villager"]
    assert fight.state.opponents[0].monster.id == "rat-keeper"
    assert not tells(fight.sent())


def test_it_fights_with_its_own_numbers() -> None:
    fight = Fight()
    fight.fix_the_order()

    attack = {"character_id": "brann", "total": 11}
    hit = fight.call("resolve_player_attack", **attack, opponent_id="mill-rat-1")
    missed = fight.call("resolve_player_attack", **attack, opponent_id="mill-rat-2")

    assert (hit.data["target"], hit.data["outcome"]) == ("Mill Rat 1", "hit")
    assert missed.data["outcome"] == "miss"


def test_the_dungeon_master_knows_and_keeps_it_to_itself() -> None:
    fight = Fight()
    prompt = turn_prompt(
        None, fight.state.party, fight.state.encounter, opponents=fight.state.opponents
    )
    scene = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert "Keep that to yourself" in fight.started.data["note"]
    assert set(fight.started.data["monsters"]) == {"mill-rat", "rat-keeper"}
    assert "- Mill Rat 1 (id mill-rat-1), in disguise, really Rat Keeper: standing" in prompt
    assert "- Mill Rat 2 (id mill-rat-2): standing" in prompt
    assert "Who is in disguise is for you alone too" in prompt
    assert (
        "1 × Rat Keeper (monster id rat-keeper), in disguise, seen as Mill Rat "
        "(monster id mill-rat)" in scene
    )
    assert "call opponent_shows_itself and tell the change in the fiction in the same" in scene
    assert "Changing shape costs what its stat block says" in scene


def test_the_game_master_view_has_both() -> None:
    fight = Fight()
    fight.show()

    events = [r.event for r in fight.journal.records if isinstance(r, StateEvent)]
    first = [
        (e.opponent.name, e.opponent.seen_as)
        for e in events
        if isinstance(e, OpponentUpdated) and e.opponent.id == "mill-rat-1"
    ]
    assert first == [("Rat Keeper", "Mill Rat 1"), ("Rat Keeper", None)]


# When it does.


def test_it_shows_itself_under_its_own_name_and_keeps_its_id(package: Path) -> None:
    portrait = give_a_portrait(package, "monsters/rat-keeper")
    fight = Fight(FileSystemAdventureRepository(package))
    fight.fix_the_order()

    shown = fight.show()

    assert shown.ok, shown.reason
    assert (shown.data["looked_like"], shown.data["shown_as"]) == ("Mill Rat 1", "Rat Keeper")
    assert shown.data["picture_shown"] is True
    assert "Tell the change in this same answer" in shown.data["note"]
    assert "It is still Brann's turn." in shown.data["note"]
    first = fight.state.encounter.opponents[0]
    assert (first.id, first.name, first.portrait) == ("mill-rat-1", "Rat Keeper", portrait)
    assert sorted(fight.order()) == ["Brann", "Mill Rat 2", "Mill Rat 3", "Rat Keeper"]
    assert [event.type for event in fight.published][-1] == "encounter_updated"


def test_it_is_refused_for_one_that_is_not_in_disguise() -> None:
    fight = Fight()
    before = len(fight.published)

    rat = fight.show("mill-rat-2")
    fight.show()
    again = fight.show()

    assert (rat.ok, again.ok) == (False, False)
    assert rat.reason == "Mill Rat 2 is not in disguise: the players already see what it is."
    assert again.reason.startswith("Rat Keeper is not in disguise")
    assert len(fight.published) == before + 1


def test_a_creature_that_falls_can_change_back() -> None:
    fight = Fight()
    fight.fix_the_order()
    fight.call("apply_damage", target="mill-rat-1", amount=9, damage_type="slashing")

    assert fight.show().ok
    first = fight.state.encounter.opponents[0]
    assert (first.name, first.down) == ("Rat Keeper", True)


def test_a_number_never_tells_that_more_are_in_disguise() -> None:
    keepers = {"monster": "rat-keeper", "count": 3, "seen_as": "mill-rat"}
    fight = Fight(order=(), opponents=[keepers])

    names = []
    for id in ("mill-rat-2", "mill-rat-1", "mill-rat-3"):
        fight.show(id)
        names.append(fight.names())

    assert names == [
        ["Mill Rat 1", "Rat Keeper", "Mill Rat 3"],
        ["Rat Keeper 2", "Rat Keeper", "Mill Rat 3"],
        ["Rat Keeper 2", "Rat Keeper", "Rat Keeper 3"],
    ]


def test_a_person_in_disguise_is_met_when_they_show_themselves(package: Path) -> None:
    """The people the party has met are on the players' screen too."""
    file = package / "npcs" / "miller-tobin.json"
    file.write_text(json.dumps(json.loads(file.read_text()) | {"stat_block": "rat-keeper"}))
    mill = package / "locations" / "old-mill.json"
    location = json.loads(mill.read_text())
    location["areas"][3]["npcs"] = ["miller-tobin"]
    mill.write_text(json.dumps(location))
    fight = Fight(FileSystemAdventureRepository(package))

    fight.call("introduce_person", person_id="miller-tobin")
    assert fight.names() == ["Mill Rat 1", "Mill Rat 2", "Mill Rat 3"]
    fight.show()

    assert fight.names() == ["Tobin", "Mill Rat 2", "Mill Rat 3"]

    unknown = Fight(FileSystemAdventureRepository(package))
    assert unknown.state.people == []
    unknown.show()
    assert [p.known_as for p in unknown.state.people] == ["Rat Keeper"]


# Saved and continued.


@pytest.mark.parametrize("shown", [False, True])
def test_a_saved_fight_keeps_who_is_in_disguise(shown: bool) -> None:
    fight = Fight()
    if shown:
        fight.show()

    saved = SavedState.model_validate_json(snapshot(fight.state).model_dump_json())
    state = restore(saved, ADVENTURE)

    assert state == fight.state
    prompt = recap([], state) + turn_prompt(
        None, state.party, state.encounter, opponents=state.opponents
    )
    assert ("in disguise, really Rat Keeper" in prompt) is not shown


def test_a_fight_saved_before_disguises_has_none() -> None:
    raw = json.loads(snapshot(Fight().state).model_dump_json())
    for opponent in raw["opponents"]:
        del opponent["seen_as"]

    assert [o.seen_as for o in restore(SavedState.model_validate(raw), ADVENTURE).opponents] == [
        None
    ] * 3


def test_a_running_fight_needs_what_it_is_seen_as(package: Path) -> None:
    raw = json.loads(snapshot(Fight().state).model_dump_json())
    raw["opponents"][0]["seen_as"] = "owlbear"

    with pytest.raises(CannotContinue):
        restore(SavedState.model_validate(raw), ADVENTURE)


async def test_nothing_a_page_can_ask_for_tells_it_before(package: Path) -> None:
    portrait = give_a_portrait(package, "monsters/rat-keeper")
    settings = Settings(
        adventures_dir=package.parent,
        language="en",
        journal_dir=package.parent.parent / "journal",
        saves_dir=package.parent.parent / "saves",
    )

    def app(*turns):
        master = ScriptedScene(*turns)
        return create_app(Path("no-build"), lambda prompt: master, settings=settings)

    async def turn(http, app, text: str) -> None:
        response = await http.post("/api/session/actions", json={"text": text})
        assert response.status_code == 202
        await app.state.table.session.turns.wait()

    async def stream(http, app) -> str:
        await app.state.table.close()
        return "".join(f["data"] for f in frames((await http.get("/api/session/stream")).text))

    first = app((Say("The loft."),), (Call("start_encounter", {"encounter": NEST}), Say("Rats!")))
    start = {"adventure": "mill", "scene": "old-mill", "party": {"characters": [BRANN]}}
    async with client(first) as http:
        assert (await http.post("/api/session", json=start)).status_code == 204
        await first.state.table.session.turns.wait()
        await turn(http, first, "I search the bed")
        [id] = [o.id for o in first.state.table.session.state.opponents if o.seen_as]
        assert (await http.get(f"/api/session/assets/{portrait}")).status_code == 404
        assert not tells(await stream(http, first))

    second = app((Call("opponent_shows_itself", {"opponent_id": id}), Say("It stands up.")))
    async with client(second) as http:
        [game] = (await http.get("/api/start")).json()["games"]
        await http.post("/api/session/resume", json={"game": game["id"]})
        assert not tells(
            "".join(e.model_dump_json() for e in second.state.table.session.events.events)
        )
        await turn(http, second, "I hit one, 17")
        assert (await http.get(f"/api/session/assets/{portrait}")).status_code == 200
        assert tells(await stream(http, second))

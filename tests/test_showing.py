"""Showing handouts, pictures and portraits (#131, #132, ADR-0003).

What the table gets, and what it never does.

On the example package in `tests/fixtures/the-old-mill/` (original content),
with pictures this file generates.
"""

import json
import shutil
import struct
import zlib
from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from fastapi import FastAPI
from table_client import client, frames

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.journal import Journal
from dungeon_master.orchestration.prompt import recap, scene_prompt, turn_prompt
from dungeon_master.saves.game import restore, snapshot
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
NOTICE = json.loads((EXAMPLE / "handouts" / "notice-old-mill.json").read_text())
BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}


def png() -> bytes:
    """One grey pixel."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        checked = kind + data
        return struct.pack(">I", len(data)) + checked + struct.pack(">I", zlib.crc32(checked))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixel = zlib.compress(b"\x00\x80")
    chunks = chunk(b"IHDR", header) + chunk(b"IDAT", pixel) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + chunks


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    package = tmp_path / "adventures" / "mill"
    shutil.copytree(EXAMPLE, package)
    return package


def give_the_notice_a_picture(package: Path, visibility: str) -> None:
    """A picture of the handout's own id: ids are unique only within a kind."""
    directory = package / "assets" / "art"
    (directory / "notice-old-mill.png").write_bytes(png())
    entry = {
        "id": "notice-old-mill",
        "file": "notice-old-mill.png",
        "kind": "handout",
        "visibility": visibility,
        "caption": "A torn sheet",
    }
    (directory / "notice-old-mill.json").write_text(json.dumps(entry))
    handout = package / "handouts" / "notice-old-mill.json"
    handout.write_text(json.dumps({**NOTICE, "asset": "notice-old-mill"}))


def give_a_portrait(package: Path, whose: str, visibility: str = "players") -> str:
    """A portrait for `whose` file, such as `npcs/miller-tobin`. Returns its id."""
    file = package / f"{whose}.json"
    portrait = f"{file.stem}-portrait"
    directory = package / "assets" / "portraits"
    directory.mkdir(exist_ok=True)
    (directory / f"{portrait}.png").write_bytes(png())
    entry = {
        "id": portrait,
        "file": f"{portrait}.png",
        "kind": "portrait",
        "visibility": visibility,
        "caption": None,
    }
    (directory / f"{portrait}.json").write_text(json.dumps(entry))
    file.write_text(json.dumps({**json.loads(file.read_text()), "portrait": portrait}))
    return portrait


def toolbox(package: Path) -> tuple[ToolBox, SessionState, list]:
    state, published = SessionState(), []
    tools = ToolBox(
        state,
        published.append,
        adventure=FileSystemAdventureRepository(package),
        dice=FixedDice(10, 10),
        journal=Journal("test"),
    )
    return tools, state, published


# The tool.


def test_a_handout_without_a_picture_is_shown_word_for_word(package: Path) -> None:
    tools, state, published = toolbox(package)

    result = tools.call("reveal", {"path": "notice-old-mill"})

    assert result.data["text"] == NOTICE["text"]
    assert state.revealed == ["notice-old-mill"]
    assert [event.model_dump() for event in published] == [
        {
            "type": "shown",
            "id": "notice-old-mill",
            "name": "Notice on the board",
            "text": NOTICE["text"],
            "image": None,
            "caption": None,
        }
    ]


@pytest.mark.parametrize(
    ("visibility", "image", "caption"),
    [("players", "notice-old-mill", "A torn sheet"), ("gm", None, None)],
)
def test_a_handouts_picture_comes_with_it_unless_it_is_the_dungeon_masters(
    package: Path, visibility: str, image: str | None, caption: str | None
) -> None:
    give_the_notice_a_picture(package, visibility)
    tools, _, published = toolbox(package)

    tools.call("reveal", {"path": "notice-old-mill"})

    (shown,) = published
    assert (shown.name, shown.image, shown.caption) == ("Notice on the board", image, caption)


def test_a_picture_alone_has_its_caption(package: Path) -> None:
    tools, _, published = toolbox(package)

    tools.call("reveal", {"path": "valley-overview"})

    (shown,) = published
    assert (shown.name, shown.text) == (None, [])
    assert (shown.image, shown.caption) == ("valley-overview", "The valley of Crow Creek")


def test_the_dungeon_masters_map_is_refused_and_so_is_showing_twice(package: Path) -> None:
    tools, state, published = toolbox(package)
    for id in ("notice-old-mill", "valley-overview"):
        tools.call("reveal", {"path": id})
    published.clear()

    reasons = [
        tools.call("reveal", {"path": id}).reason
        for id in ("old-mill-map", "notice-old-mill", "valley-overview")
    ]

    assert reasons[0].startswith("'old-mill-map' is for you alone.")
    assert reasons[1:] == [
        "'notice-old-mill' is already revealed.",
        "'valley-overview' is already revealed.",
    ]
    assert (published, state.revealed) == ([], ["notice-old-mill", "valley-overview"])


# The endpoint.


def app_with(package: Path, *turns: tuple) -> FastAPI:
    written = package.parent.parent
    scene = ScriptedScene(*turns)
    return create_app(
        Path("no-build"),
        lambda system_prompt: scene,
        settings=Settings(
            adventures_dir=package.parent,
            journal_dir=written / "journal",
            saves_dir=written / "saves",
        ),
    )


async def start(http, app: FastAPI) -> None:
    start = {"adventure": "mill", "scene": "old-mill", "party": {"characters": [BRANN]}}
    assert (await http.post("/api/session", json=start)).status_code == 204
    await app.state.table.session.turns.wait()


async def asked(http, *ids: str) -> list[tuple[int, bytes]]:
    answers = [await http.get(f"/api/session/assets/{id}") for id in ids]
    return [(answer.status_code, answer.content) for answer in answers]


async def test_an_image_is_served_once_shown_and_every_other_has_the_same_answer(
    package: Path,
) -> None:
    give_the_notice_a_picture(package, "players")
    app = app_with(
        package,
        (Say("What do you do?"),),
        (Call("reveal", {"path": "notice-old-mill"}), Call("reveal", {"path": "old-mill-map"})),
    )

    async with client(app) as http:
        await start(http, app)
        before = await asked(http, "notice-old-mill", "no-such-image")
        await http.post("/api/session/actions", json={"text": "We read the board"})
        await app.state.table.session.turns.wait()
        shown = await http.get("/api/session/assets/notice-old-mill")
        after = await asked(http, "valley-overview", "old-mill-map", "no-such-image")

    assert (shown.status_code, shown.headers["content-type"]) == (200, "image/png")
    assert shown.content == png()
    assert {status for status, _ in before + after} == {404}
    assert len({content for _, content in before + after}) == 1


async def test_a_handouts_hidden_picture_is_not_served_with_it(package: Path) -> None:
    give_the_notice_a_picture(package, "gm")
    app = app_with(package, (Call("reveal", {"path": "notice-old-mill"}),))

    async with client(app) as http:
        await start(http, app)
        ((status, _),) = await asked(http, "notice-old-mill")

    assert status == 404


async def test_what_was_shown_is_there_after_a_reload_and_in_a_continued_game(
    package: Path,
) -> None:
    give_the_notice_a_picture(package, "players")
    first = app_with(package, (Call("reveal", {"path": "notice-old-mill"}), Say("A notice.")))
    async with client(first) as http:
        await start(http, first)
        reloaded = first.state.table.session.events.events

    second = app_with(package)
    async with client(second) as http:
        (game,) = (await http.get("/api/start")).json()["games"]
        assert (
            await http.post("/api/session/resume", json={"game": game["id"]})
        ).status_code == 204
        session = second.state.table.session
        ((status, content),) = await asked(http, "notice-old-mill")
        await second.state.table.close()
        stream = await http.get("/api/session/stream")

    assert "shown" in [event.type for event in reloaded]
    assert "shown" in [frame["event"] for frame in frames(stream.text)]
    assert (status, content) == (200, png())
    told = recap(session.kept.story, session.state)
    assert f"Shown, notice-old-mill: Notice on the board. {' '.join(NOTICE['text'])}" in told


# Portraits of opponents, and the people the party has met.

TOBIN = {"person_id": "miller-tobin"}
TWO_RATS = {"opponents": [{"monster": "mill-rat", "count": 2}]}


@pytest.mark.parametrize(
    ("visibility", "portrait"),
    [("players", "mill-rat-portrait"), ("gm", None), (None, None)],
)
def test_the_opponents_of_a_fight_have_their_monsters_portrait(
    package: Path, visibility: str | None, portrait: str | None
) -> None:
    if visibility:
        give_a_portrait(package, "monsters/mill-rat", visibility)
    tools, state, published = toolbox(package)
    state.party = [Character(id="brann", current_hit_points=28, **BRANN)]

    tools.call("start_encounter", TWO_RATS)
    tools.call("apply_damage", {"target": "mill-rat-1", "amount": 99, "damage_type": "slashing"})

    assert [
        [(o.id, o.down, o.portrait) for o in event.encounter.opponents] for event in published
    ] == [
        [("mill-rat-1", False, portrait), ("mill-rat-2", False, portrait)],
        [("mill-rat-1", True, portrait), ("mill-rat-2", False, portrait)],
    ]


@pytest.mark.parametrize(
    ("visibility", "portrait"),
    [("players", "miller-tobin-portrait"), ("gm", None), (None, None)],
)
def test_someone_introduced_is_known_by_name_and_portrait(
    package: Path, visibility: str | None, portrait: str | None
) -> None:
    if visibility:
        give_a_portrait(package, "npcs/miller-tobin", visibility)
    tools, _, published = toolbox(package)

    result = tools.call("introduce_person", TOBIN)
    tools.call("introduce_person", {"person_id": "mayor-hollin"})

    tobin = {"name": "Tobin", "portrait": portrait}
    hollin = {"name": "Mayor Hollin", "portrait": None}
    assert result.data == {"shown_as": "Tobin", "picture_shown": portrait is not None}
    assert [event.model_dump() for event in published] == [
        {"type": "people_updated", "people": [tobin]},
        {"type": "people_updated", "people": [tobin, hollin]},
    ]


def test_someone_met_without_a_name_is_shown_by_sight_until_it_is_known(package: Path) -> None:
    tools, _, published = toolbox(package)

    tools.call("introduce_person", {**TOBIN, "known_as": "Thin man"})
    assert "tobin" not in published[0].model_dump_json().lower()
    tools.call("introduce_person", TOBIN)

    assert [[p.name for p in event.people] for event in published] == [["Thin man"], ["Tobin"]]


def fight_in_the_cellar(package: Path) -> dict:
    """An encounter with two villagers where Tobin lives, who is one."""
    file = package / "locations" / "old-mill.json"
    location = json.loads(file.read_text())
    (cellar,) = (area for area in location["areas"] if area["id"] == "a5")
    cellar["encounters"] = [{"id": "brawl", "opponents": [{"monster": "villager", "count": 2}]}]
    file.write_text(json.dumps(location))
    return {"encounter": "old-mill/a5/brawl"}


def test_a_person_in_a_fight_has_the_name_the_party_knows(package: Path) -> None:
    brawl = fight_in_the_cellar(package)
    give_a_portrait(package, "monsters/villager")
    give_a_portrait(package, "npcs/miller-tobin")
    tools, state, _ = toolbox(package)
    state.party = [Character(id="brann", current_hit_points=28, **BRANN)]

    def names() -> tuple[list[str], set[str]]:
        encounter = tools.encounter()
        order = {c.name for c in encounter.turn_order if c.kind == "opponent"}
        return [o.name for o in encounter.opponents], order

    tools.call("introduce_person", {**TOBIN, "known_as": "Thin man"})
    tools.call("start_encounter", brawl)
    tools.call(
        "record_initiative", {"character_id": "brann", "total": 25, "dexterity_modifier": 2}
    )
    assert names() == (["Thin man", "Villager 2"], {"Thin man", "Villager 2"})
    assert [o.portrait for o in tools.encounter().opponents] == [
        "miller-tobin-portrait",
        "villager-portrait",
    ]

    tools.call("introduce_person", TOBIN)
    assert names() == (["Tobin", "Villager 2"], {"Tobin", "Villager 2"})
    adventure = FileSystemAdventureRepository(package)
    assert restore(snapshot(state), adventure).opponents == state.opponents


def test_a_fight_is_a_meeting_without_a_name(package: Path) -> None:
    brawl = fight_in_the_cellar(package)
    tools, state, published = toolbox(package)
    state.party = [Character(id="brann", current_hit_points=28, **BRANN)]

    result = tools.call("start_encounter", brawl)

    assert [o.get("person") for o in result.data["opponents"]] == ["miller-tobin", None]
    encounter, people = published
    assert [o.name for o in encounter.encounter.opponents] == ["Villager", "Villager 2"]
    assert [person.name for person in people.people] == ["Villager"]


def test_every_turn_reminds_of_who_has_no_name_yet(package: Path) -> None:
    tools, _, _ = toolbox(package)

    def reminded() -> bool:
        return 'miller-tobin as "Thin man"' in turn_prompt(None, [], None, tools.people())

    assert not reminded()
    tools.call("introduce_person", {**TOBIN, "known_as": "Thin man"})
    assert reminded()
    tools.call("introduce_person", TOBIN)
    assert not reminded()


def test_nobody_is_introduced_twice_and_nobody_unknown(package: Path) -> None:
    tools, state, published = toolbox(package)
    tools.call("introduce_person", TOBIN)
    published.clear()

    reasons = [
        tools.call("introduce_person", {"person_id": id}).reason
        for id in ("miller-tobin", "no-such-person")
    ]

    assert reasons[0] == "Tobin is already introduced by name."
    assert "'no-such-person'" in reasons[1]
    assert (published, [p.id for p in state.people]) == ([], ["miller-tobin"])


async def test_a_portrait_is_served_from_the_fight_or_the_introduction_on(package: Path) -> None:
    portraits = [
        give_a_portrait(package, "monsters/mill-rat"),
        give_a_portrait(package, "npcs/miller-tobin"),
        give_a_portrait(package, "npcs/mayor-hollin", "gm"),
    ]
    app = app_with(
        package,
        (Say("A thin man looks up."),),
        (Call("start_encounter", TWO_RATS),),
        (Call("introduce_person", TOBIN), Call("introduce_person", {"person_id": "mayor-hollin"})),
    )
    statuses = []

    async with client(app) as http:
        await start(http, app)
        statuses.append([status for status, _ in await asked(http, *portraits)])
        told = [event.model_dump_json() for event in app.state.table.session.events.events]
        for text in ("We go in", "Who are you?"):
            await http.post("/api/session/actions", json={"text": text})
            await app.state.table.session.turns.wait()
            statuses.append([status for status, _ in await asked(http, *portraits)])

    assert statuses == [[404, 404, 404], [200, 404, 404], [200, 200, 404]]
    assert not [event for event in told if "Tobin" in event or "miller-tobin" in event]


async def test_the_people_are_the_same_after_a_reload_and_in_a_continued_game(
    package: Path,
) -> None:
    portrait = give_a_portrait(package, "npcs/miller-tobin")
    meeting = {**TOBIN, "known_as": "Thin man"}
    first = app_with(package, (Call("introduce_person", meeting), Say("A thin man.")))
    async with client(first) as http:
        await start(http, first)
        reloaded = first.state.table.session.events.events

    second = app_with(package)
    async with client(second) as http:
        (game,) = (await http.get("/api/start")).json()["games"]
        await http.post("/api/session/resume", json={"game": game["id"]})
        session = second.state.table.session
        ((status, _),) = await asked(http, portrait)

    def people(events) -> list:
        return [event.people for event in events if event.type == "people_updated"]

    assert people(reloaded) == people(session.events.events)
    assert [person.name for person in people(reloaded)[-1]] == ["Thin man"]
    assert status == 200
    told = recap(session.kept.story, session.state)
    assert 'Already introduced: miller-tobin (known only as "Thin man").' in told


# What the dungeon master is told.


def test_the_prompt_says_when_a_person_is_introduced(package: Path) -> None:
    adventure = FileSystemAdventureRepository(package)

    prompt = scene_prompt("en", adventure, adventure.location("old-mill"))

    assert "When the party first sees a person listed below, call introduce_person" in prompt
    assert "Person here: Tobin" in prompt and "(id miller-tobin)" in prompt


def test_the_prompt_names_what_can_be_shown_and_when(package: Path) -> None:
    adventure = FileSystemAdventureRepository(package)

    prompt = scene_prompt("en", adventure, adventure.location("old-mill"))

    _, section = prompt.split("# Handouts and pictures you can show")
    assert "when the party receives or finds it, not before" in section
    assert [line for line in section.splitlines() if line.startswith("- ")] == [
        "- notice-old-mill: handout, Notice on the board",
        "- valley-overview: map, The valley of Crow Creek",
    ]
    assert "old-mill-map" not in prompt


def test_a_picture_of_another_location_is_not_named(package: Path) -> None:
    entry = package / "assets" / "maps" / "valley-overview.json"
    entry.write_text(json.dumps({**json.loads(entry.read_text()), "shows": "crow-creek"}))
    adventure = FileSystemAdventureRepository(package)

    assert "valley-overview" not in scene_prompt("en", adventure, adventure.location("old-mill"))
    assert "valley-overview" in scene_prompt("en", adventure, adventure.location("crow-creek"))


def test_with_nothing_to_show_the_prompt_says_nothing_of_it(package: Path) -> None:
    quest = package / "quests" / "silence-the-mill.json"
    quest.write_text(json.dumps({**json.loads(quest.read_text()), "handout": None}))
    (package / "handouts" / "notice-old-mill.json").unlink()
    entry = package / "assets" / "maps" / "valley-overview.json"
    entry.write_text(json.dumps({**json.loads(entry.read_text()), "visibility": "gm"}))
    adventure = FileSystemAdventureRepository(package)

    assert "you can show" not in scene_prompt("en", adventure, adventure.location("old-mill"))

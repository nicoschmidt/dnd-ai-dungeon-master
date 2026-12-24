"""The portraits players give their characters (#123, ADR-0010)."""

from pathlib import Path

import pytest
from fakes import ScriptedScene, Say
from images import png
from table_client import client

from dungeon_master.api.app import create_app
from dungeon_master.orchestration.prompt import turn_prompt
from dungeon_master.saves.portraits import LARGEST
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def app_in(directory: Path, *turns: tuple):
    scene = ScriptedScene(*turns)
    settings = Settings(
        journal_dir=directory / "journal",
        saves_dir=directory / "saves",
        portraits_dir=directory / "portraits",
    )
    return create_app(directory / "no-build", lambda system_prompt: scene, settings=settings)


@pytest.mark.parametrize(
    ("image", "media_type"),
    [
        (png(), "image/png"),
        (b"\xff\xd8\xff\xe0 a photo", "image/jpeg"),
        (b"RIFF\x10\x00\x00\x00WEBPVP8 ", "image/webp"),
    ],
)
async def test_an_image_is_kept_and_served_by_its_id(
    tmp_path: Path, image: bytes, media_type: str
) -> None:
    async with client(app_in(tmp_path)) as http:
        ids = [(await http.post("/api/portraits", content=image)).json()["id"] for _ in range(2)]
        served = await http.get(f"/api/portraits/{ids[0]}")

    assert ids[0] == ids[1]
    assert len(list((tmp_path / "portraits").iterdir())) == 1
    assert (served.status_code, served.content) == (200, image)
    assert served.headers["content-type"] == media_type


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (b"", 415),
        (b"Dear diary", 415),
        (b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>", 415),
        (png() + bytes(LARGEST), 413),
    ],
)
async def test_what_is_no_image_or_too_large_is_refused_and_not_kept(
    tmp_path: Path, content: bytes, status: int
) -> None:
    async with client(app_in(tmp_path)) as http:
        assert (await http.post("/api/portraits", content=content)).status_code == status

    assert not (tmp_path / "portraits").exists()


@pytest.mark.parametrize(("id", "status"), [("0" * 32, 404), ("..%2Fsaves", 404), ("brann", 422)])
async def test_only_a_kept_portrait_is_served(tmp_path: Path, id: str, status: int) -> None:
    async with client(app_in(tmp_path)) as http:
        assert (await http.get(f"/api/portraits/{id}")).status_code == status


async def test_a_portrait_is_the_characters_until_it_is_replaced_or_removed(
    tmp_path: Path,
) -> None:
    app = app_in(tmp_path, (Say("You arrive."),))
    async with client(app) as http:
        first, second = [
            (await http.post("/api/portraits", content=png(grey))).json()["id"] for grey in (1, 2)
        ]

        party = {"characters": [{**BRANN, "portrait": first}]}
        await http.post("/api/session", json={"party": party})
        await app.state.table.session.turns.wait()
        entered = [app.state.table.session.state.party[0].portrait]
        for portrait in (second, None):
            party = {"characters": [{**BRANN, "portrait": portrait}]}
            answer = await http.put("/api/session/party", json=party)
            entered.append(answer.json()[0]["portrait"])
        refused = {"characters": [{**BRANN, "portrait": "../saves"}]}
        status = (await http.put("/api/session/party", json=refused)).status_code

    assert entered == [first, second, None]
    assert status == 422


async def test_a_continued_game_has_the_portrait_and_the_dungeon_master_never(
    tmp_path: Path,
) -> None:
    first = app_in(tmp_path, (Say("You arrive."),))
    async with client(first) as http:
        portrait = (await http.post("/api/portraits", content=png())).json()["id"]
        party = {"characters": [{**BRANN, "portrait": portrait}]}
        await http.post("/api/session", json={"party": party})
        await first.state.table.session.turns.wait()

    second = app_in(tmp_path)
    async with client(second) as http:
        (game,) = (await http.get("/api/start")).json()["games"]
        await http.post("/api/session/resume", json={"game": game["id"]})
        (brann,) = second.state.table.session.state.party
        served = await http.get(f"/api/portraits/{brann.portrait}")

    assert (brann.portrait, served.content) == (portrait, png())
    assert portrait not in turn_prompt(None, [brann], None)

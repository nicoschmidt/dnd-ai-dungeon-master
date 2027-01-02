"""The dungeon master knows which encounters were already played (#180).

On the way between Crow Creek and the Old Mill of the example package in
`tests/fixtures/the-old-mill/` (original content), with fixed dice.
"""

import logging
from pathlib import Path

import pytest
from fakes import FixedDice, ScriptedDungeonMaster

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.paths import fights
from dungeon_master.events.contract import EncounterUpdated
from dungeon_master.journal import EncounterPlayed, Journal, SceneStarted, StateEvent
from dungeon_master.orchestration.agent_sdk import AgentSdkDungeonMaster
from dungeon_master.orchestration.credentials import CredentialSwitch
from dungeon_master.orchestration.prompt import scene_prompt, turn_prompt
from dungeon_master.orchestration.session import TableSession
from dungeon_master.saves.game import SavedState, restore, snapshot
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox

ADVENTURE = FileSystemAdventureRepository(
    Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
)
CREEK, MILL = ADVENTURE.location("crow-creek"), ADVENTURE.location("old-mill")
ON_THE_WAY = "old-mill/rats-on-the-path"
LEAVING = "old-mill/angry-villagers"
IN_AN_AREA = "old-mill/a1/dough"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def brann() -> Character:
    return Character(
        id="brann",
        name="Brann",
        character_class="Fighter",
        level=2,
        armour_class=14,
        max_hit_points=20,
        current_hit_points=20,
    )


class Journey:
    """A game of both places, that began in Crow Creek."""

    def __init__(self, state: SessionState | None = None) -> None:
        self.state = state or SessionState(party=[brann()], location="crow-creek")
        self.dice = FixedDice(*[10] * 40)
        self.published: list = []
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=ADVENTURE,
            dice=self.dice,
            journal=self.journal,
            places=[CREEK, MILL],
        )

    def call(self, tool: str, **arguments) -> ToolResult:
        return self.tools.call(tool, arguments)

    def travel(self, to: str) -> ToolResult:
        result = self.call("travel", location_id=to)
        assert result.ok, result.reason
        return result

    def start(self, path: str) -> ToolResult:
        return self.call("start_encounter", encounter=path)

    def win(self) -> None:
        for opponent in self.state.opponents:
            self.call("apply_damage", target=opponent.id, amount=99, damage_type="fire")
        assert self.call("end_encounter", outcome="opponent_defeated").ok

    def play(self, path: str, outcome: str) -> None:
        assert self.start(path).ok
        if outcome == "opponent_defeated":
            self.win()
        else:
            assert self.call("end_encounter", outcome=outcome).ok

    def told(self) -> str:
        """The turn's prompt, as the agent gets it."""
        return turn_prompt(
            None, [], None, (), *self.tools.whereabouts(), played=self.tools.state().played
        )

    def continued(self) -> "Journey":
        """The game saved, and continued on another evening."""
        saved = SavedState.model_validate_json(snapshot(self.state).model_dump_json())
        later = Journey(restore(saved, ADVENTURE))
        later.tools.restate()
        return later

    def recorded(self) -> list[tuple[str, str]]:
        return [
            (r.event.path, r.event.outcome)
            for r in self.journal.records
            if isinstance(r, StateEvent) and isinstance(r.event, EncounterPlayed)
        ]


# There, back, and there again.


def test_an_ambush_that_was_won_does_not_come_again() -> None:
    game = Journey()
    first = game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_defeated")
    back = game.travel("crow-creek")
    at_the_creek = game.told()
    second = game.travel("old-mill")

    again = game.start(ON_THE_WAY)

    assert "encounters_played" not in first.data
    assert "encounters_played" not in back.data
    assert "already played" not in at_the_creek
    assert second.data["encounters_played"] == {ON_THE_WAY: "opponent_defeated"}
    assert f"played here: {ON_THE_WAY} (its opponents were defeated)." in game.told()
    assert not again.ok
    assert again.reason.startswith(
        f"The encounter '{ON_THE_WAY}' was played, and its opponents were defeated."
    )
    assert game.state.encounter.outcome == "opponent_defeated"
    assert game.recorded() == [(ON_THE_WAY, "opponent_defeated")]


def test_an_ambush_that_fled_can_come_again_and_the_last_outcome_counts() -> None:
    game = Journey()
    game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_fled")
    game.travel("crow-creek")
    second = game.travel("old-mill")
    told = game.told()

    game.play(ON_THE_WAY, "opponent_defeated")

    assert second.data["encounters_played"] == {ON_THE_WAY: "opponent_fled"}
    assert f"{ON_THE_WAY} (its opponents fled)" in told
    assert "Do not repeat one only because the party passes by." in told
    assert f"{ON_THE_WAY} (its opponents were defeated)" in game.told()
    assert not game.start(ON_THE_WAY).ok
    assert game.recorded() == [(ON_THE_WAY, "opponent_fled"), (ON_THE_WAY, "opponent_defeated")]


@pytest.mark.parametrize("outcome", ["opponent_fled", "party_fled", "party_defeated", "parley"])
def test_only_defeated_opponents_stay_away_for_good(outcome: str) -> None:
    game = Journey()
    game.travel("old-mill")
    if outcome == "party_defeated":
        game.start(ON_THE_WAY)
        game.call("apply_damage", target="brann", amount=20, damage_type="fire")
        assert game.call("end_encounter", outcome=outcome).ok
    else:
        game.play(ON_THE_WAY, outcome)

    assert game.state.played == {ON_THE_WAY: outcome}
    assert game.start(ON_THE_WAY).ok


def test_every_turn_names_those_on_the_way_in_the_areas_and_when_leaving() -> None:
    game = Journey()
    game.travel("old-mill")
    assert "already played" not in game.told()

    game.play(ON_THE_WAY, "opponent_defeated")
    game.play(IN_AN_AREA, "party_fled")
    game.play(LEAVING, "parley")

    assert (
        f"Encounters already played here: {ON_THE_WAY} (its opponents were defeated), "
        f"{IN_AN_AREA} (the party fled), {LEAVING} (it ended with words)."
    ) in game.told()


def test_a_fight_put_together_from_monster_ids_leaves_nothing() -> None:
    game = Journey()
    game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_fled")
    game.call("start_encounter", opponents=[{"monster": "mill-rat"}])
    game.win()

    assert game.state.played == {ON_THE_WAY: "opponent_fled"}


def test_nothing_is_kept_while_the_fight_is_running() -> None:
    game = Journey()
    game.travel("old-mill")
    game.start(ON_THE_WAY)

    refused = game.call("end_encounter", outcome="opponent_defeated")

    assert not refused.ok
    assert (game.state.fight, game.state.played) == (ON_THE_WAY, {})


# What the table and the game master get.


def test_the_table_gets_no_path_and_the_game_master_does() -> None:
    game = Journey()
    game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_fled")

    assert all(ON_THE_WAY not in event.model_dump_json() for event in game.published)
    assert isinstance(game.published[-1], EncounterUpdated)
    (event,) = [
        r
        for r in game.journal.records
        if isinstance(r, StateEvent) and isinstance(r.event, EncounterPlayed)
    ]
    assert event.stream == "game_master"


def test_the_scene_record_lists_the_encounters_of_the_location() -> None:
    table = TableSession(ScriptedDungeonMaster(), adventure=ADVENTURE, places=[MILL])
    (scene,) = [r for r in table.journal.records if isinstance(r, SceneStarted)]

    assert [(e.path, e.trigger) for e in scene.on_the_way] == [
        (ON_THE_WAY, ["Only if the party travels after dark."])
    ]
    assert [e.path for e in scene.leaving] == [LEAVING]
    listed = [*scene.on_the_way, *scene.leaving, *(e for a in scene.areas for e in a.encounters)]
    assert sorted(e.path for e in listed) == sorted(fight.path for fight in fights(MILL))


# Saved and continued.


def test_a_continued_game_still_knows_them() -> None:
    game = Journey()
    game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_defeated")
    game.play(IN_AN_AREA, "party_fled")

    later = game.continued()

    assert later.told() == game.told()
    assert IN_AN_AREA in later.told()
    assert not later.start(ON_THE_WAY).ok
    assert later.recorded() == [(ON_THE_WAY, "opponent_defeated"), (IN_AN_AREA, "party_fled")]


def test_a_game_saved_in_the_middle_of_the_fight_keeps_how_it_ends() -> None:
    game = Journey()
    game.travel("old-mill")
    game.start(ON_THE_WAY)

    later = game.continued()
    later.win()

    assert later.state.played == {ON_THE_WAY: "opponent_defeated"}


def test_a_game_saved_before_has_none() -> None:
    game = Journey()
    game.travel("old-mill")
    game.start(ON_THE_WAY)
    raw = snapshot(game.state).model_dump(mode="json")
    del raw["fight"], raw["played"]

    later = Journey(restore(SavedState.model_validate(raw), ADVENTURE))
    later.win()

    assert (later.state.fight, later.state.played) == (None, {})


@pytest.mark.parametrize("gone", ["old-mill/no-longer-there", "old-mill/a3"])
def test_a_path_that_names_no_encounter_any_more_is_dropped(
    gone: str, caplog: pytest.LogCaptureFixture
) -> None:
    game = Journey()
    game.state.fight = gone
    game.state.played = {gone: "opponent_fled", LEAVING: "parley"}

    with caplog.at_level(logging.WARNING):
        state = restore(snapshot(game.state), ADVENTURE)

    assert (state.fight, state.played) == (None, {LEAVING: "parley"})
    assert "Dropped what the adventure no longer has" in caplog.text


# What the dungeon master is told.


def test_the_prompt_says_when_an_encounter_may_come_again() -> None:
    prompt = scene_prompt("en", ADVENTURE, CREEK, others=[MILL])

    assert "An encounter that was played is over." in prompt
    assert "never only because the party passes by" in prompt


@pytest.mark.anyio
async def test_the_agent_is_told_of_them_in_its_turn(tmp_path: Path) -> None:
    game = Journey()
    game.travel("old-mill")
    game.play(ON_THE_WAY, "opponent_fled")
    prompts: list[str] = []

    async def query(*, prompt, options):
        prompts.append(prompt)
        return
        yield

    settings = Settings(agent_dir=tmp_path / "agent")
    agent = AgentSdkDungeonMaster(settings, CredentialSwitch(settings), "", query=query)
    async for _ in agent.take_turn(None, game.tools, []):
        pass

    assert f"Encounters already played here: {ON_THE_WAY} (its opponents fled)." in prompts[0]

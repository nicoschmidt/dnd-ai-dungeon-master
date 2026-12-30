import { useEffect, useState } from 'react'

import type {
  AdventureChoice,
  FightChoice,
  LevelRange,
  PartyEntry,
  SessionStart,
  StartScreen as Offers,
} from './contract/index.ts'
import { Header } from './Header.tsx'
import { useStrings } from './language/strings.ts'
import { PartyDialog } from './party/PartyDialog.tsx'
import { loadOffers } from './saves/offers.ts'
import { SavedGames } from './saves/SavedGames.tsx'
import { sendJson } from './sendJson.ts'
import type { Connection } from './stream/useTableStream.ts'

type Choice = Omit<SessionStart, 'party'>
type List = 'quests' | 'scenes' | 'fights'

const BUILT_IN: Choice = { adventure: null, scene: null, encounter: null, quest: null }

// While no session is running: the games to continue, and what there is to
// play, then who plays it. Opening a game and confirming the party both
// start a session, which arrives on the stream.
export function StartScreen({ connection }: { connection: Connection }) {
  const t = useStrings()
  const [offers, setOffers] = useState<Offers | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  const [choice, setChoice] = useState<Choice | null>(null)

  useEffect(() => {
    loadOffers()
      .then(setOffers)
      .catch(() => setUnreachable(true))
  }, [])

  async function start(party: PartyEntry): Promise<string | null> {
    if (party.characters.length === 0) return t.start.nobody
    const response = await sendJson('POST', '/api/session', { ...choice, party })
    if (!response) return t.party.unreachable
    return response.ok ? null : t.start.failed
  }

  return (
    <div className="start">
      <Header connection={connection} />
      <main>
        <h2>{t.start.heading}</h2>
        {unreachable && <p role="alert">{t.start.unreachable}</p>}
        {offers && offers.games.length > 0 && (
          <>
            <h3>{t.saves.list}</h3>
            <SavedGames games={offers.games} />
          </>
        )}
        {offers && <h3>{t.start.fresh}</h3>}
        {offers && (
          <ul className="offers" aria-label={t.start.fresh}>
            {offers.adventures.map((adventure) => (
              <Adventure key={adventure.id} adventure={adventure} onChoose={setChoice} />
            ))}
            <li className="offer">
              <h4>{t.start.builtIn}</h4>
              <p>{t.start.builtInAbout}</p>
              <div className="buttons">
                <button type="button" className="secondary" onClick={() => setChoice(BUILT_IN)}>
                  {t.start.fight}
                </button>
              </div>
            </li>
          </ul>
        )}
      </main>
      {choice && (
        <PartyDialog
          party={offers?.party?.characters ?? []}
          confirm={t.start.begin}
          onConfirm={start}
          onClose={() => setChoice(null)}
        />
      )}
    </div>
  )
}

function Adventure({
  adventure: { id, title, from_beginning, quests, scenes },
  onChoose,
}: {
  adventure: AdventureChoice
  onChoose: (choice: Choice) => void
}) {
  const t = useStrings()
  // The names can give the story away, so they wait until the group asks.
  const [showing, setShowing] = useState<List | null>(null)
  const withFights = scenes.filter((scene) => scene.fights.length > 0)

  function choose(what: Partial<Choice> = {}) {
    onChoose({ adventure: id, scene: null, encounter: null, quest: null, ...what })
  }

  function toggle(list: List, show: string, hide: string) {
    return (
      <button
        type="button"
        className="secondary"
        aria-expanded={showing === list}
        onClick={() => setShowing(showing === list ? null : list)}
      >
        {showing === list ? hide : show}
      </button>
    )
  }

  function meantFor({ min, max }: LevelRange): string {
    return min === max ? t.start.level(min) : t.start.levels(min, max)
  }

  function place({ place, area }: FightChoice): string | null {
    if (place === 'area') return area
    return place === 'leaving' ? t.start.leaving : t.start.onTheWay
  }

  return (
    <li className="offer">
      <h4>{title}</h4>
      {scenes.length === 0 ? (
        <p>{t.start.unplayable}</p>
      ) : (
        <>
          <div className="buttons">
            {from_beginning && (
              <button
                type="button"
                className="secondary"
                onClick={() => choose()}
              >
                {t.start.fromBeginning}
              </button>
            )}
            {quests.length > 0 && toggle('quests', t.start.showQuests, t.start.hideQuests)}
            {toggle('scenes', t.start.showScenes, t.start.hideScenes)}
            {withFights.length > 0 && toggle('fights', t.start.showFights, t.start.hideFights)}
          </div>
          <p>{t.start.spoiler}</p>
          {showing === 'quests' && (
            <ul className="scenes" aria-label={t.start.quests(title)}>
              {quests.map((quest) => (
                <li key={quest.id}>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => choose({ quest: quest.id })}
                  >
                    {quest.name}
                    {quest.levels && ` (${meantFor(quest.levels)})`}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {showing === 'scenes' && (
            <ul className="scenes" aria-label={t.start.scenes(title)}>
              {scenes.map((scene) => (
                <li key={scene.id}>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => choose({ scene: scene.id })}
                  >
                    {scene.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {showing === 'fights' &&
            withFights.map((scene) => (
              <section key={scene.id} className="fights">
                <h5>{scene.name}</h5>
                <ul className="scenes" aria-label={t.start.fights(scene.name)}>
                  {scene.fights.map((fight) => (
                    <li key={fight.encounter}>
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => choose({ scene: scene.id, encounter: fight.encounter })}
                      >
                        {place(fight)} – {fight.opponents.join(', ')}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
        </>
      )}
    </li>
  )
}

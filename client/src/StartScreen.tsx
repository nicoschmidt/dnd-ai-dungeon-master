import { useEffect, useState } from 'react'

import type {
  AdventureChoice,
  GameChoice,
  PartyEntry,
  SessionResume,
  SessionStart,
  StartScreen as Offers,
} from './contract/index.ts'
import { Header } from './Header.tsx'
import { useStrings } from './language/strings.ts'
import { PartyDialog } from './party/PartyDialog.tsx'
import { sendJson } from './sendJson.ts'
import type { Connection } from './stream/useTableStream.ts'

type Choice = Omit<SessionStart, 'party'>

const BUILT_IN: Choice = { adventure: null, scene: null }

// While no session is running: the games to continue, and what there is to
// play, then who plays it. Continuing a game and confirming the party both
// start a session, which arrives on the stream.
export function StartScreen({ connection }: { connection: Connection }) {
  const t = useStrings()
  const [offers, setOffers] = useState<Offers | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  const [choice, setChoice] = useState<Choice | null>(null)
  const [resumeFailed, setResumeFailed] = useState(false)

  useEffect(() => {
    fetch('/api/start')
      .then((response) => (response.ok ? response.json() : Promise.reject(response)))
      .then(setOffers)
      .catch(() => setUnreachable(true))
  }, [])

  async function start(party: PartyEntry): Promise<string | null> {
    if (party.characters.length === 0) return t.start.nobody
    const response = await sendJson('POST', '/api/session', { ...choice, party })
    if (!response) return t.party.unreachable
    return response.ok ? null : t.start.failed
  }

  async function resume(game: string) {
    const request: SessionResume = { game }
    const response = await sendJson('POST', '/api/session/resume', request)
    setResumeFailed(!response?.ok)
  }

  return (
    <div className="start">
      <Header connection={connection} />
      <main>
        <h2>{t.start.heading}</h2>
        {unreachable && <p role="alert">{t.start.unreachable}</p>}
        {resumeFailed && <p role="alert">{t.start.resumeFailed}</p>}
        {offers && offers.games.length > 0 && (
          <>
            <h3>{t.start.saved}</h3>
            <ul className="offers" aria-label={t.start.saved}>
              {offers.games.map((game) => (
                <SavedGame key={game.id} game={game} onResume={() => void resume(game.id)} />
              ))}
            </ul>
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

function SavedGame({
  game: { adventure, scene, party, last_played, problem },
  onResume,
}: {
  game: GameChoice
  onResume: () => void
}) {
  const t = useStrings()
  // Of a file that cannot be read, nothing is known but its date.
  const unknown = problem === 'unreadable' || problem === 'newer_version'

  return (
    <li className="offer">
      <h4>{unknown ? t.start.unknownGame : (adventure ?? t.start.builtIn)}</h4>
      {scene && <p>{scene}</p>}
      {party.length > 0 && <p>{party.join(', ')}</p>}
      <p>{t.start.lastPlayed(new Date(last_played))}</p>
      {problem ? (
        <p>{t.start.problems[problem]}</p>
      ) : (
        <div className="buttons">
          <button type="button" className="secondary" onClick={onResume}>
            {t.start.resume}
          </button>
        </div>
      )}
    </li>
  )
}

function Adventure({
  adventure: { id, title, from_beginning, scenes },
  onChoose,
}: {
  adventure: AdventureChoice
  onChoose: (choice: Choice) => void
}) {
  const t = useStrings()
  // The names can give the story away, so they wait until the group asks.
  const [showingScenes, setShowingScenes] = useState(false)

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
                onClick={() => onChoose({ adventure: id, scene: null })}
              >
                {t.start.fromBeginning}
              </button>
            )}
            <button
              type="button"
              className="secondary"
              aria-expanded={showingScenes}
              onClick={() => setShowingScenes(!showingScenes)}
            >
              {showingScenes ? t.start.hideScenes : t.start.showScenes}
            </button>
          </div>
          <p>{t.start.spoiler}</p>
          {showingScenes && (
            <ul className="scenes" aria-label={t.start.scenes(title)}>
              {scenes.map((scene) => (
                <li key={scene.id}>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => onChoose({ adventure: id, scene: scene.id })}
                  >
                    {scene.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </li>
  )
}

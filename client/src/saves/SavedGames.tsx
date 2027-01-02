import { useState } from 'react'

import type { GameChoice, SessionResume } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'
import { sendJson } from '../sendJson.ts'

interface Props {
  games: GameChoice[]
  // While a turn is running, no other game is opened.
  busy?: boolean
  onOpened?: () => void
}

// The saved games, each with the button that opens it: the same list on the
// start screen and in a running game. The opened game arrives on the stream.
export function SavedGames({ games, busy = false, onOpened }: Props) {
  const t = useStrings()
  const [failed, setFailed] = useState(false)

  async function open(game: string) {
    const request: SessionResume = { game }
    const response = await sendJson('POST', '/api/session/resume', request)
    setFailed(!response?.ok)
    if (response?.ok) onOpened?.()
  }

  return (
    <>
      {failed && <p role="alert">{t.saves.openFailed}</p>}
      <ul className="offers" aria-label={t.saves.list}>
        {games.map((game) => (
          <SavedGame key={game.id} game={game} busy={busy} onOpen={() => void open(game.id)} />
        ))}
      </ul>
    </>
  )
}

function SavedGame({
  game: { name, adventure, quests, scene, party, last_played, problem },
  busy,
  onOpen,
}: {
  game: GameChoice
  busy: boolean
  onOpen: () => void
}) {
  const t = useStrings()
  // Of a file that cannot be read, nothing is known but its name and date.
  const unknown = problem === 'unreadable' || problem === 'newer_version'
  const played = unknown ? t.saves.unknownGame : (adventure ?? t.start.builtIn)

  return (
    <li className="offer">
      <h4>{name ?? played}</h4>
      {name !== null && <p>{t.saves.named}</p>}
      {name !== null && !unknown && <p>{played}</p>}
      {quests.length > 0 && <p>{t.saves.quests(quests)}</p>}
      {scene && <p>{scene}</p>}
      {party.length > 0 && <p>{party.join(', ')}</p>}
      <p>{t.saves.lastPlayed(new Date(last_played))}</p>
      {problem ? (
        <p>{t.saves.problems[problem]}</p>
      ) : (
        <div className="buttons">
          <button type="button" className="secondary" disabled={busy} onClick={onOpen}>
            {name === null ? t.saves.resume : t.saves.playFromHere}
          </button>
        </div>
      )}
    </li>
  )
}

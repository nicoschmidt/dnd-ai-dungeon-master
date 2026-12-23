import { useEffect, useState } from 'react'

import type { GameChoice } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { loadOffers } from './offers.ts'
import { SavedGames } from './SavedGames.tsx'

// Opening a saved game from a running one, which is kept with its last turn.
export function OpenDialog({ busy, onClose }: { busy: boolean; onClose: () => void }) {
  const t = useStrings()
  const [games, setGames] = useState<GameChoice[] | null>(null)
  const [unreachable, setUnreachable] = useState(false)

  useEffect(() => {
    loadOffers()
      .then((offers) => setGames(offers.games))
      .catch(() => setUnreachable(true))
  }, [])

  return (
    <Dialog label={t.saves.open} className="saves-dialog" onClose={onClose}>
      <div className="saves">
        <h2>{t.saves.open}</h2>
        <p>{busy ? t.saves.openBusy : t.saves.openAbout}</p>
        {unreachable && <p role="alert">{t.saves.unreachable}</p>}
        {games && <SavedGames games={games} busy={busy} onOpened={onClose} />}
        <div className="buttons">
          <button type="button" className="secondary" onClick={onClose}>
            {t.saves.cancel}
          </button>
        </div>
      </div>
    </Dialog>
  )
}

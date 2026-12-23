import { type FormEvent, useEffect, useState } from 'react'

import type { GameChoice, GamePlayed, SessionSave } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { isoDay } from '../isoDay.ts'
import { useStrings } from '../language/strings.ts'
import { sendJson } from '../sendJson.ts'
import { loadOffers } from './offers.ts'

// Saving the running game under a name, a new one or one of those in use. The
// name is a file's name, so the backend says whether it can be one, and whether
// it is already in use.
export function SaveDialog({ busy, onClose }: { busy: boolean; onClose: () => void }) {
  const t = useStrings()
  const [played, setPlayed] = useState<GamePlayed | null>(null)
  const [saved, setSaved] = useState<GameChoice[]>([])
  // Null until the group types: then the suggestion stands.
  const [typed, setTyped] = useState<string | null>(null)
  const [taken, setTaken] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/session/game')
      .then((response) => (response.ok ? response.json() : Promise.reject(response)))
      .then(setPlayed)
      .catch(() => {}) // Then there is no suggestion.
    loadOffers()
      .then((offers) => setSaved(offers.games.filter((game) => game.name !== null)))
      .catch(() => {}) // Then a name in use is asked about when saving.
  }, [])

  const name = (typed ?? (played ? suggestion(played, t.start.builtIn) : '')).trim()
  const replace = name === taken

  function askToReplace(name: string) {
    setTaken(name)
    setError(t.saves.taken(name))
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    const request: SessionSave = { name, replace }
    const response = await sendJson('POST', '/api/session/save', request)
    if (response?.ok) return onClose()
    if (response?.status === 409) return askToReplace(name)
    setError(
      !response
        ? t.party.unreachable
        : response.status === 422
          ? t.saves.notAName
          : t.saves.saveFailed,
    )
  }

  return (
    <Dialog label={t.saves.saveAs} className="saves-dialog" onClose={onClose}>
      <form className="saves" onSubmit={(event) => void save(event)}>
        <h2>{t.saves.saveAs}</h2>
        <p>{busy ? t.saves.saveBusy : t.saves.saveAbout}</p>
        <input
          aria-label={t.saves.name}
          value={typed ?? name}
          onChange={(event) => {
            setTyped(event.target.value)
            setError(null)
          }}
        />
        {saved.length > 0 && (
          <>
            <h3>{t.saves.existing}</h3>
            <ul className="names" aria-label={t.saves.existing}>
              {saved.map(({ id, name, last_played }) => (
                <li key={id}>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      setTyped(name)
                      askToReplace(name!)
                    }}
                  >
                    <span>{name}</span>
                    <span className="played">{t.saves.lastPlayed(new Date(last_played))}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="buttons">
          <button type="button" className="secondary" onClick={onClose}>
            {t.saves.cancel}
          </button>
          <button type="submit" className="primary" disabled={name === ''}>
            {replace ? t.saves.replace : t.saves.save}
          </button>
        </div>
      </form>
    </Dialog>
  )
}

function suggestion({ adventure, scene }: GamePlayed, builtIn: string): string {
  const parts = [adventure ?? builtIn, scene, isoDay(new Date())]
  // A title may hold what the name of a file may not.
  return parts.filter(Boolean).join(' – ').replace(/[/\\:*?"<>|]/g, '')
}

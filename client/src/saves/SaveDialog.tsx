import { type FormEvent, useEffect, useState } from 'react'

import type { GamePlayed, SessionSave } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { isoDay } from '../isoDay.ts'
import { useStrings } from '../language/strings.ts'
import { sendJson } from '../sendJson.ts'

// Saving the running game under a name. The name is a file's name, so the
// backend says whether it can be one, and whether it is already in use.
export function SaveDialog({ busy, onClose }: { busy: boolean; onClose: () => void }) {
  const t = useStrings()
  const [played, setPlayed] = useState<GamePlayed | null>(null)
  // Null until the group types: then the suggestion stands.
  const [typed, setTyped] = useState<string | null>(null)
  const [taken, setTaken] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/session/game')
      .then((response) => (response.ok ? response.json() : Promise.reject(response)))
      .then(setPlayed)
      .catch(() => {}) // Then there is no suggestion.
  }, [])

  const name = (typed ?? (played ? suggestion(played, t.start.builtIn) : '')).trim()
  const replace = name === taken

  async function save(event: FormEvent) {
    event.preventDefault()
    const request: SessionSave = { name, replace }
    const response = await sendJson('POST', '/api/session/save', request)
    if (response?.ok) return onClose()
    setTaken(response?.status === 409 ? name : null)
    setError(
      !response
        ? t.party.unreachable
        : response.status === 409
          ? t.saves.taken(name)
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

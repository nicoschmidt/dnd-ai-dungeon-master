import { type ChangeEvent, useRef } from 'react'

import { useStrings } from '../language/strings.ts'
import { portraitUrl } from '../shown/presentation.ts'

// In bytes. The backend holds to the same limit (docs/event-contract.md).
const LARGEST = 10 * 1024 * 1024

interface Props {
  who: string
  portrait: string | null
  onChange: (portrait: string | null) => void
  onProblem: (problem: string | null) => void
}

// One character's portrait in the party form. A chosen image goes to the
// backend at once, which answers with its id; the party is entered with that.
export function PortraitField({ who, portrait, onChange, onProblem }: Props) {
  const t = useStrings()
  const m = t.party.portrait
  const fileInput = useRef<HTMLInputElement>(null)

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // so that the same file can be chosen again
    if (!file) return
    const problem = await upload(file)
    onProblem(problem && `${who}: ${problem}`)
  }

  async function upload(file: File): Promise<string | null> {
    if (file.size > LARGEST) return m.tooLarge
    const response = await fetch('/api/portraits', { method: 'POST', body: file }).catch(() => null)
    if (!response) return t.party.unreachable
    if (response.status === 415) return m.notAnImage
    if (!response.ok) return m.notSaved
    onChange(((await response.json()) as { id: string }).id)
    return null
  }

  return (
    <div className="portrait-field">
      <input
        ref={fileInput}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        hidden
        onChange={(event) => void choose(event)}
      />
      <button
        type="button"
        className="choose"
        aria-label={portrait ? m.replace(who) : m.choose(who)}
        title={portrait ? m.replace(who) : m.choose(who)}
        onClick={() => fileInput.current?.click()}
      >
        {portrait ? (
          <img src={portraitUrl(portrait)} alt="" />
        ) : (
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="8" r="4" />
            <path d="M4 21a8 8 0 0 1 16 0" />
          </svg>
        )}
      </button>
      {portrait && (
        <button
          type="button"
          className="clear"
          aria-label={m.remove(who)}
          title={m.remove(who)}
          onClick={() => onChange(null)}
        >
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="3" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6 6 18" />
          </svg>
        </button>
      )}
    </div>
  )
}

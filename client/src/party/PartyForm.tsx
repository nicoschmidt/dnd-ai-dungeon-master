import { type ChangeEvent, type FormEvent, useRef, useState } from 'react'

import type { CharacterEntry, PartyEntry } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'
import { readPartyFile } from './partyFile.ts'
import { PortraitField } from './PortraitField.tsx'
import {
  type CharacterRow,
  emptyRow,
  followParty,
  type PartyValidation,
  rowFromCharacter,
  type TypedField,
  validateParty,
} from './validateParty.ts'

export interface PartyFormProps {
  // What the form starts with.
  party: CharacterEntry[]
  // What confirming the form does, on its button.
  confirm: string
  // Takes the party. Answers with what went wrong, or null.
  onConfirm: (party: PartyEntry) => Promise<string | null>
  onClose: () => void
}

// The columns of the party grid. Their short heading above, and the full name
// for assistive technology on every input, are in the dictionary.
const FIELDS: { key: TypedField; numeric: boolean }[] = [
  { key: 'name', numeric: false },
  { key: 'character_class', numeric: false },
  { key: 'level', numeric: true },
  { key: 'armour_class', numeric: true },
  { key: 'max_hit_points', numeric: true },
  { key: 'current_hit_points', numeric: true },
  { key: 'temporary_hit_points', numeric: true },
]

// Typing the characters in before the first fight, and changing them between two
// (ADR-0004). What is confirmed reaches the status panel only as `party_updated`,
// like every other change.
export function PartyForm({ party, confirm, onConfirm, onClose }: PartyFormProps) {
  const t = useStrings()
  const [rows, setRows] = useState<CharacterRow[]>(
    party.length > 0 ? party.map(rowFromCharacter) : [emptyRow()],
  )
  // The party the rows were last brought in line with.
  const [followed, setFollowed] = useState(party)
  if (followed !== party) {
    setFollowed(party)
    setRows(followParty(rows, followed, party))
  }
  const [validation, setValidation] = useState<PartyValidation | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [fileProblems, setFileProblems] = useState<string[]>([])
  const [portraitProblem, setPortraitProblem] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  // From the rows as they are by then: an upload may take a moment.
  function update(index: number, change: Partial<CharacterRow>) {
    setRows((rows) => rows.map((row, i) => (i === index ? { ...row, ...change } : row)))
  }

  // A party file replaces the rows, to be changed and saved like typed ones.
  // A file that is not a party is refused, and the rows stay as they were.
  async function load(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // so that the same file can be chosen again
    if (!file) return
    const text = await file.text().catch(() => null)
    const result = text === null ? { problems: [t.party.file.unreadable] } : readPartyFile(text, t)
    if ('rows' in result) {
      setRows(result.rows)
      setValidation(null)
      setRefusal(null)
      setFileProblems([])
    } else {
      setFileProblems(result.problems)
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    const result = validateParty(rows, t.validation)
    setValidation(result)
    setRefusal(null)
    setFileProblems([])
    if (!result.entry) return

    setSaving(true)
    const problem = await onConfirm(result.entry)
    setSaving(false)
    if (problem === null) onClose()
    else setRefusal(problem)
  }

  const messages = [
    ...fileProblems,
    ...(portraitProblem ? [portraitProblem] : []),
    ...(validation?.party ?? []),
    ...(refusal ? [refusal] : []),
  ]

  return (
    <form className="party-form" onSubmit={save} noValidate>
      <div className="head">
        <div className="intro">
          <h2>{t.party.heading}</h2>
          <p>{t.party.intro}</p>
        </div>
        <input
          ref={fileInput}
          type="file"
          accept=".json,application/json"
          hidden
          onChange={(event) => void load(event)}
        />
        <button type="button" className="secondary" onClick={() => fileInput.current?.click()}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 15V4M7 9l5-5 5 5M5 20h14" />
          </svg>
          {t.party.loadFile}
        </button>
      </div>
      <div className="rows-box">
        <div className="rows">
          <div className="grid column-heads" aria-hidden="true">
            <span>{t.party.portrait.heading}</span>
            {FIELDS.map(({ key }) => (
              <span key={key}>{t.party.columns[key].heading}</span>
            ))}
            <span />
          </div>
          {rows.map((row, index) => (
            <div className="grid row" role="group" aria-label={t.party.character(index + 1)} key={index}>
              <PortraitField
                who={row.name.trim() || t.party.character(index + 1)}
                portrait={row.portrait}
                onChange={(portrait) => update(index, { portrait })}
                onProblem={setPortraitProblem}
              />
              {FIELDS.map(({ key, numeric }) => {
                const error = validation?.rows[index]?.[key]
                const errorId = `party-${index}-${key}-error`
                return (
                  <div className="cell" key={key}>
                    <input
                      className={numeric ? 'number' : key === 'name' ? 'name' : undefined}
                      aria-label={t.party.columns[key].label}
                      value={row[key]}
                      inputMode={numeric ? 'numeric' : undefined}
                      placeholder={key === 'current_hit_points' ? t.party.maximum : undefined}
                      aria-invalid={error ? 'true' : undefined}
                      aria-describedby={error ? errorId : undefined}
                      onChange={(event) => update(index, { [key]: event.target.value })}
                    />
                    {error && (
                      <span id={errorId} className="error">
                        {error}
                      </span>
                    )}
                  </div>
                )
              })}
              <button
                type="button"
                className="remove"
                aria-label={t.party.remove(row.name.trim() || t.party.character(index + 1))}
                onClick={() => setRows(rows.filter((_, i) => i !== index))}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                  <path d="M6 6l12 12M18 6 6 18" />
                </svg>
              </button>
            </div>
          ))}
          <div className="add">
            <button type="button" onClick={() => setRows([...rows, emptyRow()])}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
              {t.party.add}
            </button>
          </div>
        </div>
      </div>
      {messages.length > 0 && (
        <div className="messages">
          {messages.map((message) => (
            <p key={message} role="alert">
              {message}
            </p>
          ))}
        </div>
      )}
      <div className="foot">
        <p>{t.party.currentEmpty}</p>
        <button type="button" className="secondary" onClick={onClose}>
          {t.party.cancel}
        </button>
        <button type="submit" className="primary" disabled={saving}>
          {confirm}
        </button>
      </div>
    </form>
  )
}

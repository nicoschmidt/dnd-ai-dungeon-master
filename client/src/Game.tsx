import { useState } from 'react'

import { ActionForm } from './ActionForm.tsx'
import type { DeclaredAction, PartyEntry } from './contract/index.ts'
import { Dialog } from './Dialog.tsx'
import { Header } from './Header.tsx'
import { useStrings } from './language/strings.ts'
import { Narration } from './Narration.tsx'
import { PartyDialog } from './party/PartyDialog.tsx'
import { opponentsLabel } from './party/presentation.ts'
import { SavePartyButton } from './party/SavePartyButton.tsx'
import { StateStrip } from './party/StateStrip.tsx'
import { StatusPanel } from './party/StatusPanel.tsx'
import { sendJson } from './sendJson.ts'
import { openingFailed, type TableState } from './stream/tableState.ts'
import type { Connection } from './stream/useTableStream.ts'

interface Props {
  state: TableState
  connection: Connection
}

// A running session: the story, the input and the party's state.
export function Game({ state, connection }: Props) {
  const t = useStrings()
  const [sendError, setSendError] = useState<string | null>(null)
  const [editingParty, setEditingParty] = useState(false)
  const [leaving, setLeaving] = useState(false)
  // Every session begins with the opening; before that, the page is loading.
  const running = state.turns.length > 0
  const partyFixed = state.encounter !== null
  // The fight is running from the start of an encounter until its outcome.
  const fight = state.encounter && !state.encounter.outcome ? state.encounter : null

  // Both start a turn, whose narration and changes arrive on the stream.
  const declare = (action: DeclaredAction) =>
    startTurn(sendJson('POST', '/api/session/actions', action))
  const openAgain = () => startTurn(sendJson('POST', '/api/session/opening'))

  async function startTurn(request: Promise<Response | null>): Promise<boolean> {
    const response = await request
    if (response?.ok) {
      setSendError(null)
      return true
    }
    setSendError(response?.status === 409 ? t.send.busy : t.send.failed)
    return false
  }

  async function saveParty(party: PartyEntry): Promise<string | null> {
    const response = await sendJson('PUT', '/api/session/party', party)
    // The backend's own messages are English; the table reads its own. A
    // refusal other than the started encounter means the form let through what
    // the backend does not accept, which its checks are there to prevent.
    if (!response) return t.party.unreachable
    if (response.ok) return null
    return response.status === 409 ? t.party.locked : t.party.notSaved
  }

  // The stream then says that no session is running, on every open page.
  async function leave() {
    setLeaving(false)
    const response = await sendJson('DELETE', '/api/session')
    if (!response?.ok) setSendError(t.party.unreachable)
  }

  return (
    <div className="table">
      <Header
        connection={connection}
        status={
          fight && (
            <p className="fight-pill">
              <span className="dot" aria-hidden="true" />
              <span>
                {t.header.fightAgainst} <strong>{opponentsLabel(fight, t)}</strong>
              </span>
              <span className="round">
                · {fight.round === 0 ? t.header.rollingInitiative : t.header.round(fight.round)}
              </span>
            </p>
          )
        }
      >
        {state.party.length > 0 && <SavePartyButton party={state.party} />}
        {running && (
          <>
            <button
              type="button"
              className="party-button"
              disabled={partyFixed}
              onClick={() => setEditingParty(true)}
            >
              {partyFixed && <LockIcon />}
              {partyFixed ? t.header.partyFixed : t.header.editParty}
            </button>
            <button type="button" className="party-button" onClick={() => setLeaving(true)}>
              {t.leave.button}
            </button>
          </>
        )}
      </Header>

      <StateStrip party={state.party} encounter={state.encounter} />

      <main className="story">
        <Narration turns={state.turns} party={state.party} />
        {state.error && (
          <div role="alert">
            <p>
              {t.errors[state.error.code]} {!openingFailed(state) && t.send.declareAgain}
            </p>
            {openingFailed(state) && (
              <button type="button" className="secondary" onClick={() => void openAgain()}>
                {t.send.openAgain}
              </button>
            )}
          </div>
        )}
        {sendError && <p role="alert">{sendError}</p>}
        {state.party.length > 0 && (
          <ActionForm
            party={state.party}
            encounter={state.encounter}
            busy={state.busy}
            onDeclare={declare}
          />
        )}
      </main>

      <StatusPanel party={state.party} encounter={state.encounter} />

      {editingParty && !partyFixed && (
        <PartyDialog
          party={state.party}
          confirm={t.party.save}
          onConfirm={saveParty}
          onClose={() => setEditingParty(false)}
        />
      )}
      {leaving && (
        <Dialog label={t.leave.button} className="leave" onClose={() => setLeaving(false)}>
          <h2>{t.leave.question}</h2>
          <p>{t.leave.ends}</p>
          <div className="buttons">
            <button type="button" className="secondary" onClick={() => setLeaving(false)}>
              {t.leave.stay}
            </button>
            <button type="button" className="primary" onClick={() => void leave()}>
              {t.leave.end}
            </button>
          </div>
        </Dialog>
      )}
    </div>
  )
}

function LockIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </svg>
  )
}

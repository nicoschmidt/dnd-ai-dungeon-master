import { useState } from 'react'

import { ActionForm } from './ActionForm.tsx'
import type { DeclaredAction } from './contract/index.ts'
import { useStrings } from './language/strings.ts'
import { Narration } from './Narration.tsx'
import { PartyDialog } from './party/PartyDialog.tsx'
import { opponentsLabel } from './party/presentation.ts'
import { SavePartyButton } from './party/SavePartyButton.tsx'
import { StateStrip } from './party/StateStrip.tsx'
import { StatusPanel } from './party/StatusPanel.tsx'
import { openingFailed } from './stream/tableState.ts'
import { useTableStream } from './stream/useTableStream.ts'

function App() {
  const t = useStrings()
  const { state, connection } = useTableStream()
  const [sendError, setSendError] = useState<string | null>(null)
  const [editingParty, setEditingParty] = useState(false)
  const partyFixed = state.encounter !== null
  // The fight is running from the start of an encounter until its outcome.
  const fight = state.encounter && !state.encounter.outcome ? state.encounter : null

  // Both start a turn, whose narration and changes arrive on the stream.
  const declare = (action: DeclaredAction) =>
    startTurn('/api/session/actions', {
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(action),
    })
  const openAgain = () => startTurn('/api/session/opening')

  async function startTurn(url: string, request: RequestInit = {}): Promise<boolean> {
    const response = await fetch(url, { method: 'POST', ...request }).catch(() => null)

    if (response?.status === 202) {
      setSendError(null)
      return true
    }
    setSendError(response?.status === 409 ? t.send.busy : t.send.failed)
    return false
  }

  return (
    <div className="table">
      <header className="table-header">
        <h1 className="brand">
          <D20Icon />
          AI Dungeon Master
        </h1>
        {fight && (
          <p className="fight-pill">
            <span className="dot" aria-hidden="true" />
            <span>
              {t.header.fightAgainst} <strong>{opponentsLabel(fight, t)}</strong>
            </span>
            <span className="round">
              · {fight.round === 0 ? t.header.rollingInitiative : t.header.round(fight.round)}
            </span>
          </p>
        )}
        <p className={`connection ${connection}`}>
          <span className="dot" aria-hidden="true" />
          {t.connection[connection]}
        </p>
        {state.party.length > 0 && <SavePartyButton party={state.party} />}
        {partyFixed ? (
          <button type="button" className="party-button" disabled>
            <LockIcon />
            {t.header.partyFixed}
          </button>
        ) : (
          state.party.length > 0 && (
            <button type="button" className="party-button" onClick={() => setEditingParty(true)}>
              {t.header.editParty}
            </button>
          )
        )}
      </header>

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
        {state.party.length === 0 ? (
          <section className="action enter-party">
            <p>{t.start.invitation}</p>
            <button type="button" className="primary" onClick={() => setEditingParty(true)}>
              {t.start.enterParty}
            </button>
          </section>
        ) : (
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
        <PartyDialog party={state.party} onClose={() => setEditingParty(false)} />
      )}
    </div>
  )
}

// A d20 in outline, the app's mark.
function D20Icon() {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" strokeWidth="1.6"
      strokeLinejoin="round" aria-hidden="true">
      <path d="M12 2.5 20.5 7.25v9.5L12 21.5 3.5 16.75v-9.5Z" />
      <path d="M12 6.5 17 15H7Z" />
      <path d="M12 2.5v4M3.5 7.25 7 15M20.5 7.25 17 15M7 15l-3.5 1.75M17 15l3.5 1.75M7 15h10M12 21.5 7 15M12 21.5 17 15" />
    </svg>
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

export default App

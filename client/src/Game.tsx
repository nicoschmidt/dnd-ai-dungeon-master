import { type CSSProperties, useState } from 'react'

import { ActionForm } from './ActionForm.tsx'
import type { DeclaredAction, PartyEntry } from './contract/index.ts'
import { Header } from './Header.tsx'
import { useStrings } from './language/strings.ts'
import { Narration } from './Narration.tsx'
import { PANE_SHARE, PaneDivider } from './PaneDivider.tsx'
import { PartyDialog } from './party/PartyDialog.tsx'
import { opponentsLabel } from './party/presentation.ts'
import { SavePartyButton } from './party/SavePartyButton.tsx'
import { StateStrip } from './party/StateStrip.tsx'
import { StatusPanel } from './party/StatusPanel.tsx'
import { OpenDialog } from './saves/OpenDialog.tsx'
import { SaveDialog } from './saves/SaveDialog.tsx'
import { sendJson } from './sendJson.ts'
import type { Viewable } from './shown/presentation.ts'
import { ShownDialog } from './shown/ShownDialog.tsx'
import { Viewer } from './shown/Viewer.tsx'
import { SketchViewer } from './sketch/SketchViewer.tsx'
import { openingFailed, shownItems, type TableState } from './stream/tableState.ts'
import type { Connection } from './stream/useTableStream.ts'
import { useKept } from './useKept.ts'

interface Props {
  state: TableState
  connection: Connection
}

// A running session: the story, the input and the party's state.
export function Game({ state, connection }: Props) {
  const t = useStrings()
  const [sendError, setSendError] = useState<string | null>(null)
  const [editingParty, setEditingParty] = useState(false)
  const [saves, setSaves] = useState<'save' | 'open' | null>(null)
  const [listingShown, setListingShown] = useState(false)
  const [viewed, setViewed] = useState<Viewable | null>(null)
  const [viewingSketch, setViewingSketch] = useState(false)
  const [paneShare, setPaneShare] = useKept('state-pane-share', PANE_SHARE)
  // The party has travelled: a map opened before does not come back by itself.
  if (viewingSketch && !state.sketch) setViewingSketch(false)
  const shown = shownItems(state)
  const shownTitle = state.sketch ? t.sketch.list : t.shown.list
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

  // The game is saved after every turn, so leaving loses nothing. The stream
  // then says that no session is running, on every open page.
  async function leave() {
    const response = await sendJson('DELETE', '/api/session')
    if (!response?.ok) setSendError(t.party.unreachable)
  }

  return (
    <div className="table" style={{ '--pane-share': paneShare } as CSSProperties}>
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
        {(shown.length > 0 || state.sketch) && (
          <button type="button" className="party-button" onClick={() => setListingShown(true)}>
            {shownTitle}
          </button>
        )}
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
            <button type="button" className="party-button" onClick={() => setSaves('save')}>
              {t.header.saveAs}
            </button>
            <button type="button" className="party-button" onClick={() => setSaves('open')}>
              {t.header.open}
            </button>
            <button
              type="button"
              className="party-button"
              disabled={state.busy}
              onClick={() => void leave()}
            >
              {t.header.startScreen}
            </button>
          </>
        )}
      </Header>

      <StateStrip party={state.party} encounter={state.encounter} />

      <main className="story">
        <Narration turns={state.turns} party={state.party} onOpen={setViewed} />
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
        {state.notSaved && <p role="alert">{t.notSaved}</p>}
        {state.party.length > 0 && (
          <ActionForm
            party={state.party}
            encounter={state.encounter}
            busy={state.busy}
            onDeclare={declare}
          />
        )}
      </main>

      <PaneDivider share={paneShare} onChange={setPaneShare} />
      <StatusPanel
        party={state.party}
        encounter={state.encounter}
        people={state.people}
        quests={state.quests}
        onOpen={setViewed}
      />

      {editingParty && !partyFixed && (
        <PartyDialog
          party={state.party}
          confirm={t.party.save}
          onConfirm={saveParty}
          onClose={() => setEditingParty(false)}
        />
      )}
      {listingShown && (
        <ShownDialog
          title={shownTitle}
          items={shown}
          sketch={state.sketch}
          onOpen={(item) => {
            setListingShown(false)
            setViewed(item)
          }}
          onOpenSketch={() => {
            setListingShown(false)
            setViewingSketch(true)
          }}
          onClose={() => setListingShown(false)}
        />
      )}
      {viewed && <Viewer item={viewed} onClose={() => setViewed(null)} />}
      {viewingSketch && state.sketch && (
        <SketchViewer sketch={state.sketch} onClose={() => setViewingSketch(false)} />
      )}
      {saves === 'save' && <SaveDialog busy={state.busy} onClose={() => setSaves(null)} />}
      {saves === 'open' && <OpenDialog busy={state.busy} onClose={() => setSaves(null)} />}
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

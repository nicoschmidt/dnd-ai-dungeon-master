import { type ReactNode, useEffect, useState } from 'react'

import {
  JOURNAL_RECORD_TYPES,
  type Configuration,
  type Opponent,
  type PlanUpdated,
  type QuestStarted,
  type RowsDrawn,
  type SceneBlock,
  type SceneCheck,
  type SceneEncounter,
  type SceneStarted,
} from '../contract/journal.ts'
import { useStrings } from '../language/strings.ts'
import { useEventStream } from '../stream/useEventStream.ts'
import {
  applyRecord,
  describeRoll,
  initialGameMasterState,
  tokens,
  type Discovery,
  type Ending,
  type QuestStep,
  type ToolCallEntry,
  type TurnEntry,
} from './gmState.ts'

type Availability = 'checking' | 'on' | 'off' | 'unreachable'
type CredentialMode = Configuration['credential_mode']

// The game master view, /gm: everything the table does not see, rendered from
// the journal's records on the game master's stream and from nothing else
// (ADR-0006). The only control is the credential switch (ADR-0007).
export function GameMasterView() {
  const t = useStrings()
  const [availability, setAvailability] = useState<Availability>('checking')

  useEffect(() => {
    fetch('/api/gm/view')
      .then((response) => response.json())
      .then((body: { enabled?: unknown }) => setAvailability(body.enabled === true ? 'on' : 'off'))
      .catch(() => setAvailability('unreachable'))
  }, [])

  if (availability === 'on') return <LiveView />
  return (
    <div className="gm">
      <Header />
      <p className="gm-notice" role={availability === 'checking' ? 'status' : 'alert'}>
        {t.gm[availability]}
      </p>
    </div>
  )
}

function LiveView() {
  const t = useStrings()
  const { state, connection } = useEventStream(
    '/api/gm/stream',
    JOURNAL_RECORD_TYPES,
    applyRecord,
    initialGameMasterState,
  )

  return (
    <div className="gm">
      <Header>
        {state.seed !== null && <span className="gm-seed">{t.gm.seed(String(state.seed))}</span>}
        <p className={`connection ${connection}`}>
          <span className="dot" aria-hidden="true" />
          {t.connection[connection]}
        </p>
      </Header>
      <div className="gm-side">
        <OpponentPanel opponents={state.opponents} />
        <PlanPanel plans={state.plans} />
        <CredentialPanel mode={state.credentialMode} configuration={state.configuration} />
      </div>
      <div className="gm-log">
        {state.quests.map((quest) => (
          <QuestPanel
            key={quest.quest}
            quest={quest}
            steps={state.questSteps[quest.quest] ?? []}
          />
        ))}
        {state.scene && (
          <ScenePanel scene={state.scene} discovered={state.discovered} played={state.played} />
        )}
        <TablesPanel tables={Object.values(state.drawn)} />
        <TurnsPanel turns={state.turns} />
        <CallsPanel calls={state.calls} />
      </div>
    </div>
  )
}

function Header({ children }: { children?: ReactNode }) {
  const t = useStrings()
  return (
    <header className="table-header gm-header">
      <h1 className="brand">{t.gm.title}</h1>
      {children}
      <a className="secondary" href="/">
        {t.gm.toTable}
      </a>
    </header>
  )
}

function OpponentPanel({ opponents }: { opponents: Opponent[] }) {
  const t = useStrings()
  return (
    <section className="gm-panel" aria-labelledby="gm-opponent">
      <h2 id="gm-opponent" className="eyebrow">
        {t.gm.opponent}
      </h2>
      {opponents.length === 0 ? (
        <p className="gm-empty">{t.gm.noOpponent}</p>
      ) : (
        opponents.map((opponent) => (
          <div key={opponent.id} className="gm-opponent">
            <p className="gm-name">
              {opponent.name}
              {opponent.seen_as && ` – ${t.gm.seenAs(opponent.seen_as)}`}
              {opponent.left && ` (${t.state.gone})`}
            </p>
            <dl className="gm-facts">
              <dt>{t.gm.armourClass}</dt>
              <dd>{opponent.armour_class}</dd>
              <dt>{t.gm.hitPoints}</dt>
              <dd>
                {opponent.current_hit_points} / {opponent.max_hit_points}
              </dd>
              <dt>{t.gm.initiative}</dt>
              <dd>{opponent.initiative}</dd>
              <dt>{t.gm.attacksThisTurn}</dt>
              <dd>{opponent.attacks_this_turn}</dd>
              <dt>{t.gm.conditions}</dt>
              <dd>
                {opponent.conditions.length === 0
                  ? t.gm.none
                  : opponent.conditions.map((c) => t.conditions[c]).join(', ')}
              </dd>
            </dl>
          </div>
        ))
      )}
    </section>
  )
}

// A quest with what the table is not sent of it, and when it came to stand as it does.
function QuestPanel({ quest, steps }: { quest: QuestStarted; steps: QuestStep[] }) {
  const t = useStrings()
  const parts: [string, string[]][] = [
    [t.gm.objective, quest.objective],
    [t.gm.reward, quest.reward],
    [t.gm.notes, quest.gm_notes],
  ]
  const heading = `gm-quest-${quest.quest}`
  return (
    <section className="gm-panel" aria-labelledby={heading}>
      <h2 id={heading} className="eyebrow">
        {t.gm.quest(quest.name)}
      </h2>
      {steps.length === 0 ? (
        <p className="gm-empty">{t.gm.notAccepted}</p>
      ) : (
        <ol className="gm-entries" aria-label={t.gm.questSteps}>
          {steps.map(({ state, at, toolCall }) => (
            <li key={state} className="gm-entry">
              <p className="gm-entry-head">
                <strong>{t.quest[state]}</strong>
                <span className="gm-discovered">
                  {toolCall !== null && t.gm.byCall(toolCall)}{' '}
                  <time dateTime={at}>{clock(at)}</time>
                </span>
              </p>
            </li>
          ))}
        </ol>
      )}
      {parts
        .filter(([, text]) => text.length > 0)
        .map(([heading, text]) => (
          <p key={heading}>
            <span className="gm-empty">{heading}: </span>
            {text.join(' ')}
          </p>
        ))}
    </section>
  )
}

// The scene's read-aloud blocks, secrets, secret ways and encounters, grouped by
// area in the package's order, each marked discovered or played, or not. Read-only.
function ScenePanel({
  scene,
  discovered,
  played,
}: {
  scene: SceneStarted
  discovered: Record<string, Discovery>
  played: Record<string, Ending>
}) {
  const t = useStrings()
  const areaName = (path: string) => {
    const area = scene.areas.find((a) => a.path === path)
    return area ? areaTitle(area) : path
  }
  return (
    <section className="gm-panel" aria-labelledby="gm-scene">
      <h2 id="gm-scene" className="eyebrow">
        {t.gm.scene(scene.name)}
      </h2>
      {scene.on_the_way.length > 0 && (
        <SceneGroup title={t.gm.onTheWay}>
          <EncounterEntries encounters={scene.on_the_way} played={played} />
        </SceneGroup>
      )}
      {scene.arrival.length > 0 && (
        <SceneGroup title={t.gm.arrival}>
          {scene.arrival.map((block) => (
            <BlockEntry key={block.path} block={block} discovery={discovered[block.path]} />
          ))}
        </SceneGroup>
      )}
      {scene.areas
        .filter(
          (a) =>
            a.read_aloud.length + a.secrets.length + a.connections.length + a.encounters.length > 0,
        )
        .map((area) => (
          <SceneGroup key={area.path} title={areaTitle(area)}>
            {area.read_aloud.map((block) => (
              <BlockEntry key={block.path} block={block} discovery={discovered[block.path]} />
            ))}
            {area.secrets.map((secret) => (
              <SceneEntry
                key={secret.path}
                kind={t.gm.secret}
                path={secret.path}
                discovery={discovered[secret.path]}
              >
                {secret.gm_notes.map((note, i) => (
                  <p key={i}>{note}</p>
                ))}
                {secret.check && (
                  <p className="gm-empty">
                    {t.gm.foundWith}: {checkText(secret.check)}
                  </p>
                )}
                {secret.on_discovery.map((block) => (
                  <p key={block.path} className="gm-read-aloud">
                    <span className="gm-empty">{t.gm.onDiscovery}: </span>
                    {block.text.join(' ')}
                  </p>
                ))}
              </SceneEntry>
            ))}
            {area.connections.map((way) => (
              <SceneEntry
                key={`${way.secret}→${way.to}`}
                kind={t.gm.secretWay}
                path={way.secret}
                discovery={discovered[way.secret]}
                pending={t.gm.unknown}
              >
                <p>
                  {t.gm.wayTo(areaName(way.to))}
                  {[way.via, way.direction].filter(Boolean).map((part) => `, ${part}`)}
                </p>
              </SceneEntry>
            ))}
            <EncounterEntries encounters={area.encounters} played={played} />
          </SceneGroup>
        ))}
      {scene.leaving.length > 0 && (
        <SceneGroup title={t.gm.leaving}>
          <EncounterEntries encounters={scene.leaving} played={played} />
        </SceneGroup>
      )}
    </section>
  )
}

// Each encounter, set apart until it was played, then with how it ended.
function EncounterEntries({
  encounters,
  played,
}: {
  encounters: SceneEncounter[]
  played: Record<string, Ending>
}) {
  const t = useStrings()
  return encounters.map(({ path, trigger }) => {
    const ending = played[path]
    return (
      <SceneEntry
        key={path}
        kind={t.gm.encounter}
        path={path}
        discovery={ending}
        how={ending && t.gm.played(t.gm.outcomes[ending.outcome])}
        pending={t.gm.notPlayed}
      >
        {trigger.length > 0 && (
          <p className="gm-empty">
            {t.gm.when}: {trigger.join(' ')}
          </p>
        )}
      </SceneEntry>
    )
  })
}

function SceneGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="gm-scene-group">
      <h3 className="gm-name">{title}</h3>
      <ul className="gm-entries" aria-label={title}>
        {children}
      </ul>
    </div>
  )
}

function BlockEntry({ block, discovery }: { block: SceneBlock; discovery?: Discovery }) {
  const t = useStrings()
  return (
    <SceneEntry kind={t.gm.readAloud} path={block.path} discovery={discovery}>
      {block.when.length > 0 && (
        <p className="gm-empty">
          {t.gm.when}: {block.when.join(' ')}
        </p>
      )}
      <p className="gm-read-aloud">{block.text.join(' ')}</p>
    </SceneEntry>
  )
}

// One entry: set apart until it is revealed or played, then with when and by
// which call, or with `how`.
function SceneEntry({
  kind,
  path,
  discovery,
  how,
  pending,
  children,
}: {
  kind: string
  path: string
  discovery?: Discovery
  how?: string
  pending?: string
  children: ReactNode
}) {
  const t = useStrings()
  return (
    <li className={discovery ? 'gm-entry' : 'gm-entry undiscovered'} aria-label={`${kind} ${path}`}>
      <p className="gm-entry-head">
        <strong>{kind}</strong>
        <span className="gm-code">{path}</span>
        {discovery ? (
          <span className="gm-discovered">
            {how ?? (discovery.toolCall !== null && t.gm.revealedBy(discovery.toolCall))}{' '}
            <time dateTime={discovery.at}>{clock(discovery.at)}</time>
          </span>
        ) : (
          <span className="tag">{pending ?? t.gm.undiscovered}</span>
        )}
      </p>
      {children}
    </li>
  )
}

// What has come up on the tables whose rows come up only once: what the party
// has heard, and whether it is true.
function TablesPanel({ tables }: { tables: RowsDrawn[] }) {
  const t = useStrings()
  if (tables.length === 0) return null
  return (
    <section className="gm-panel" aria-labelledby="gm-tables">
      <h2 id="gm-tables" className="eyebrow">
        {t.gm.tables}
      </h2>
      {tables.map(({ table, name, rows, left }) => (
        <SceneGroup key={table} title={`${name} (${t.gm.rowsLeft(left)})`}>
          {rows.map(({ first, last, text, true: isTrue }) => (
            <li key={first} className="gm-entry">
              <p className="gm-entry-head">
                <strong>{first === last ? first : `${first}–${last}`}</strong>
                {isTrue !== null && (
                  <span className="tag">{isTrue ? t.gm.rumourTrue : t.gm.rumourFalse}</span>
                )}
              </p>
              <p>{text.join(' ')}</p>
            </li>
          ))}
        </SceneGroup>
      ))}
    </section>
  )
}

function areaTitle(area: { label: string | null; name: string }): string {
  return area.label ? `${area.label} ${area.name}` : area.name
}

function checkText(check: SceneCheck): string {
  const kind = check.save ? 'save' : check.skill ? `(${check.skill})` : 'check'
  return `${check.ability} ${kind} DC ${check.dc}`
}

function PlanPanel({ plans }: { plans: PlanUpdated[] }) {
  const t = useStrings()
  const current = plans.at(-1)
  const earlier = plans.slice(0, -1).reverse()
  return (
    <section className="gm-panel" aria-labelledby="gm-plan">
      <h2 id="gm-plan" className="eyebrow">
        {t.gm.plan}
      </h2>
      {current === undefined ? (
        <p className="gm-empty">{t.gm.noPlan}</p>
      ) : (
        <p className="gm-plan">{current.plan}</p>
      )}
      {earlier.length > 0 && (
        <details>
          <summary>{t.gm.earlierPlans}</summary>
          <ol className="gm-plans" aria-label={t.gm.earlierPlans}>
            {earlier.map((plan) => (
              <li key={plan.seq}>
                <time dateTime={plan.at}>{clock(plan.at)}</time> {plan.plan}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  )
}

function CredentialPanel({
  mode,
  configuration,
}: {
  mode: CredentialMode | null
  configuration: Configuration | null
}) {
  const t = useStrings()
  const [problem, setProblem] = useState<string | null>(null)

  async function choose(choice: CredentialMode) {
    const response = await fetch('/api/session/credentials', {
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ mode: choice }),
    }).catch(() => null)
    if (response?.ok) setProblem(null)
    else setProblem(response?.status === 422 ? t.gm.noKey : t.gm.switchFailed)
  }

  const modes: CredentialMode[] = ['subscription', 'api_key']
  return (
    <section className="gm-panel" aria-labelledby="gm-credential">
      <h2 id="gm-credential" className="eyebrow">
        {t.gm.credential}
      </h2>
      <div className="gm-switch" role="group" aria-label={t.gm.activeMode}>
        {modes.map((choice) => (
          <button
            key={choice}
            type="button"
            className="secondary"
            aria-pressed={choice === mode}
            disabled={choice === 'api_key' && configuration?.api_key_configured === false}
            onClick={() => void choose(choice)}
          >
            {t.gm.modes[choice]}
          </button>
        ))}
      </div>
      <p className="gm-empty">{t.gm.nextTurn}</p>
      {problem && <p role="alert">{problem}</p>}
    </section>
  )
}

function TurnsPanel({ turns }: { turns: TurnEntry[] }) {
  const t = useStrings()
  return (
    <section className="gm-panel" aria-labelledby="gm-turns">
      <h2 id="gm-turns" className="eyebrow">
        {t.gm.turns}
      </h2>
      {turns.length === 0 ? (
        <p className="gm-empty">{t.gm.noTurns}</p>
      ) : (
        <ol className="gm-entries" aria-label={t.gm.turns} reversed>
          {turns
            .map((entry, index) => ({ entry, index }))
            .reverse()
            .map(({ entry: { turn, cost }, index }) => {
              const used = tokens(turn)
              return (
                <li key={turn.seq} className="gm-entry">
                  <p className="gm-entry-head">
                    <strong>{t.gm.turn(index + 1)}</strong>
                    <span>{turn.action?.text ?? t.gm.opening}</span>
                  </p>
                  <p className="gm-entry-facts">
                    <span>{turn.model ?? t.gm.noModel}</span>
                    {turn.credential_mode && <span>{t.gm.modes[turn.credential_mode]}</span>}
                    {used && <span>{t.gm.tokens(used.input, used.output, used.cached)}</span>}
                    {cost !== null && (
                      <span>
                        {t.gm.cost} {usd(cost)}
                      </span>
                    )}
                    <span>{t.gm.latency((turn.latency_ms / 1000).toFixed(1))}</span>
                  </p>
                  {turn.error && (
                    <p role="alert">
                      {t.gm.error}: {turn.error}
                    </p>
                  )}
                </li>
              )
            })}
        </ol>
      )}
    </section>
  )
}

function CallsPanel({ calls }: { calls: ToolCallEntry[] }) {
  const t = useStrings()
  return (
    <section className="gm-panel" aria-labelledby="gm-calls">
      <h2 id="gm-calls" className="eyebrow">
        {t.gm.calls}
      </h2>
      {calls.length === 0 ? (
        <p className="gm-empty">{t.gm.noCalls}</p>
      ) : (
        <ol className="gm-entries" aria-label={t.gm.calls}>
          {[...calls].reverse().map(({ call, rolls }) => {
            const { rolls: _rolls, ...result } = call.result
            return (
              <li key={call.seq} className={call.ok ? 'gm-entry' : 'gm-entry refused'}>
                <p className="gm-entry-head">
                  <strong className="gm-code">{call.name}</strong>
                  {!call.ok && <span className="tag">{t.gm.refused}</span>}
                  <time dateTime={call.at}>{clock(call.at)}</time>
                </p>
                <p className="gm-code" aria-label={t.gm.arguments}>
                  {JSON.stringify(call.arguments)}
                </p>
                {rolls.length > 0 && (
                  <ul className="gm-rolls" aria-label={t.gm.rolls}>
                    {rolls.map((roll) => (
                      <li key={roll.seq}>{describeRoll(roll, t.gm.rollModes)}</li>
                    ))}
                  </ul>
                )}
                {call.ok ? (
                  Object.keys(result).length > 0 && (
                    <p className="gm-code" aria-label={t.gm.result}>
                      {JSON.stringify(result)}
                    </p>
                  )
                ) : (
                  <p role="note">{call.reason}</p>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

function usd(amount: number): string {
  return `$${amount.toFixed(4)}`
}

function clock(at: string): string {
  return new Date(at).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

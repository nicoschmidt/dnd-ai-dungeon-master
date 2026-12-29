import type { Character, Combatant, Encounter, Person, QuestProgress } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'
import { imageUrl, portraitUrl, type Viewable } from '../shown/presentation.ts'
import { actingCharacterId, currentCombatant } from '../stream/tableState.ts'
import { useKept } from '../useKept.ts'
import { Avatar } from './Avatar.tsx'
import { PortraitSwitch } from './PortraitSwitch.tsx'
import { avatarColour, hitPointBar, hitPointSummary, roundLabel } from './presentation.ts'

interface Props {
  party: Character[]
  encounter: Encounter | null
  people: Person[]
  quests: QuestProgress[]
  onOpen: (item: Viewable) => void
}

// The state pane: the fight, the party, its quest and the people it has met, as
// the backend holds them. Rendered from `party_updated`, `encounter_updated`,
// `quests_updated` and `people_updated` and from nothing else: what is here came through a tool,
// never out of the narration (ADR-0005, commitment 2).
export function StatusPanel({ party, encounter, people, quests, onOpen }: Props) {
  const t = useStrings()
  const acting = actingCharacterId(encounter)
  const [large, setLarge] = useKept('large-portraits-party', false)

  return (
    <aside className="state-pane" aria-label={t.state.label}>
      {encounter && <Fight encounter={encounter} party={party} onOpen={onOpen} />}
      <section aria-labelledby="party-heading">
        <div className="head">
          <h2 id="party-heading" className="eyebrow">
            {t.state.party}
          </h2>
          <PortraitSwitch large={large} onChange={setLarge} />
        </div>
        {party.length === 0 ? (
          <p>{t.state.noCharacters}</p>
        ) : (
          <ul
            className={large ? 'cards large-portraits' : 'cards'}
            aria-label={t.state.characters}
          >
            {party.map((character) => (
              <CharacterCard
                key={character.id}
                character={character}
                party={party}
                acting={character.id === acting}
                onOpen={onOpen}
              />
            ))}
          </ul>
        )}
      </section>
      {quests.length > 0 && <Quests quests={quests} />}
      {people.length > 0 && <People people={people} onOpen={onOpen} />}
    </aside>
  )
}

// By name and how it stands: what a quest is about reaches the table in the story.
function Quests({ quests }: Pick<Props, 'quests'>) {
  const t = useStrings()
  return (
    <section aria-labelledby="quest-heading">
      <h2 id="quest-heading" className="eyebrow">
        {t.state.quest}
      </h2>
      <ul className="quests" aria-labelledby="quest-heading">
        {quests.map(({ id, name, state }) => (
          <li key={id}>
            <span className="name">{name}</span>
            <span className="tag">{t.quest[state]}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function People({ people, onOpen }: Pick<Props, 'people' | 'onOpen'>) {
  const t = useStrings()
  const [large, setLarge] = useKept('large-portraits-people', false)

  return (
    <section aria-labelledby="people-heading">
      <div className="head">
        <h2 id="people-heading" className="eyebrow">
          {t.state.people}
        </h2>
        <PortraitSwitch large={large} onChange={setLarge} />
      </div>
      <ul
        className={large ? 'people large-portraits' : 'people'}
        aria-labelledby="people-heading"
      >
        {people.map(({ name, portrait }, index) => (
          <li key={index}>
            <Avatar name={name} portrait={portrait && imageUrl(portrait)} onOpen={onOpen} />
            <span className="name">{name}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface FightProps {
  encounter: Encounter
  party: Character[]
  onOpen: (item: Viewable) => void
}

// The opponents appear by name and portrait, and as down or gone once they are: their
// numbers are hidden information and are not in `encounter_updated` at all.
// Until the turn order is fixed, they are listed alone.
function Fight({ encounter, party, onOpen }: FightProps) {
  const t = useStrings()
  const [large, setLarge] = useKept('large-portraits-fight', false)
  const current = currentCombatant(encounter)
  const opponents = new Map(encounter.opponents.map((o) => [o.id, o]))
  const ordered = encounter.turn_order.length > 0
  const List = ordered ? 'ol' : 'ul'
  const combatants: Combatant[] = ordered
    ? encounter.turn_order
    : encounter.opponents.map(({ id, name }) => ({ kind: 'opponent', id, name }))

  return (
    <section aria-labelledby="fight-heading">
      <div className="head">
        <h2 id="fight-heading" className="eyebrow">
          {t.state.fight}
        </h2>
        <PortraitSwitch large={large} onChange={setLarge} />
        <span className="round-label">{roundLabel(encounter, t)}</span>
      </div>
      <List
        className={large ? 'turn-order large-portraits' : 'turn-order'}
        aria-label={ordered ? t.state.turnOrder : t.state.opponents}
      >
        {combatants.map((combatant, index) => {
          const { kind, id, name } = combatant
          const opponent = kind === 'opponent' ? opponents.get(id) : undefined
          const character = kind === 'character' ? party.find((c) => c.id === id) : undefined
          return (
            <li
              key={`${kind}:${id}`}
              className={opponent?.down ? 'down' : opponent?.left ? 'gone' : undefined}
              aria-current={combatant === current ? 'step' : undefined}
            >
              {ordered && (
                <span className="position" aria-hidden="true">
                  {index + 1}
                </span>
              )}
              <Avatar
                name={name}
                colour={kind === 'character' ? avatarColour(id, party) : undefined}
                portrait={
                  character
                    ? character.portrait && portraitUrl(character.portrait)
                    : opponent?.portrait && imageUrl(opponent.portrait)
                }
                small
                onOpen={onOpen}
              />
              <span className="name">{name}</span>
              {combatant === current ? (
                <span className="tag">{t.state.onTurn}</span>
              ) : (
                kind === 'opponent' && (
                  <span className="opponent">
                    {opponent?.down
                      ? t.state.down
                      : opponent?.left
                        ? t.state.gone
                        : t.state.opponent}
                  </span>
                )
              )}
            </li>
          )
        })}
      </List>
    </section>
  )
}

interface CardProps {
  character: Character
  party: Character[]
  acting: boolean
  onOpen: (item: Viewable) => void
}

function CharacterCard({ character, party, acting, onOpen }: CardProps) {
  const t = useStrings()
  const down = character.current_hit_points === 0
  const bar = hitPointBar(character)
  const percent = (share: number) => `${share * 100}%`

  return (
    <li className={down ? 'card down' : 'card'} aria-current={acting ? 'true' : undefined}>
      <div className="top">
        <Avatar
          name={character.name}
          colour={avatarColour(character.id, party)}
          portrait={character.portrait && portraitUrl(character.portrait)}
          onOpen={onOpen}
        />
        <div className="who">
          <div className="line">
            <span className="name">{character.name}</span>
            {acting && <span className="badge">{t.state.onTurn}</span>}
          </div>
          <div className="class">
            {character.character_class} · {t.state.level(character.level)}
          </div>
        </div>
        <div className="armour-class" title={t.state.armourClass}>
          <small>{t.state.armourClassShort}</small>
          <b>{character.armour_class}</b>
        </div>
      </div>
      <div className="hit-points">
        <div className="numbers">
          <span>{t.state.hitPoints}</span>
          <span>
            <strong>{character.current_hit_points}</strong>
            <span className="max"> / {character.max_hit_points}</span>
            {character.temporary_hit_points > 0 && (
              <span className="temporary"> {t.state.temporary(character.temporary_hit_points)}</span>
            )}
          </span>
        </div>
        <div
          className={bar.low ? 'bar low' : 'bar'}
          role="img"
          aria-label={hitPointSummary(character, t)}
        >
          <div className="current" style={{ width: percent(bar.current) }} />
          <div className="temporary-segment" style={{ width: percent(bar.temporary) }} />
        </div>
      </div>
      {character.conditions.length > 0 && (
        <p className="conditions" aria-label={t.state.conditions}>
          {character.conditions.map((condition) => (
            <span key={condition}>{t.conditions[condition]}</span>
          ))}
        </p>
      )}
    </li>
  )
}

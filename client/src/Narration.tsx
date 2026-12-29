import { useLayoutEffect, useRef } from 'react'

import type { Character } from './contract/index.ts'
import { useStrings } from './language/strings.ts'
import { Avatar } from './party/Avatar.tsx'
import { avatarColour } from './party/presentation.ts'
import { portraitUrl, type Viewable } from './shown/presentation.ts'
import { ShownCard } from './shown/ShownCard.tsx'
import type { Passage, Turn } from './stream/tableState.ts'

interface Props {
  turns: Turn[]
  party: Character[]
  onOpen: (item: Viewable) => void
}

// How close to the end, in pixels, still counts as reading at the end. A
// little slack absorbs rounding; a turn of the mouse wheel is well beyond it.
const AT_END = 16

// The story so far. It follows new text while the reader is at its end, and
// stays where it is while the reader has scrolled up to read something again.
export function Narration({ turns, party, onOpen }: Props) {
  const t = useStrings()
  const pane = useRef<HTMLElement>(null)
  const following = useRef(true)

  function noteWhereTheReaderIs() {
    const el = pane.current
    if (el) following.current = el.scrollHeight - el.scrollTop - el.clientHeight <= AT_END
  }

  // Also once a picture has loaded, which has no height before.
  function follow() {
    const el = pane.current
    if (el && following.current) el.scrollTop = el.scrollHeight
  }

  useLayoutEffect(follow, [turns])

  function passageOf(passage: Passage, key: number) {
    switch (passage.kind) {
      case 'narration':
        return (
          <p key={key} className="told">
            {passage.text}
          </p>
        )
      case 'read_aloud':
        return (
          <blockquote key={key} className="read-aloud" aria-label={t.narration.readAloud}>
            {passage.text.map((paragraph, i) => (
              <p key={i}>{paragraph}</p>
            ))}
          </blockquote>
        )
      case 'shown':
        return <ShownCard key={key} item={passage.item} onOpen={onOpen} onLoad={follow} />
    }
  }

  return (
    <section
      ref={pane}
      className="narration"
      aria-label={t.narration.label}
      aria-live="polite"
      onScroll={noteWhereTheReaderIs}
    >
      <div className="column">
        {turns.length === 0 && <p className="empty">{t.narration.empty}</p>}
        {turns.map((turn) => {
          const { action, speaker } = turn
          // Whoever has left the party since keeps their name, without colour and portrait.
          const character = party.find((c) => c.id === action?.character_id)
          return (
            <article key={turn.id} className="turn">
              {action && (
                <div className="declared">
                  {speaker && (
                    <Avatar
                      name={speaker}
                      colour={character && avatarColour(character.id, party)}
                      portrait={character?.portrait && portraitUrl(character.portrait)}
                      small
                      onOpen={onOpen}
                    />
                  )}
                  <p>
                    {speaker && <strong>{speaker}</strong>}
                    {speaker && ' — '}
                    {action.text}
                  </p>
                </div>
              )}
              {turn.passages.map(passageOf)}
              {!turn.finished && <p className="speaking">{t.narration.speaking}</p>}
            </article>
          )
        })}
      </div>
    </section>
  )
}

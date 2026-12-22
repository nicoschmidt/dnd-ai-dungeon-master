import { useLayoutEffect, useRef } from 'react'

import type { Character } from './contract/index.ts'
import { useStrings } from './language/strings.ts'
import { Avatar } from './party/Avatar.tsx'
import type { Turn } from './stream/tableState.ts'

interface Props {
  turns: Turn[]
  party: Character[]
}

// How close to the end, in pixels, still counts as reading at the end. A
// little slack absorbs rounding; a turn of the mouse wheel is well beyond it.
const AT_END = 16

// The story so far. It follows new text while the reader is at its end, and
// stays where it is while the reader has scrolled up to read something again.
export function Narration({ turns, party }: Props) {
  const t = useStrings()
  const pane = useRef<HTMLElement>(null)
  const following = useRef(true)

  function noteWhereTheReaderIs() {
    const el = pane.current
    if (el) following.current = el.scrollHeight - el.scrollTop - el.clientHeight <= AT_END
  }

  useLayoutEffect(() => {
    const el = pane.current
    if (el && following.current) el.scrollTop = el.scrollHeight
  }, [turns])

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
          const { action } = turn
          const speaker = party.find((c) => c.id === action?.character_id)
          return (
            <article key={turn.id} className="turn">
              {action && (
                <div className="declared">
                  {speaker && <Avatar character={speaker} party={party} small />}
                  <p>
                    {speaker && <strong>{speaker.name}</strong>}
                    {speaker && ' — '}
                    {action.text}
                  </p>
                </div>
              )}
              {turn.passages.map((passage, i) =>
                passage.kind === 'narration' ? (
                  <p key={i} className="told">
                    {passage.text}
                  </p>
                ) : (
                  <blockquote key={i} className="read-aloud" aria-label={t.narration.readAloud}>
                    {passage.text.map((paragraph, j) => (
                      <p key={j}>{paragraph}</p>
                    ))}
                  </blockquote>
                ),
              )}
              {!turn.finished && <p className="speaking">{t.narration.speaking}</p>}
            </article>
          )
        })}
      </div>
    </section>
  )
}

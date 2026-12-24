import { useState } from 'react'

import { useStrings } from '../language/strings.ts'
import type { Viewable } from '../shown/presentation.ts'
import { initials } from './presentation.ts'

interface Props {
  name: string
  // One of the colours in index.css; without one, it is neutral.
  colour?: number
  // The address of the image.
  portrait?: string | null
  small?: boolean
  onOpen?: (item: Viewable) => void
}

// Someone's portrait, which opens large, or their initials: without a
// portrait, and when it does not load.
export function Avatar({ name, colour, portrait = null, small = false, onOpen }: Props) {
  const t = useStrings()
  const [failed, setFailed] = useState<string | null>(null)
  const className = `avatar${colour ? ` avatar-${colour}` : ''}${small ? ' small' : ''}`
  if (portrait === null || portrait === failed) {
    return (
      <span className={className} aria-hidden="true">
        {initials(name)}
      </span>
    )
  }
  return (
    <button
      type="button"
      className={className}
      aria-label={t.shown.enlarge(name)}
      onClick={() => onOpen?.({ name, image: portrait, caption: null, text: [] })}
    >
      <img src={portrait} alt="" onError={() => setFailed(portrait)} />
    </button>
  )
}

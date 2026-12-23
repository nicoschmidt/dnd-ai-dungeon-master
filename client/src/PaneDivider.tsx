import type { KeyboardEvent, PointerEvent } from 'react'

import { useStrings } from './language/strings.ts'

// The state pane's share of the window's width, in percent.
export const PANE_SHARE = 28
const LARGEST = 50
const STEPS: Record<string, number> = { ArrowLeft: 2, ArrowRight: -2 }

interface Props {
  share: number
  onChange: (share: number) => void
}

// The border between the story and the state pane, to drag or to move with the
// arrow keys. A double click puts it back. The smallest width is in index.css.
export function PaneDivider({ share, onChange }: Props) {
  const t = useStrings()

  const moveTo = (x: number) =>
    onChange(Math.min(LARGEST, Math.max(0, (1 - x / window.innerWidth) * 100)))

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) moveTo(event.clientX)
  }

  // From where the border is drawn, which the smallest width may decide.
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const step = STEPS[event.key]
    if (step === undefined) return
    event.preventDefault()
    const { left, width } = event.currentTarget.getBoundingClientRect()
    moveTo(left + width / 2 - (step / 100) * window.innerWidth)
  }

  return (
    <div
      className="pane-divider"
      role="separator"
      aria-orientation="vertical"
      aria-label={t.state.width}
      aria-valuenow={Math.round(share)}
      aria-valuemin={0}
      aria-valuemax={LARGEST}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onDoubleClick={() => onChange(PANE_SHARE)}
      onKeyDown={onKeyDown}
    />
  )
}

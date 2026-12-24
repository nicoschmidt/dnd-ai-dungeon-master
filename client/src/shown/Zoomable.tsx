import {
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'

import { useStrings } from '../language/strings.ts'

const STEP = 1.5
const LARGEST = 8

const KEYS: Record<string, number> = { '+': STEP, '=': STEP, '-': 1 / STEP, '0': 0 }

// What fits its frame and can be made larger: it is given its size. The frame scrolls, so
// moving works with a finger, the arrow keys and the wheel by itself; a mouse
// can also drag. It zooms with the buttons, + - 0, and Ctrl with the wheel,
// which is also what a trackpad's pinch sends.
export function Zoomable({ children }: { children: (size: CSSProperties) => ReactNode }) {
  const t = useStrings()
  const frame = useRef<HTMLDivElement>(null)
  const [zoom, setZoom] = useState(1)
  const drawn = useRef(1)

  // Zero, like everything too small, is the whole image.
  const zoomBy = (factor: number) =>
    setZoom((now) => Math.min(LARGEST, Math.max(1, now * factor)))

  // What was in the middle stays there.
  useLayoutEffect(() => {
    const el = frame.current
    if (!el) return
    const by = zoom / drawn.current
    drawn.current = zoom
    el.scrollLeft = (el.scrollLeft + el.clientWidth / 2) * by - el.clientWidth / 2
    el.scrollTop = (el.scrollTop + el.clientHeight / 2) * by - el.clientHeight / 2
  }, [zoom])

  // React listens for the wheel passively, where the browser's own zoom
  // cannot be prevented.
  useEffect(() => {
    const el = frame.current
    if (!el) return
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return
      event.preventDefault()
      zoomBy(event.deltaY < 0 ? 1.1 : 1 / 1.1)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  function onKeyDown(event: KeyboardEvent) {
    const factor = KEYS[event.key]
    // With Ctrl or Cmd these keys are the browser's own zoom.
    if (factor === undefined || event.ctrlKey || event.metaKey) return
    event.preventDefault()
    zoomBy(factor)
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.pointerType === 'mouse') event.currentTarget.setPointerCapture(event.pointerId)
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
    event.currentTarget.scrollLeft -= event.movementX
    event.currentTarget.scrollTop -= event.movementY
  }

  const size = `${zoom * 100}%`
  return (
    <div className="zoomable" onKeyDown={onKeyDown}>
      <div
        ref={frame}
        className={zoom > 1 ? 'frame zoomed' : 'frame'}
        role="group"
        aria-label={t.shown.frame}
        tabIndex={0}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
      >
        {children({ width: size, height: size })}
      </div>
      <div className="zoom">
        <button
          type="button"
          aria-label={t.shown.zoomOut}
          disabled={zoom === 1}
          onClick={() => zoomBy(1 / STEP)}
        >
          −
        </button>
        <button
          type="button"
          aria-label={t.shown.zoomIn}
          disabled={zoom === LARGEST}
          onClick={() => zoomBy(STEP)}
        >
          +
        </button>
      </div>
    </div>
  )
}

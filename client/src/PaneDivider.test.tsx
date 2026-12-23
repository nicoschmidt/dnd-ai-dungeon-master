import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { PaneDivider } from './PaneDivider.tsx'

describe('PaneDivider', () => {
  const onChange = vi.fn()

  beforeEach(() => {
    onChange.mockClear()
    window.innerWidth = 1000
    render(<PaneDivider share={28} onChange={onChange} />)
  })

  const divider = () => screen.getByRole('separator', { name: 'Width of the state' })

  it('follows the mouse while it is held, up to half the window', () => {
    let held = false
    divider().setPointerCapture = () => (held = true)
    divider().hasPointerCapture = () => held

    fireEvent.pointerMove(divider(), { clientX: 600 })
    expect(onChange).not.toHaveBeenCalled()

    fireEvent.pointerDown(divider(), { clientX: 720 })
    fireEvent.pointerMove(divider(), { clientX: 600 })
    fireEvent.pointerMove(divider(), { clientX: 100 })
    expect(onChange.mock.calls).toEqual([[40], [50]])
  })

  it('moves with the arrow keys, from where it is drawn', () => {
    divider().getBoundingClientRect = () => ({ left: 700, width: 0 }) as DOMRect

    fireEvent.keyDown(divider(), { key: 'ArrowLeft' })
    fireEvent.keyDown(divider(), { key: 'ArrowRight' })

    expect(onChange.mock.calls.map(([share]) => Math.round(share))).toEqual([32, 28])
  })

  it('goes back with a double click', () => {
    fireEvent.doubleClick(divider())

    expect(onChange).toHaveBeenCalledWith(28)
  })
})

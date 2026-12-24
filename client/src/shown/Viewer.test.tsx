import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { Shown } from '../contract/index.ts'
import { viewable } from './presentation.ts'
import { Viewer } from './Viewer.tsx'

const notice: Shown = {
  type: 'shown',
  id: 'notice',
  name: 'Notice on the board',
  text: ['WANTED: someone brave.', '— The mayor'],
  image: 'torn sheet',
  caption: 'A torn sheet',
}

function press(key: string, modifiers = {}) {
  fireEvent.keyDown(screen.getByRole('group'), { key, ...modifiers })
}

const width = () => screen.getByRole<HTMLImageElement>('img').style.width

describe('Viewer', () => {
  it('shows the picture, asked for by its id, with the name, caption and text', () => {
    render(<Viewer item={viewable(notice)} onClose={() => {}} />)

    const image = screen.getByRole('img', { name: 'Notice on the board' })
    expect(image.getAttribute('src')).toBe('/api/session/assets/torn%20sheet')
    for (const text of ['A torn sheet', ...notice.text]) expect(screen.getByText(text)).toBeTruthy()
  })

  it('zooms by the keyboard, between the whole picture and a limit', () => {
    render(<Viewer item={notice} onClose={() => {}} />)

    press('-')
    expect(width()).toBe('100%')
    press('+')
    expect(width()).toBe('150%')
    press('-')
    expect(width()).toBe('100%')
    for (let i = 0; i < 20; i++) press('+')
    expect(width()).toBe('800%')
    press('0')
    expect(width()).toBe('100%')
  })

  it('leaves the browser its own zoom', () => {
    render(<Viewer item={notice} onClose={() => {}} />)

    press('+', { metaKey: true })

    expect(width()).toBe('100%')
  })

  it('zooms by its buttons, which end where the zoom does', () => {
    render(<Viewer item={notice} onClose={() => {}} />)
    const out = screen.getByRole<HTMLButtonElement>('button', { name: 'Zoom out' })
    expect(out.disabled).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))

    expect(width()).toBe('150%')
    expect(out.disabled).toBe(false)
  })

  it('shows a handout without a picture as its text', () => {
    render(<Viewer item={{ ...notice, image: null, caption: null }} onClose={() => {}} />)

    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByText('WANTED: someone brave.')).toBeTruthy()
  })

  it('closes when the dialog does', () => {
    const onClose = vi.fn()
    render(<Viewer item={notice} onClose={onClose} />)

    fireEvent(screen.getByRole('dialog'), new Event('close'))

    expect(onClose).toHaveBeenCalledOnce()
  })
})

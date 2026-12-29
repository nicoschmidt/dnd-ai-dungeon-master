import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { CharacterEntry } from '../contract/index.ts'
import { PartyDialog } from './PartyDialog.tsx'

function character(fields: Partial<CharacterEntry>): CharacterEntry {
  return {
    name: 'Brann',
    character_class: 'Fighter',
    level: 3,
    armour_class: 16,
    max_hit_points: 28,
    current_hit_points: 28,
    temporary_hit_points: 0,
    portrait: null,
    ...fields,
  }
}

const form = { party: [], confirm: 'Save the party', onConfirm: vi.fn() }

describe('PartyDialog', () => {
  it('opens the party form as a dialog', () => {
    render(<PartyDialog {...form} onClose={vi.fn()} />)

    const dialog = screen.getByRole('dialog', { name: 'The party' })
    expect((dialog as HTMLDialogElement).open).toBe(true)
    expect(screen.getByRole('button', { name: 'Save the party' })).toBeTruthy()
  })

  it('validates the party as the form does, and stays open', () => {
    const onClose = vi.fn()
    render(<PartyDialog {...form} onClose={onClose} />)

    fireEvent.click(screen.getByRole('button', { name: 'Save the party' }))

    expect(screen.getAllByText(/./, { selector: '.error' }).length).toBeGreaterThan(0)
    expect(onClose).not.toHaveBeenCalled()
  })

  it('follows what the tools change while it is open, and keeps what was typed', () => {
    const before = [character({ name: 'Brann' }), character({ name: 'Mira' })]
    const { rerender } = render(<PartyDialog {...form} party={before} onClose={vi.fn()} />)
    const values = (name: string) =>
      screen.getAllByRole<HTMLInputElement>('textbox', { name }).map((input) => input.value)
    fireEvent.change(screen.getAllByRole('textbox', { name: 'Current hit points' })[1], {
      target: { value: '30' },
    })
    fireEvent.change(screen.getAllByRole('textbox', { name: 'Level' })[0], {
      target: { value: '4' },
    })

    const after = before.map((c) => ({ ...c, current_hit_points: 20 }))
    rerender(<PartyDialog {...form} party={after} onClose={vi.fn()} />)

    expect(values('Current hit points')).toEqual(['20', '30'])
    expect(values('Level')).toEqual(['4', '3'])
  })

  it('closes on Cancel, and when the browser closes it on Escape', () => {
    const onClose = vi.fn()
    render(<PartyDialog {...form} onClose={onClose} />)

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    fireEvent(screen.getByRole('dialog'), new Event('close'))

    expect(onClose).toHaveBeenCalledTimes(2)
  })
})

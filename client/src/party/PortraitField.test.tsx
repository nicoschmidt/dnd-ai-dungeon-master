import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { CharacterEntry, PartyEntry } from '../contract/index.ts'
import { PartyForm } from './PartyForm.tsx'

const OLD = '0'.repeat(32)
const NEW = '1'.repeat(32)

const brann: CharacterEntry = {
  name: 'Brann',
  character_class: 'Fighter',
  level: 3,
  armour_class: 16,
  max_hit_points: 28,
  current_hit_points: null,
  temporary_hit_points: 0,
  portrait: null,
}

function renderForm(portrait: string | null, answer?: Response) {
  const fetched = vi.spyOn(globalThis, 'fetch')
  if (answer) fetched.mockResolvedValue(answer)
  else fetched.mockRejectedValue(new Error('no backend'))
  const onConfirm = vi.fn<(party: PartyEntry) => Promise<null>>().mockResolvedValue(null)
  const { container } = render(
    <PartyForm
      party={[{ ...brann, portrait }]}
      confirm="Save the party"
      onConfirm={onConfirm}
      onClose={() => {}}
    />,
  )
  const choose = (file: File) =>
    fireEvent.change(container.querySelector('.portrait-field input')!, {
      target: { files: [file] },
    })
  const entered = async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Save the party' }))
    await waitFor(() => expect(onConfirm).toHaveBeenCalled())
    return onConfirm.mock.calls[0][0].characters[0].portrait
  }
  return { fetched, choose, entered, image: () => container.querySelector('.portrait-field img') }
}

const photo = new File(['a photo'], 'brann.png', { type: 'image/png' })
const kept = () => new Response(JSON.stringify({ id: NEW }), { status: 201 })

afterEach(() => {
  vi.restoreAllMocks()
})

describe('a portrait in the party form', () => {
  it('is optional', async () => {
    const { entered, image } = renderForm(null)

    expect(image()).toBeNull()
    expect(screen.queryByRole('button', { name: 'Remove the portrait of Brann' })).toBeNull()
    expect(await entered()).toBeNull()
  })

  it('is sent when it is chosen, replaces the one before, and is entered by its id', async () => {
    const { choose, entered, fetched, image } = renderForm(OLD, kept())
    expect(image()?.getAttribute('src')).toBe(`/api/portraits/${OLD}`)

    choose(photo)

    await waitFor(() => expect(image()?.getAttribute('src')).toBe(`/api/portraits/${NEW}`))
    expect(fetched).toHaveBeenCalledWith('/api/portraits', { method: 'POST', body: photo })
    expect(await entered()).toBe(NEW)
  })

  it('keeps what was typed while the image was on its way', async () => {
    const { choose, image } = renderForm(null, kept())

    choose(photo)
    fireEvent.change(screen.getByRole('textbox', { name: 'Class' }), { target: { value: 'Bard' } })

    await waitFor(() => expect(image()).not.toBeNull())
    expect(screen.getByRole<HTMLInputElement>('textbox', { name: 'Class' }).value).toBe('Bard')
  })

  it('can be removed', async () => {
    const { entered, image } = renderForm(OLD)

    fireEvent.click(screen.getByRole('button', { name: 'Remove the portrait of Brann' }))

    expect(image()).toBeNull()
    expect(await entered()).toBeNull()
  })

  it.each([
    [415, 'Brann: The file is not a PNG, JPEG or WebP image.'],
    [500, 'Brann: The portrait could not be saved.'],
    [null, 'Brann: The backend could not be reached.'],
  ])('says why it was refused, and keeps the one before (%s)', async (status, message) => {
    const { choose, image } = renderForm(OLD, status ? new Response('', { status }) : undefined)

    choose(photo)

    expect((await screen.findByRole('alert')).textContent).toBe(message)
    expect(image()?.getAttribute('src')).toBe(`/api/portraits/${OLD}`)
  })

  it('is not even sent when it is too large', async () => {
    const { choose, fetched } = renderForm(null, kept())
    const large = new File([], 'large.png')
    Object.defineProperty(large, 'size', { value: 10 * 1024 * 1024 + 1 })

    choose(large)

    expect((await screen.findByRole('alert')).textContent).toBe(
      'Brann: The image is larger than 10 MB.',
    )
    expect(fetched).not.toHaveBeenCalled()
  })
})

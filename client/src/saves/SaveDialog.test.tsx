import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { GamePlayed } from '../contract/index.ts'
import { isoDay } from '../isoDay.ts'
import { SaveDialog } from './SaveDialog.tsx'

const mill: GamePlayed = { adventure: 'The Old Mill', scene: 'The mill' }

// The backend: what is being played, and its answers to saving, one after another.
async function open({ played = mill, answers = [204], busy = false } = {}) {
  const fetch = vi.fn(async (url: string, _request?: RequestInit) =>
    url === '/api/session/game'
      ? Response.json(played)
      : new Response(null, { status: answers.shift() }),
  )
  vi.stubGlobal('fetch', fetch)
  const onClose = vi.fn()
  render(<SaveDialog busy={busy} onClose={onClose} />)
  await waitFor(() => expect(name()).not.toHaveProperty('value', ''))
  const sent = () =>
    fetch.mock.calls
      .filter(([url]) => url === '/api/session/save')
      .map(([, request]) => JSON.parse(request!.body as string))
  return { sent, onClose }
}

const name = () => screen.getByRole('textbox', { name: 'Name' })
const type = (value: string) => fireEvent.change(name(), { target: { value } })
const click = (button: string) => fireEvent.click(screen.getByRole('button', { name: button }))

afterEach(() => vi.unstubAllGlobals())

describe('saving under a name', () => {
  it('suggests the adventure, the scene and the day', async () => {
    const { sent, onClose } = await open()
    const suggested = `The Old Mill – The mill – ${isoDay(new Date())}`

    expect(name()).toHaveProperty('value', suggested)
    click('Save')

    await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
    expect(sent()).toEqual([{ name: suggested, replace: false }])
  })

  it('suggests nothing that no file can be called', async () => {
    await open({ played: { adventure: 'Who? Me: a "tale"', scene: null } })

    expect(name()).toHaveProperty('value', `Who Me a tale – ${isoDay(new Date())}`)
  })

  it('replaces a name in use only after asking, and asks again for another one', async () => {
    const { sent, onClose } = await open({ answers: [409, 409, 204] })

    type('Friday')
    click('Save')
    expect((await screen.findByRole('alert')).textContent).toBe('“Friday” already exists. Replace it?')
    type('Saturday')
    expect(screen.queryByRole('alert')).toBeNull()
    click('Save')
    await screen.findByText(/“Saturday” already exists/)
    click('Replace')

    await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
    expect(sent()).toEqual([
      { name: 'Friday', replace: false },
      { name: 'Saturday', replace: false },
      { name: 'Saturday', replace: true },
    ])
  })

  it('says why a name is refused, and when saving failed', async () => {
    const { onClose } = await open({ answers: [422, 500] })

    type('a/b')
    click('Save')
    expect((await screen.findByRole('alert')).textContent).toContain('cannot be the name of a file')
    type('ab')
    click('Save')
    expect((await screen.findByRole('alert')).textContent).toContain('could not be saved')
    expect(onClose).not.toHaveBeenCalled()
  })

  it('takes no empty name', async () => {
    await open()

    type('  ')

    expect(screen.getByRole('button', { name: 'Save' })).toHaveProperty('disabled', true)
  })

  it('says what is saved while the dungeon master is speaking', async () => {
    await open({ busy: true })

    expect(screen.getByText(/What is saved is the last finished turn/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Save' })).toHaveProperty('disabled', false)
  })
})

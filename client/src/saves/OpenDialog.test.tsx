import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { GameChoice } from '../contract/index.ts'
import { OpenDialog } from './OpenDialog.tsx'

const game: GameChoice = {
  id: 'autosave/g1',
  name: null,
  adventure: 'The Old Mill',
  quest: null,
  scene: 'The mill',
  party: ['Brann'],
  last_played: '2026-01-02T19:30:00Z',
  problem: null,
}

async function open(busy = false, status = 204) {
  const fetch = vi.fn(async (url: string, _request?: RequestInit) =>
    url === '/api/start'
      ? Response.json({ games: [game], adventures: [], party: null })
      : new Response(null, { status }),
  )
  vi.stubGlobal('fetch', fetch)
  const onClose = vi.fn()
  render(<OpenDialog busy={busy} onClose={onClose} />)
  await screen.findByRole('list', { name: 'Continue a game' })
  return { fetch, onClose }
}

afterEach(() => vi.unstubAllGlobals())

describe('opening a game from a running one', () => {
  it('opens it with one click, and closes', async () => {
    const { fetch, onClose } = await open()

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
    expect(fetch).toHaveBeenLastCalledWith(
      '/api/session/resume',
      expect.objectContaining({ method: 'POST', body: '{"game":"autosave/g1"}' }),
    )
  })

  it('waits for the end of the running turn, and says so', async () => {
    await open(true)

    expect(screen.getByText(/still speaking/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Continue' })).toHaveProperty('disabled', true)
  })

  it('stays open and says so when the game could not be opened', async () => {
    const { onClose } = await open(false, 422)

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    expect((await screen.findByRole('alert')).textContent).toContain('could not be continued')
    expect(onClose).not.toHaveBeenCalled()
  })

  it('says so when the list could not be loaded', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('offline'))))
    render(<OpenDialog busy={false} onClose={() => {}} />)

    expect((await screen.findByRole('alert')).textContent).toContain('could not be loaded')
  })
})

import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import type { TableEvent } from '../contract/index.ts'
import { useTableStream } from './useTableStream.ts'

afterEach(() => vi.unstubAllGlobals())

it('follows from one session through none into the next, and keeps nothing', () => {
  const listeners = new Map<string, (message: MessageEvent<string>) => void>()
  vi.stubGlobal(
    'EventSource',
    class {
      addEventListener(type: string, listener: (message: MessageEvent<string>) => void) {
        listeners.set(type, listener)
      }
      close() {}
    },
  )
  const { result } = renderHook(() => useTableStream())
  const deliver = (lastEventId: string, event: TableEvent) =>
    act(() =>
      listeners.get(event.type)!(
        new MessageEvent('message', { data: JSON.stringify(event), lastEventId }),
      ),
    )
  const opening = (turn_id: string): TableEvent => ({
    type: 'turn_started',
    turn_id,
    action: null,
    speaker: null,
  })

  deliver('none:0', { type: 'no_session' })
  expect(result.current.state.noSession).toBe(true)
  deliver('first:1', opening('a'))
  expect(result.current.state).toMatchObject({ noSession: false, turns: [{ id: 'a' }] })
  deliver('none:0', { type: 'no_session' })
  expect(result.current.state).toMatchObject({ noSession: true, turns: [], busy: false })
  deliver('second:1', opening('b'))
  expect(result.current.state).toMatchObject({ noSession: false, turns: [{ id: 'b' }] })
})

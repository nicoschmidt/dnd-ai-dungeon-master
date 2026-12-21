import { useEffect, useReducer, useState } from 'react'

export type Connection = 'connecting' | 'open' | 'reconnecting' | 'closed'

type Action<E> = { kind: 'event'; event: E } | { kind: 'reset' }

// A state kept current from one of the backend's event streams: the table's,
// or the game master's.
//
// The browser reconnects on its own after a dropped connection and sends the
// id of the last event it received, so the backend resumes right after it.
// Event ids start with the backend's session id: when that changes, the
// backend has restarted and is replaying a new session from its start, so the
// state is rebuilt rather than appended to.
export function useEventStream<S, E>(
  url: string,
  types: readonly string[],
  apply: (state: S, event: E) => S,
  initial: S,
) {
  const [state, dispatch] = useReducer(
    (current: S, action: Action<E>) =>
      action.kind === 'reset' ? initial : apply(current, action.event),
    initial,
  )
  const [connection, setConnection] = useState<Connection>('connecting')

  useEffect(() => {
    dispatch({ kind: 'reset' })
    const source = new EventSource(url)
    let session: string | null = null

    const receive = (message: MessageEvent<string>) => {
      const eventSession = message.lastEventId.split(':')[0]
      if (session !== null && eventSession !== session) {
        dispatch({ kind: 'reset' })
      }
      session = eventSession
      dispatch({ kind: 'event', event: JSON.parse(message.data) as E })
    }

    source.onopen = () => setConnection('open')
    source.onerror = () =>
      setConnection(source.readyState === EventSource.CLOSED ? 'closed' : 'reconnecting')
    for (const type of types) {
      source.addEventListener(type, receive)
    }
    return () => source.close()
    // `types` is a module constant at every call site: the stream is opened
    // once per URL.
  }, [url, types])

  return { state, connection }
}

import { TABLE_EVENT_TYPES } from '../contract/index.ts'
import { applyEvent, initialTableState } from './tableState.ts'
import { useEventStream } from './useEventStream.ts'

export type { Connection } from './useEventStream.ts'

// The table's state, kept current from the table's event stream.
export function useTableStream(url = '/api/session/stream') {
  return useEventStream(url, TABLE_EVENT_TYPES, applyEvent, initialTableState)
}

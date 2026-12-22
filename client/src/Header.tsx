import type { ReactNode } from 'react'

import { useStrings } from './language/strings.ts'
import type { Connection } from './stream/useTableStream.ts'

interface Props {
  connection: Connection
  // Beside the app's name: what is going on.
  status?: ReactNode
  // At the end: what the group can do.
  children?: ReactNode
}

export function Header({ connection, status, children }: Props) {
  const t = useStrings()
  return (
    <header className="table-header">
      <h1 className="brand">
        <D20Icon />
        AI Dungeon Master
      </h1>
      {status}
      <p className={`connection ${connection}`}>
        <span className="dot" aria-hidden="true" />
        {t.connection[connection]}
      </p>
      {children}
    </header>
  )
}

// A d20 in outline, the app's mark.
function D20Icon() {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" strokeWidth="1.6"
      strokeLinejoin="round" aria-hidden="true">
      <path d="M12 2.5 20.5 7.25v9.5L12 21.5 3.5 16.75v-9.5Z" />
      <path d="M12 6.5 17 15H7Z" />
      <path d="M12 2.5v4M3.5 7.25 7 15M20.5 7.25 17 15M7 15l-3.5 1.75M17 15l3.5 1.75M7 15h10M12 21.5 7 15M12 21.5 17 15" />
    </svg>
  )
}

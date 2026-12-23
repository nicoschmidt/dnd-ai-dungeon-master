import { useState } from 'react'

// State the browser keeps over a reload: how this screen looks, never anything
// of the game.
export function useKept<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    const kept = localStorage.getItem(key)
    return kept === null ? initial : (JSON.parse(kept) as T)
  })

  function keep(value: T) {
    localStorage.setItem(key, JSON.stringify(value))
    setValue(value)
  }

  return [value, keep] as const
}

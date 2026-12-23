import { useState } from 'react'

// Whether a list shows its portraits large. Each list has its own choice, and
// the browser keeps it: it is about this screen, not part of the game.
export function useLargePortraits(list: 'fight' | 'party') {
  const key = `large-portraits-${list}`
  const [large, setLarge] = useState(() => localStorage.getItem(key) === 'true')

  function change(large: boolean) {
    localStorage.setItem(key, String(large))
    setLarge(large)
  }

  return [large, change] as const
}

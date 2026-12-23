import type { StartScreen } from '../contract/index.ts'

// The saved games and what else there is to play, as it is on the disk now.
export async function loadOffers(): Promise<StartScreen> {
  const response = await fetch('/api/start')
  if (!response.ok) throw new Error(`GET /api/start: ${response.status}`)
  return response.json()
}

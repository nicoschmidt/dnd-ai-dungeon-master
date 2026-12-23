import type { Shown } from '../contract/index.ts'
import type { Strings } from '../language/strings.ts'

// What an entry is called: a handout's name, or a picture's caption.
export function titleOf(item: Shown, t: Strings): string {
  return item.name ?? item.caption ?? t.shown.picture
}

// The backend answers only for what the party has been shown.
export function imageUrl(image: string): string {
  return `/api/session/assets/${encodeURIComponent(image)}`
}

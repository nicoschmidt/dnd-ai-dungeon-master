import type { Shown } from '../contract/index.ts'
import type { Strings } from '../language/strings.ts'

// What the viewer opens: a handout, a picture, or someone's portrait.
export type Viewable = Pick<Shown, 'name' | 'text' | 'image' | 'caption'>

// What an entry is called: a handout's name, or a picture's caption.
export function titleOf(item: Viewable, t: Strings): string {
  return item.name ?? item.caption ?? t.shown.picture
}

// The backend answers only for what the table may see.
export function imageUrl(image: string): string {
  return `/api/session/assets/${encodeURIComponent(image)}`
}

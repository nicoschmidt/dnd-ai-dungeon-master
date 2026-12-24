import type { Shown } from '../contract/index.ts'
import type { Strings } from '../language/strings.ts'

// What the viewer opens: a handout, a picture, or someone's portrait. Its
// image is an address, since portraits of characters come from elsewhere.
export type Viewable = Pick<Shown, 'name' | 'text' | 'image' | 'caption'>

export function viewable(item: Shown): Viewable {
  return { ...item, image: item.image && imageUrl(item.image) }
}

// What an entry is called: a handout's name, or a picture's caption.
export function titleOf(item: Pick<Viewable, 'name' | 'caption'>, t: Strings): string {
  return item.name ?? item.caption ?? t.shown.picture
}

// The backend answers only for what the table may see.
export function imageUrl(image: string): string {
  return `/api/session/assets/${encodeURIComponent(image)}`
}

// A character's portrait, which a player has uploaded (ADR-0010).
export function portraitUrl(portrait: string): string {
  return `/api/portraits/${encodeURIComponent(portrait)}`
}

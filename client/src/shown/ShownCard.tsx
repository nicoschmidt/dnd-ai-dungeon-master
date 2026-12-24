import type { Shown } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'
import { imageUrl, titleOf, type Viewable, viewable } from './presentation.ts'

interface Props {
  item: Shown
  onOpen: (item: Viewable) => void
  onLoad: () => void
}

// A handout or a picture, in the narration at the place where it was given.
export function ShownCard({ item, onOpen, onLoad }: Props) {
  const t = useStrings()
  const title = titleOf(item, t)
  return (
    <figure className="shown" aria-label={title}>
      {item.name && <h3>{item.name}</h3>}
      {item.image && (
        <button type="button" aria-label={t.shown.enlarge(title)} onClick={() => onOpen(viewable(item))}>
          <img src={imageUrl(item.image)} alt="" onLoad={onLoad} />
        </button>
      )}
      {item.caption && <figcaption>{item.caption}</figcaption>}
      {item.text.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
    </figure>
  )
}

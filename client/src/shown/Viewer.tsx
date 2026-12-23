import type { Shown } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { imageUrl, titleOf } from './presentation.ts'
import { ZoomableImage } from './ZoomableImage.tsx'

// A handout or a picture, large. Escape closes it, as it does every dialog.
export function Viewer({ item, onClose }: { item: Shown; onClose: () => void }) {
  const t = useStrings()
  const title = titleOf(item, t)
  return (
    <Dialog label={title} className={item.image ? 'viewer pictured' : 'viewer'} onClose={onClose}>
      {item.image && <ZoomableImage src={imageUrl(item.image)} alt={title} />}
      <div className="about">
        <h2>{title}</h2>
        {item.name && item.caption && <p className="caption">{item.caption}</p>}
        {item.text.map((paragraph, i) => (
          <p key={i}>{paragraph}</p>
        ))}
      </div>
      <div className="buttons">
        <button type="button" className="secondary" onClick={onClose}>
          {t.shown.close}
        </button>
      </div>
    </Dialog>
  )
}

import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { titleOf, type Viewable } from './presentation.ts'
import { Zoomable } from './Zoomable.tsx'

// A handout, a picture or a portrait, large. Escape closes it, as it does every dialog.
export function Viewer({ item, onClose }: { item: Viewable; onClose: () => void }) {
  const t = useStrings()
  const title = titleOf(item, t)
  return (
    <Dialog label={title} className={item.image ? 'viewer pictured' : 'viewer'} onClose={onClose}>
      {item.image && (
        <Zoomable>
          {(size) => <img src={item.image ?? undefined} alt={title} draggable={false} style={size} />}
        </Zoomable>
      )}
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

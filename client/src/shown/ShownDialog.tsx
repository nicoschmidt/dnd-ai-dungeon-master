import type { Shown, Sketch } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { SketchAreas } from '../sketch/SketchAreas.tsx'
import { SketchDrawing } from '../sketch/SketchDrawing.tsx'
import { titleOf, type Viewable, viewable } from './presentation.ts'

interface Props {
  title: string
  items: Shown[]
  sketch: Sketch | null
  onOpen: (item: Viewable) => void
  onOpenSketch: () => void
  onClose: () => void
}

// The players' map, and everything the party has been shown, to open again.
export function ShownDialog({ title, items, sketch, onOpen, onOpenSketch, onClose }: Props) {
  const t = useStrings()
  return (
    <Dialog label={title} className="saves-dialog" onClose={onClose}>
      <div className="saves">
        <h2>{title}</h2>
        {sketch && (
          <>
            <button
              type="button"
              className="sketch-button"
              aria-label={t.shown.enlarge(t.sketch.title)}
              onClick={onOpenSketch}
            >
              <SketchDrawing sketch={sketch} />
            </button>
            <SketchAreas areas={sketch.areas} />
          </>
        )}
        {items.length > 0 && (
          <ul className="names" aria-label={t.shown.list}>
            {items.map((item) => (
              <li key={item.id}>
                <button type="button" className="secondary" onClick={() => onOpen(viewable(item))}>
                  {titleOf(item, t)}
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="buttons">
          <button type="button" className="secondary" onClick={onClose}>
            {t.shown.close}
          </button>
        </div>
      </div>
    </Dialog>
  )
}

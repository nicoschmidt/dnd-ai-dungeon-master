import type { Sketch } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { Zoomable } from '../shown/Zoomable.tsx'
import { SketchAreas } from './SketchAreas.tsx'
import { SketchDrawing } from './SketchDrawing.tsx'

// The players' map, large.
export function SketchViewer({ sketch, onClose }: { sketch: Sketch; onClose: () => void }) {
  const t = useStrings()
  return (
    <Dialog label={t.sketch.title} className="viewer pictured" onClose={onClose}>
      <Zoomable>{(size) => <SketchDrawing sketch={sketch} style={size} />}</Zoomable>
      <div className="about">
        <h2>{t.sketch.title}</h2>
        <SketchAreas areas={sketch.areas} />
        <p className="caption">{t.sketch.key}</p>
      </div>
      <div className="buttons">
        <button type="button" className="secondary" onClick={onClose}>
          {t.shown.close}
        </button>
      </div>
    </Dialog>
  )
}

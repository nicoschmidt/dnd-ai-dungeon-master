import type { Shown } from '../contract/index.ts'
import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { titleOf, type Viewable, viewable } from './presentation.ts'

interface Props {
  items: Shown[]
  onOpen: (item: Viewable) => void
  onClose: () => void
}

// Everything the party has been shown, to open again.
export function ShownDialog({ items, onOpen, onClose }: Props) {
  const t = useStrings()
  return (
    <Dialog label={t.shown.list} className="saves-dialog" onClose={onClose}>
      <div className="saves">
        <h2>{t.shown.list}</h2>
        <ul className="names" aria-label={t.shown.list}>
          {items.map((item) => (
            <li key={item.id}>
              <button type="button" className="secondary" onClick={() => onOpen(viewable(item))}>
                {titleOf(item, t)}
              </button>
            </li>
          ))}
        </ul>
        <div className="buttons">
          <button type="button" className="secondary" onClick={onClose}>
            {t.shown.close}
          </button>
        </div>
      </div>
    </Dialog>
  )
}

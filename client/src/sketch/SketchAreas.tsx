import type { SketchArea } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'

// The names that belong to the numbers on the sketch.
export function SketchAreas({ areas }: { areas: SketchArea[] }) {
  const t = useStrings()
  return (
    <ol className="sketch-areas" aria-label={t.sketch.areas}>
      {areas.map(({ number, name, here }) => (
        <li key={number} aria-current={here ? 'location' : undefined}>
          {number} {name}
          {here && ` (${t.sketch.here})`}
        </li>
      ))}
    </ol>
  )
}

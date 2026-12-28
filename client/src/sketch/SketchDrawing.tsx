import type { CSSProperties } from 'react'

import type { Sketch, SketchBox, SketchPlace, SketchWall, SketchWay } from '../contract/index.ts'
import { useStrings } from '../language/strings.ts'
import { layOut } from './presentation.ts'

interface Props {
  sketch: Sketch
  style?: CSSProperties
}

// The players' map: every place of an area, numbered, and the ways between
// them. A ring is a way nobody has taken yet; a badge on a place is a way that
// ends elsewhere, such as a stairway, with the number of the area it leads to.
export function SketchDrawing({ sketch, style }: Props) {
  const t = useStrings()
  const { maps, view, unit } = layOut(sketch)
  const here = sketch.areas.find((area) => area.here)?.number
  return (
    <svg className="sketch" role="img" aria-label={t.sketch.title} viewBox={view} style={style}>
      {maps.map(({ places, ways, shift }, i) => (
        <g key={i} transform={`translate(${shift} 0)`}>
          {places.map((place, j) => (
            <Place key={j} place={place} unit={unit} here={place.area === here} />
          ))}
          {ways.map((way, j) => (
            <Way key={j} way={way} unit={unit} />
          ))}
        </g>
      ))}
    </svg>
  )
}

function Way({ way: { start, end }, unit }: { way: SketchWay; unit: number }) {
  const spot = { r: 0.8 * unit, strokeWidth: 0.4 * unit }
  if (!end) return <circle className="opening" cx={start.x} cy={start.y} {...spot} />
  return (
    <g className="way">
      <line x1={start.x} y1={start.y} x2={end.x} y2={end.y} strokeWidth={0.6 * unit} />
      <circle cx={start.x} cy={start.y} {...spot} />
      <circle cx={end.x} cy={end.y} {...spot} />
    </g>
  )
}

// All of it is in its largest box: its number in the upper left corner, where a
// house does not cover that of its yard, and its badges in the lower right one,
// clear of the doors.
function Place({ place, unit, here }: { place: SketchPlace; unit: number; here: boolean }) {
  const { x, y, w, h } = place.boxes.reduce((a, b) => (b.w * b.h > a.w * a.h ? b : a))
  const side = Math.min(w, h)
  const size = Math.min(4 * unit, side / 2.5)
  const badge = Math.min(2.6 * unit, side / 3)
  return (
    <g className={here ? 'area here' : 'area'}>
      <path className="floor" d={place.boxes.map(floor).join('')} />
      <path className="walls" d={place.walls.map(wall).join('')}
        strokeWidth={(here ? 0.7 : 0.3) * unit} />
      <text x={x + unit} y={y + unit + size / 2} fontSize={size}>
        {place.area}
      </text>
      {place.leads_away.map((to, i) => {
        const left = x + w - 1.2 * unit - badge * (2 + 2.2 * i)
        const top = y + h - 1.2 * unit - badge
        return (
          <g key={i} className="away">
            <rect x={left} y={top} width={badge * 2} height={badge} rx={badge / 3}
              strokeWidth={0.2 * unit} />
            <text x={left + badge} y={top + badge / 2} fontSize={badge * 0.8}>
              ↕{to ?? '?'}
            </text>
          </g>
        )
      })}
    </g>
  )
}

// One path for the whole floor, so that no seam shows where two boxes meet.
function floor({ x, y, w, h }: SketchBox): string {
  return `M${x} ${y}h${w}v${h}h${-w}z`
}

function wall({ start, end }: SketchWall): string {
  return `M${start.x} ${start.y}L${end.x} ${end.y}`
}

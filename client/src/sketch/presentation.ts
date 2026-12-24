import type { Sketch, SketchMap } from '../contract/index.ts'

const GAP = 0.08
const MARGIN = 0.03

export interface LaidOut {
  maps: (SketchMap & { shift: number })[]
  view: string
  // A hundredth of the drawing's longer side, for everything that is not a
  // place on the map: lines, numbers, marks.
  unit: number
}

// The maps side by side, each cut to what the party has seen of it. Larger
// boxes come first, so a house is drawn on top of its yard.
export function layOut(sketch: Sketch): LaidOut {
  let right = 0
  const maps = sketch.maps.map((map) => {
    const left = Math.min(...map.boxes.map((box) => box.x))
    const shift = right - left
    right += Math.max(...map.boxes.map((box) => box.x + box.w)) - left + GAP
    return { ...map, shift, boxes: map.boxes.toSorted((a, b) => b.w * b.h - a.w * a.h) }
  })
  const boxes = maps.flatMap((map) => map.boxes)
  const top = Math.min(...boxes.map((box) => box.y)) - MARGIN
  const width = right - GAP + 2 * MARGIN
  const height = Math.max(...boxes.map((box) => box.y + box.h)) + MARGIN - top
  return {
    maps,
    view: [-MARGIN, top, width, height].join(' '),
    unit: Math.max(width, height) / 100,
  }
}

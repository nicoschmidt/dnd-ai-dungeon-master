import type { Sketch, SketchBox, SketchMap, SketchPlace } from '../contract/index.ts'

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
// places come first, so a house is drawn on top of its yard.
export function layOut(sketch: Sketch): LaidOut {
  let right = 0
  const maps = sketch.maps.map((map) => {
    const all = around(map.places.flatMap((place) => place.boxes))
    const shift = right - all.x
    right += all.w + GAP
    return { ...map, shift, places: map.places.toSorted((a, b) => extent(b) - extent(a)) }
  })
  const all = around(maps.flatMap((map) => map.places.flatMap((place) => place.boxes)))
  const width = right - GAP + 2 * MARGIN
  const height = all.h + 2 * MARGIN
  return {
    maps,
    view: [-MARGIN, all.y - MARGIN, width, height].join(' '),
    unit: Math.max(width, height) / 100,
  }
}

// Of the box around the whole place: what lies in it is never larger, also when
// its own boxes overlap.
function extent(place: SketchPlace): number {
  const { w, h } = around(place.boxes)
  return w * h
}

function around(boxes: SketchBox[]): SketchBox {
  const x = Math.min(...boxes.map((box) => box.x))
  const y = Math.min(...boxes.map((box) => box.y))
  return {
    x,
    y,
    w: Math.max(...boxes.map((box) => box.x + box.w)) - x,
    h: Math.max(...boxes.map((box) => box.y + box.h)) - y,
  }
}

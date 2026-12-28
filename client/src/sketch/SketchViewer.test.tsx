import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Sketch, SketchPlace } from '../contract/index.ts'
import { layOut } from './presentation.ts'
import { SketchViewer } from './SketchViewer.tsx'

function place(area: number, x: number, y: number, w: number, h: number): SketchPlace {
  return { area, boxes: [{ x, y, w, h }], walls: [], leads_away: [] }
}

const yard = place(1, 0.2, 0.2, 0.6, 0.6)
const house = { ...place(2, 0.3, 0.3, 0.2, 0.2), leads_away: [3, null] }
const cellar = place(3, 0.5, 0.1, 0.3, 0.4)
const sketch: Sketch = {
  areas: [
    { number: 1, name: 'Yard', here: false },
    { number: 2, name: 'House', here: true },
    { number: 3, name: 'Cellar', here: false },
  ],
  maps: [
    {
      places: [house, yard],
      ways: [
        { start: { x: 0.2, y: 0.4 }, end: { x: 0.3, y: 0.4 } },
        { start: { x: 0.8, y: 0.5 }, end: null },
      ],
    },
    { places: [cellar], ways: [] },
  ],
}

describe('The players’ map', () => {
  it('names every area by its number and marks the one the party is in', () => {
    render(<SketchViewer sketch={sketch} onClose={() => {}} />)

    const areas = screen.getAllByRole('listitem')
    expect(areas.map((area) => area.textContent)).toEqual([
      '1 Yard',
      '2 House (you are here)',
      '3 Cellar',
    ])
    expect(areas.map((area) => area.getAttribute('aria-current'))).toEqual([null, 'location', null])
    const drawing = screen.getByRole('img', { name: 'Where you have been' })
    expect(drawing.querySelector('.here text')?.textContent).toBe('2')
  })

  it('tells a way taken from one not taken, and says where the others lead', () => {
    render(<SketchViewer sketch={sketch} onClose={() => {}} />)

    const drawing = screen.getByRole('img', { name: 'Where you have been' })
    expect(drawing.querySelectorAll('.way line')).toHaveLength(1)
    expect(drawing.querySelectorAll('.opening')).toHaveLength(1)
    const away = [...drawing.querySelectorAll('.away text')].map((text) => text.textContent)
    expect(away).toEqual(['↕3', '↕?'])
  })

  it('puts several maps side by side, cut to what has been seen, a house above its yard', () => {
    const { maps, view } = layOut(sketch)

    expect(maps.map((map) => map.places.map((p) => p.area))).toEqual([[1, 2], [3]])
    const [first, second] = maps.map(({ places, shift }) => ({
      left: shift + Math.min(...places.map((p) => p.boxes[0].x)),
      right: shift + Math.max(...places.map((p) => p.boxes[0].x + p.boxes[0].w)),
    }))
    expect(first.left).toBeCloseTo(0)
    expect(second.left).toBeGreaterThan(first.right)
    const [x, y, width, height] = view.split(' ').map(Number)
    expect(x).toBeLessThan(0)
    expect(x + width).toBeGreaterThan(second.right)
    expect(y).toBeLessThan(0.1)
    expect(y + height).toBeGreaterThan(0.8)
  })

  it('draws a room made of several boxes as one, with its number and badges once', () => {
    const wall = (x1: number, y1: number, x2: number, y2: number) => ({
      start: { x: x1, y: y1 },
      end: { x: x2, y: y2 },
    })
    const hall: SketchPlace = {
      area: 1,
      boxes: [
        { x: 0.6, y: 0.2, w: 0.1, h: 0.1 },
        { x: 0.2, y: 0.2, w: 0.4, h: 0.4 },
      ],
      walls: [
        wall(0.2, 0.2, 0.2, 0.6),
        wall(0.6, 0.3, 0.6, 0.6),
        wall(0.7, 0.2, 0.7, 0.3),
        wall(0.2, 0.2, 0.7, 0.2),
        wall(0.6, 0.3, 0.7, 0.3),
        wall(0.2, 0.6, 0.6, 0.6),
      ],
      leads_away: [null],
    }
    const areas = [{ number: 1, name: 'Hall', here: true }]
    render(
      <SketchViewer sketch={{ areas, maps: [{ places: [hall], ways: [] }] }} onClose={() => {}} />,
    )

    const drawing = screen.getByRole('img', { name: 'Where you have been' })
    expect(drawing.querySelectorAll('.area.here')).toHaveLength(1)
    expect([...drawing.querySelectorAll('text')].map((t) => t.textContent)).toEqual(['1', '↕?'])
    expect(drawing.querySelector('.floor')?.getAttribute('d')?.match(/M/g)).toHaveLength(2)
    expect(drawing.querySelector('.walls')?.getAttribute('d')?.match(/M/g)).toHaveLength(6)
    // Both are in the larger box, so in the room.
    const number = drawing.querySelector('.area > text')
    expect(Number(number?.getAttribute('x'))).toBeLessThan(0.3)
    const badge = drawing.querySelector('.away rect')
    expect(Number(badge?.getAttribute('x'))).toBeLessThan(0.6)
    expect(Number(badge?.getAttribute('y'))).toBeGreaterThan(0.4)
  })

  it('draws a house above its yard also when either is made of several boxes', () => {
    const wide = { x: 0.3, y: 0.3, w: 0.4, h: 0.4 }
    // Its boxes overlap, so together they measure more than the yard.
    const inn: SketchPlace = { ...house, boxes: [wide, wide, wide] }
    const halves: SketchPlace = {
      ...yard,
      boxes: [
        { x: 0.2, y: 0.2, w: 0.3, h: 0.6 },
        { x: 0.5, y: 0.2, w: 0.3, h: 0.6 },
      ],
    }

    const { maps } = layOut({ ...sketch, maps: [{ places: [inn, halves], ways: [] }] })

    expect(maps[0].places.map((p) => p.area)).toEqual([1, 2])
  })
})

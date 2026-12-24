import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Sketch, SketchBox } from '../contract/index.ts'
import { layOut } from './presentation.ts'
import { SketchViewer } from './SketchViewer.tsx'

function box(area: number, x: number, y: number, w: number, h: number): SketchBox {
  return { area, x, y, w, h, leads_away: [] }
}

const yard = box(1, 0.2, 0.2, 0.6, 0.6)
const house = { ...box(2, 0.3, 0.3, 0.2, 0.2), leads_away: [3, null] }
const cellar = box(3, 0.5, 0.1, 0.3, 0.4)
const sketch: Sketch = {
  areas: [
    { number: 1, name: 'Yard', here: false },
    { number: 2, name: 'House', here: true },
    { number: 3, name: 'Cellar', here: false },
  ],
  maps: [
    {
      boxes: [house, yard],
      ways: [
        { start: { x: 0.2, y: 0.4 }, end: { x: 0.3, y: 0.4 } },
        { start: { x: 0.8, y: 0.5 }, end: null },
      ],
    },
    { boxes: [cellar], ways: [] },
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

    expect(maps.map((map) => map.boxes.map((b) => b.area))).toEqual([[1, 2], [3]])
    const [first, second] = maps.map(({ boxes, shift }) => ({
      left: shift + Math.min(...boxes.map((b) => b.x)),
      right: shift + Math.max(...boxes.map((b) => b.x + b.w)),
    }))
    expect(first.left).toBeCloseTo(0)
    expect(second.left).toBeGreaterThan(first.right)
    const [x, y, width, height] = view.split(' ').map(Number)
    expect(x).toBeLessThan(0)
    expect(x + width).toBeGreaterThan(second.right)
    expect(y).toBeLessThan(0.1)
    expect(y + height).toBeGreaterThan(0.8)
  })
})

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { Character, Shown } from './contract/index.ts'
import { Narration } from './Narration.tsx'
import { viewable } from './shown/presentation.ts'
import type { Passage, Turn } from './stream/tableState.ts'

function turn(narration: string, ...passages: Passage[]): Turn {
  return {
    id: 't1',
    action: { text: 'I open the door', character_id: null },
    speaker: null,
    passages: [{ kind: 'narration', text: narration }, ...passages],
    finished: false,
  }
}

// jsdom lays nothing out. The pane is given a size, and its content a height
// that grows with the narration, so scrolling can be measured.
function renderPane() {
  const view = render(<Narration turns={[turn('The door')]} party={[]} onOpen={() => {}} />)
  const pane = screen.getByRole('region', { name: 'Narration' })
  let contentHeight = 1000
  Object.defineProperty(pane, 'clientHeight', { value: 400 })
  Object.defineProperty(pane, 'scrollHeight', { get: () => contentHeight })

  function narrate(narration: string, height: number) {
    contentHeight = height
    view.rerender(<Narration turns={[turn(narration)]} party={[]} onOpen={() => {}} />)
  }
  function scrollTo(top: number) {
    pane.scrollTop = top
    fireEvent.scroll(pane)
  }
  return { pane, narrate, scrollTo }
}

describe('Narration', () => {
  it('follows new text while the reader is at its end', () => {
    const { pane, narrate, scrollTo } = renderPane()
    scrollTo(600)

    narrate('The door creaks open', 1200)

    expect(pane.scrollTop).toBe(1200)
  })

  it('does not jump while the reader has scrolled up', () => {
    const { pane, narrate, scrollTo } = renderPane()
    scrollTo(200)

    narrate('The door creaks open', 1200)

    expect(pane.scrollTop).toBe(200)
  })

  it('follows again once the reader is back at the end', () => {
    const { pane, narrate, scrollTo } = renderPane()
    scrollTo(200)
    scrollTo(600)

    narrate('The door creaks open', 1200)

    expect(pane.scrollTop).toBe(1200)
  })

  it('shows a read-aloud block word for word, set apart from the narration', () => {
    const block: Passage = {
      kind: 'read_aloud',
      path: 'old-mill/a3/enter',
      text: ['Sacks of grain, gnawed open.', 'Something scurries behind them.'],
    }
    render(<Narration turns={[turn('You step inside.', block)]} party={[]} onOpen={() => {}} />)

    const boxed = screen.getByLabelText('Read aloud')
    expect(boxed.tagName).toBe('BLOCKQUOTE')
    expect([...boxed.querySelectorAll('p')].map((p) => p.textContent)).toEqual(block.text)
    expect(screen.getByText('You step inside.')).not.toBe(boxed)
  })

  const map: Shown = {
    type: 'shown',
    id: 'valley',
    name: null,
    text: [],
    image: 'valley',
    caption: 'The valley',
  }

  it('shows the portrait of the character who acts', () => {
    const brann = { id: 'brann', name: 'Brann', portrait: 'abc' } as Character
    const action = { text: 'I knock', character_id: 'brann' }
    const turns = [{ ...turn(''), action, speaker: 'Brann' }]
    render(<Narration turns={turns} party={[brann]} onOpen={() => {}} />)

    const portrait = screen.getByRole('button', { name: 'Open large: Brann' })
    expect(portrait.querySelector('img')?.getAttribute('src')).toBe('/api/portraits/abc')
  })

  it('keeps the name of a character who has left the party', () => {
    const mira = { id: 'mira', name: 'Mira', portrait: null } as Character
    const action = { text: 'I knock', character_id: 'brann' }
    const turns = [{ ...turn(''), action, speaker: 'Brann' }]
    const { container } = render(<Narration turns={turns} party={[mira]} onOpen={() => {}} />)

    expect(container.querySelector('.declared p')?.textContent).toBe('Brann — I knock')
    expect(container.querySelector('.avatar')?.className).toBe('avatar small')
  })

  it('shows a handout with its name and text, and opens its picture large', () => {
    const notice: Shown = { ...map, name: 'Notice', text: ['WANTED', 'Ask the mayor.'] }
    const onOpen = vi.fn()
    render(
      <Narration
        turns={[turn('A board.', { kind: 'shown', item: notice })]}
        party={[]}
        onOpen={onOpen}
      />,
    )

    const card = screen.getByRole('figure', { name: 'Notice' })
    expect([...card.querySelectorAll('p')].map((p) => p.textContent)).toEqual(notice.text)
    fireEvent.click(screen.getByRole('button', { name: 'Open large: Notice' }))
    expect(onOpen).toHaveBeenCalledWith(viewable(notice))
  })

  it('shows a handout without a picture as its text alone', () => {
    const letter: Shown = { ...map, name: 'Letter', text: ['Come.'], image: null, caption: null }
    render(
      <Narration
        turns={[turn('A letter.', { kind: 'shown', item: letter })]}
        party={[]}
        onOpen={() => {}}
      />,
    )

    const card = screen.getByRole('figure', { name: 'Letter' })
    expect(card.querySelector('button, img')).toBeNull()
  })

  it('still follows when a picture has loaded and made the story longer', () => {
    const turns = [turn('Look.', { kind: 'shown', item: map })]
    const { container } = render(<Narration turns={turns} party={[]} onOpen={() => {}} />)
    const pane = screen.getByRole('region', { name: 'Narration' })
    Object.defineProperty(pane, 'scrollHeight', { value: 1500 })

    fireEvent.load(container.querySelector('img')!)

    expect(pane.scrollTop).toBe(1500)
  })

  it('shows the opening without a declared action, and says who is speaking until it ends', () => {
    const opening: Turn = { ...turn('Rain on the mill.'), action: null }
    const { container, rerender } = render(<Narration turns={[opening]} party={[]} onOpen={() => {}} />)

    expect(screen.getByText('Rain on the mill.')).toBeTruthy()
    expect(container.querySelector('.declared')).toBeNull()
    expect(screen.getByText('The dungeon master is speaking…')).toBeTruthy()

    rerender(<Narration turns={[{ ...opening, finished: true }]} party={[]} onOpen={() => {}} />)
    expect(screen.queryByText('The dungeon master is speaking…')).toBeNull()
  })
})

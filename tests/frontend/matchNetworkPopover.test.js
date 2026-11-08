import { describe, expect, it } from 'vitest'
import { placePopover } from '../../src/components/DataAssociation/matchNetworkPopover.js'

const stage = { width: 800, height: 580 }
const number = (value) => Number(String(value).replace('px', ''))

function insideBox(style, box = stage) {
  const left = number(style.left)
  const top = number(style.top)
  const width = number(style.width)
  const maxHeight = number(style.maxHeight)
  return left >= 0 && left + width <= box.width
    && top >= 0 && top + maxHeight <= box.height
}

describe('record popover placement', () => {
  it('opens to the right of a node that has room', () => {
    const style = placePopover({ x: 100, y: 200 }, stage, 200)
    expect(style).toMatchObject({ left: '116px', top: '216px', width: '420px' })
    expect(insideBox(style)).toBe(true)
  })

  it('flips to the left of a node near the right edge', () => {
    const style = placePopover({ x: 700, y: 300 }, stage, 200)
    expect(style.left).toBe('264px')
    expect(insideBox(style)).toBe(true)
  })

  it('opens above a node near the bottom edge and ends at the node', () => {
    const style = placePopover({ x: 300, y: 520 }, stage, 200)
    expect(number(style.top) + number(style.maxHeight)).toBeLessThanOrEqual(520 - 16)
    expect(insideBox(style)).toBe(true)
  })

  it('never crosses the graph box for a tall popover near an edge', () => {
    const style = placePopover({ x: 300, y: 570 }, stage, 900)
    const top = number(style.top)
    const maxHeight = number(style.maxHeight)
    expect(top).toBeGreaterThanOrEqual(16)
    expect(top + maxHeight).toBeLessThanOrEqual(stage.height - 16)
  })

  it('scrolls instead of overflowing when the graph is small', () => {
    const small = { width: 260, height: 300 }
    const style = placePopover({ x: 130, y: 150 }, small, 900)
    expect(insideBox(style, small)).toBe(true)
    expect(number(style.width)).toBeLessThanOrEqual(small.width - 32)
  })

  it('uses the graph corner when the node has no layout', () => {
    const style = placePopover(null, stage, 200)
    expect(style).toMatchObject({ left: '16px', top: '16px' })
    expect(insideBox(style)).toBe(true)
  })

  it('stays inside the graph for every node position and height', () => {
    for (let x = 0; x <= 800; x += 40) {
      for (let y = 0; y <= 580; y += 20) {
        for (const height of [80, 200, 460]) {
          expect(insideBox(placePopover({ x, y }, stage, height))).toBe(true)
        }
      }
    }
  })
})

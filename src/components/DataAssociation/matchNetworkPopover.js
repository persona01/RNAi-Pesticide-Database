/** Placement for the record popover: inside the graph box, next to its node. */
export const POPOVER_GAP = 16
export const POPOVER_MIN_WIDTH = 220
export const POPOVER_MAX_WIDTH = 420
export const POPOVER_DEFAULT_HEIGHT = 240
const POPOVER_MIN_HEIGHT = 80

export function placePopover(anchor, stage, height = POPOVER_DEFAULT_HEIGHT, options = {}) {
  const gap = options.gap ?? POPOVER_GAP
  const minWidth = options.minWidth ?? POPOVER_MIN_WIDTH
  const maxWidth = options.maxWidth ?? POPOVER_MAX_WIDTH
  const width = Math.min(maxWidth, Math.max(minWidth, stage.width - gap * 2))
  const usableHeight = Math.max(POPOVER_MIN_HEIGHT, stage.height - gap * 2)
  const boxHeight = Math.min(Math.max(POPOVER_MIN_HEIGHT, height || POPOVER_DEFAULT_HEIGHT), usableHeight)
  if (!anchor) {
    // No layout for the node (list-only selection): use the graph corner.
    return { left: `${gap}px`, top: `${gap}px`, width: `${width}px`, maxHeight: `${usableHeight}px` }
  }
  const { x, y } = anchor
  // Right of the node when it fits, otherwise left, never outside the box.
  let left = x + gap + width > stage.width - gap ? x - gap - width : x + gap
  left = Math.min(Math.max(gap, left), Math.max(gap, stage.width - gap - width))
  // Open on the roomier side of the node, then pull the box back inside.
  const below = stage.height - y >= y
  let top = below ? y + gap : y - gap - boxHeight
  top = Math.min(Math.max(gap, top), Math.max(gap, stage.height - gap - boxHeight))
  // Only the room on the node's side is used; taller content scrolls inside.
  const sideRoom = below ? stage.height - gap - top : y - gap - top
  const maxHeight = Math.min(usableHeight, Math.max(POPOVER_MIN_HEIGHT, Math.min(boxHeight, sideRoom)))
  return { left: `${left}px`, top: `${top}px`, width: `${width}px`, maxHeight: `${maxHeight}px` }
}

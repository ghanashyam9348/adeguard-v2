import { Minus, Plus, RotateCcw } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'

import type { Schemas } from '../api/client'
import { KINDS, type Kind } from '../groups'

/** Re-render when the colors change, because a canvas does not pick up CSS variables by itself. */
function useThemeChange() {
  const [version, setVersion] = useState(0)
  useEffect(() => {
    const bump = () => setVersion((v) => v + 1)
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const observer = new MutationObserver(bump)
    observer.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    media.addEventListener('change', bump)
    return () => {
      observer.disconnect()
      media.removeEventListener('change', bump)
    }
  }, [])
  return version
}

const PADDING = 12
const HOME = { zoom: 1, x: 0, y: 0 } // x and y shift the map, in pixels at zoom 1
const CORE = 0.02 // the first view leaves out this share of reports at each edge
const REACH = 14 // how near, in pixels, the pointer must be to pick a report

/** 20,000 points: a canvas draws them in one pass, where SVG would need 20,000 elements. */
export function ClusterCanvas({
  map,
  selected,
  groups,
  onSelect,
}: {
  map: Schemas['ClusterMap']
  selected: number | null
  groups: Map<number, { title: string; kind: Kind; size: number }>
  onSelect: (cluster: number | null) => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [size, setSize] = useState({ width: 0, height: 0 })
  const [hover, setHover] = useState<number | null>(null)
  const [view, setView] = useState(HOME)
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null)
  const theme = useThemeChange()

  useEffect(() => {
    const element = canvas.current
    if (!element) return
    const observer = new ResizeObserver(() =>
      setSize({ width: element.clientWidth, height: element.clientHeight }),
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const { fitted, farthest } = useMemo(() => {
    // A few far-off groups would squeeze everything else into a dot. Start with the core in view;
    // zooming out shows the rest.
    const range = (values: number[]) => {
      const sorted = [...values].sort((a, b) => a - b)
      const low = sorted[Math.floor(CORE * sorted.length)] ?? 0
      const high = sorted[Math.ceil((1 - CORE) * sorted.length) - 1] ?? 1
      return { middle: (low + high) / 2, span: high - low || 1 }
    }
    const [x, y] = [range(map.x), range(map.y)]
    // One scale for both axes: stretching would distort the distances the map is about.
    const scale = Math.min(
      (size.width - 2 * PADDING) / x.span,
      (size.height - 2 * PADDING) / y.span,
    )
    const fitted = map.x.map((value, i) => ({
      x: size.width / 2 + (value - x.middle) * scale,
      y: size.height / 2 - ((map.y[i] ?? 0) - y.middle) * scale,
    }))
    const farthest = fitted.reduce(
      (zoom, p) =>
        Math.min(
          zoom,
          (size.width / 2 - PADDING) / Math.abs(p.x - size.width / 2),
          (size.height / 2 - PADDING) / Math.abs(p.y - size.height / 2),
        ),
      1,
    )
    return { fitted, farthest }
  }, [map, size])

  const points = useMemo(
    () =>
      fitted.map((p) => ({
        x: (p.x + view.x - size.width / 2) * view.zoom + size.width / 2,
        y: (p.y + view.y - size.height / 2) * view.zoom + size.height / 2,
      })),
    [fitted, view, size],
  )

  // Name the biggest groups, just above their dots, skipping any whose label would cover another.
  const labels = useMemo(() => {
    const members = new Map<number, { x: number[]; y: number[] }>()
    points.forEach((p, i) => {
      const id = map.cluster[i]
      if (id === null || id === undefined) return
      const group = members.get(id) ?? { x: [], y: [] }
      group.x.push(p.x)
      group.y.push(p.y)
      members.set(id, group)
    })
    const quantile = (values: number[], q: number) =>
      values.sort((a, b) => a - b)[Math.floor(values.length * q)] ?? 0
    const placed: { id: number; text: string; x: number; y: number; width: number }[] = []
    const bySize = [...groups].sort(
      ([a, x], [b, y]) => Number(b === selected) - Number(a === selected) || y.size - x.size,
    )
    for (const [id, group] of bySize) {
      const at = members.get(id)
      if (!at || placed.length >= 14) continue
      const text = (group.title.split(',')[0] ?? group.title).slice(0, 32)
      const [x, y, width] = [quantile(at.x, 0.5), quantile(at.y, 0.05) - 12, text.length * 6.4 + 12]
      const outside =
        x < width / 2 || x > size.width - width / 2 - 44 || y < 12 || y > size.height - 12
      const covered = placed.some(
        (p) => Math.abs(p.x - x) < (p.width + width) / 2 && Math.abs(p.y - y) < 24,
      )
      if (!outside && !covered && !placed.some((p) => p.text === text))
        placed.push({ id, text, x, y, width })
    }
    return placed
  }, [points, map, groups, selected, size])

  const zoomBy = (factor: number) => {
    const zoom = Math.min(20, Math.max(farthest, view.zoom * factor))
    setView(zoom <= 1 ? { ...HOME, zoom } : { ...view, zoom })
  }
  useEffect(() => {
    const element = canvas.current
    const context = element?.getContext('2d')
    if (!element || !context || !size.width) return
    const ratio = window.devicePixelRatio || 1
    element.width = size.width * ratio
    element.height = size.height * ratio
    context.scale(ratio, ratio)
    const style = getComputedStyle(element)
    const draw = (color: string, radius: number, include: (i: number) => boolean) => {
      context.fillStyle = style.getPropertyValue(color)
      points.forEach((p, i) => {
        if (!include(i)) return
        context.beginPath()
        context.arc(p.x, p.y, radius, 0, 2 * Math.PI)
        context.fill()
      })
    }
    const radius = 1.4 * Math.sqrt(Math.max(view.zoom, 0.6))
    const kinds = map.cluster.map((id) => (id === null ? undefined : groups.get(id)?.kind))
    context.globalAlpha = selected === null ? 0.75 : 0.3
    draw('--quiet', radius, (i) => kinds[i] === undefined || kinds[i] === 'mixed')
    for (const kind of ['handling', 'protection', 'health'] as const)
      draw(KINDS[kind].color.slice(4, -1), radius, (i) => kinds[i] === kind)
    context.globalAlpha = 1
    const chosen = selected === null ? undefined : groups.get(selected)
    if (chosen)
      draw(KINDS[chosen.kind].color.slice(4, -1), radius * 1.6, (i) => map.cluster[i] === selected)
  }, [map, points, size, selected, groups, theme, view.zoom])

  const nearest = (event: React.PointerEvent | React.MouseEvent) => {
    const box = event.currentTarget.getBoundingClientRect()
    const [x, y] = [event.clientX - box.left, event.clientY - box.top]
    let best: number | null = null
    let reach = REACH ** 2
    for (const [i, p] of points.entries()) {
      const distance = (p.x - x) ** 2 + (p.y - y) ** 2
      if (distance < reach) {
        best = i
        reach = distance
      }
    }
    return best
  }

  const point = hover === null ? undefined : points[hover]
  const cluster = hover === null ? null : (map.cluster[hover] ?? null)
  return (
    <div className="relative">
      <canvas
        ref={canvas}
        className={`h-[26rem] w-full sm:h-[34rem] ${view.zoom > 1 ? 'touch-none' : ''}`}
        style={{ cursor: hover !== null ? 'pointer' : view.zoom > 1 ? 'grab' : 'default' }}
        role="img"
        aria-label="Map of all reports. Reports with similar text are close together. The lists of groups hold the same information."
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, y: e.clientY, moved: false }
          if (view.zoom > 1) e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerMove={(e) => {
          if (e.buttons === 0) drag.current = null // released outside the map
          const from = drag.current
          if (!from || view.zoom === 1) {
            setHover(nearest(e))
            return
          }
          const [dx, dy] = [e.clientX - from.x, e.clientY - from.y]
          if (!from.moved && Math.hypot(dx, dy) < 4) return
          drag.current = { x: e.clientX, y: e.clientY, moved: true }
          setHover(null)
          setView((v) => ({ ...v, x: v.x + dx / v.zoom, y: v.y + dy / v.zoom }))
        }}
        onPointerCancel={() => (drag.current = null)}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => {
          const moved = drag.current?.moved
          drag.current = null
          if (moved) return
          const i = nearest(e)
          onSelect(i === null ? null : (map.cluster[i] ?? null))
        }}
      />
      {labels.map((label) => (
        <span
          key={label.id}
          aria-hidden
          className={`bg-surface/85 pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded px-1.5 py-0.5 text-[0.6875rem] font-medium whitespace-nowrap ${
            label.id === selected ? 'ring-ink ring-1' : ''
          }`}
          style={{ left: label.x, top: label.y }}
        >
          {label.text}
        </span>
      ))}
      <div className="absolute top-1 right-1 flex flex-col gap-1">
        {[
          { label: 'Zoom in', icon: Plus, run: () => zoomBy(2), off: view.zoom >= 20 },
          { label: 'Zoom out', icon: Minus, run: () => zoomBy(0.5), off: view.zoom <= farthest },
          { label: 'Reset view', icon: RotateCcw, run: () => setView(HOME), off: view === HOME },
        ].map(({ label, icon: Icon, run, off }) => (
          <button
            key={label}
            className="button size-9 px-0"
            aria-label={label}
            title={label}
            disabled={off}
            onClick={run}
          >
            <Icon className="size-4" aria-hidden />
          </button>
        ))}
      </div>
      {hover !== null && point && (
        <div
          className="border-line bg-surface pointer-events-none absolute z-10 w-52 rounded-lg border px-3 py-2 text-xs shadow-lg"
          style={{
            left: Math.min(Math.max(0, point.x - 104), Math.max(0, size.width - 208)),
            ...(point.y > 100 ? { bottom: size.height - point.y + 10 } : { top: point.y + 10 }),
          }}
        >
          <strong className="block font-semibold">
            {cluster === null ? 'Not in a group' : groups.get(cluster)?.title}
          </strong>
          <span className="text-muted">
            Report #{map.vaers_id[hover]}
            {map.serious[hover] ? ', serious' : ''}
          </span>
        </div>
      )}
    </div>
  )
}

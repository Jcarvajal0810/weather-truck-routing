import type { Heatmap, HeatLayer, Route } from '../api'

/**
 * Paints the forecast sampled along the routes as a smooth field that hugs the routes.
 *
 * MapLibre's own heatmap layer adds up point density, so two nearby "Moderate" points
 * would glow like a "Severe" one. Here colour always means the value itself.
 *
 * All the geometry (which nodes influence a pixel, how much, and how far the pixel is
 * from a route) is worked out once per trip. Drawing an hour is then one flat loop.
 */

const LONG_SIDE_PX = 440
const NEIGHBOURS = 6
const MAX_ALPHA = 0.74
const MILES_PER_DEGREE = 69

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const latitude = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90

/** RGB by intensity x10. The hue jumps at each level so the bands can be read. */
const RAMP: [number, string][] = [
  [0, '#2c6f73'], [9.9, '#4fb39a'],
  [10, '#cdb63f'], [19.9, '#f0cf4b'],
  [20, '#f59a45'], [29.9, '#ff7a2c'],
  [30, '#f45548'], [39.9, '#dc2a33'],
  [40, '#b443e6'], [50, '#d86bff'],
]
const RAMP_STEPS = 501
const PALETTE = buildPalette()

function buildPalette(): Uint8Array {
  const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number]
  const out = new Uint8Array(RAMP_STEPS * 3)
  for (let i = 0; i < RAMP_STEPS; i++) {
    const value = i / 10
    const next = Math.max(1, RAMP.findIndex(([stop]) => stop >= value))
    const [x0, c0] = RAMP[next - 1] as [number, string]
    const [x1, c1] = RAMP[next] as [number, string]
    const t = (value - x0) / (x1 - x0)
    const a = rgb(c0)
    const b = rgb(c1)
    for (let c = 0; c < 3; c++) out[i * 3 + c] = (a[c] as number) + ((b[c] as number) - (a[c] as number)) * t
  }
  return out
}

export interface HeatField {
  canvas: HTMLCanvasElement
  corners: [[number, number], [number, number], [number, number], [number, number]]
  draw: (layer: HeatLayer, hour: number) => void
}

export interface FieldGeometry {
  width: number
  height: number
  bounds: { west: number; east: number; south: number; north: number }
  /** Index of each visible pixel, with its opacity and its weighted nodes. */
  pixels: Uint32Array
  alpha: Uint8Array
  nodeIndex: Uint16Array
  nodeWeight: Float32Array
}

export function buildGeometry(heatmap: Heatmap, routes: Route[]): FieldGeometry {
  const { nodes, spacingMi } = heatmap
  const lons = nodes.map((n) => n[0])
  const lats = nodes.map((n) => n[1])
  const extent = Math.max(Math.max(...lons) - Math.min(...lons), Math.max(...lats) - Math.min(...lats))
  // Wide enough to be seen on a long trip, narrow enough to hug a short one.
  const reachDeg = Math.max(0.12, extent * 0.035)
  const west = Math.min(...lons) - reachDeg * 1.5
  const east = Math.max(...lons) + reachDeg * 1.5
  const south = Math.min(...lats) - reachDeg * 1.2
  const north = Math.max(...lats) + reachDeg * 1.2
  const top = mercatorY(north)
  const spanX = ((east - west) * Math.PI) / 180
  const spanY = top - mercatorY(south)
  const scale = LONG_SIDE_PX / Math.max(spanX, spanY)
  const width = Math.max(2, Math.round(spanX * scale))
  const height = Math.max(2, Math.round(spanY * scale))

  // Work in pixels: Mercator keeps local shapes, so circles stay circles.
  const toX = (lon: number) => (((lon - west) * Math.PI) / 180) * scale
  const toY = (lat: number) => (top - mercatorY(lat)) * scale
  const degree = (Math.PI / 180) * scale
  const middle = Math.cos((((south + north) / 2) * Math.PI) / 180)
  // Mercator stretches miles away from the equator; longitude degrees keep their size.
  const spacingPx = ((spacingMi / MILES_PER_DEGREE) * degree) / middle
  const reach = (reachDeg * degree) / middle
  const distance = distanceToRoutes(routes, width, height, toX, toY)
  const solid = reach * 0.35

  const nodeX = lons.map(toX)
  const nodeY = lats.map(toY)
  const radius = reach + spacingPx * 1.5
  const softness = 2 * (spacingPx * 0.45) ** 2

  const pixels: number[] = []
  const alpha: number[] = []
  const index: number[] = []
  const weight: number[] = []
  for (let y = 0; y < height; y++) {
    // Only the nodes near this row can matter: skips most of the grid.
    const row = nodeY.flatMap((ny, i) => (Math.abs(ny - y) <= radius ? [i] : []))
    for (let x = 0; x < width; x++) {
      const d = distance[y * width + x] as number
      if (d >= reach) continue
      const fade = d <= solid ? 1 : 1 - (d - solid) / (reach - solid)
      const near: [number, number][] = []
      for (const i of row) {
        const dx = (nodeX[i] as number) - x
        const dy = (nodeY[i] as number) - y
        const sq = dx * dx + dy * dy
        if (sq <= radius * radius) near.push([i, sq])
      }
      if (!near.length) continue
      near.sort((a, b) => a[1] - b[1])
      // Relative to the closest node, so far pixels keep a usable weight.
      const closest = (near[0] as [number, number])[1]
      pixels.push(y * width + x)
      alpha.push(255 * MAX_ALPHA * fade * fade * (3 - 2 * fade))
      for (let k = 0; k < NEIGHBOURS; k++) {
        const item = near[k]
        index.push(item ? item[0] : 0)
        weight.push(item ? Math.exp((closest - item[1]) / softness) : 0)
      }
    }
  }
  return {
    width,
    height,
    bounds: { west, east, south: latitude(top - height / scale), north },
    pixels: Uint32Array.from(pixels),
    alpha: Uint8Array.from(alpha),
    nodeIndex: Uint16Array.from(index),
    nodeWeight: Float32Array.from(weight),
  }
}

/** Fills `out` (RGBA) with the field at a fractional hour. */
export function paint(geometry: FieldGeometry, frames: number[][], hour: number, out: Uint8ClampedArray) {
  const { pixels, alpha, nodeIndex, nodeWeight } = geometry
  const before = Math.min(Math.floor(hour), frames.length - 1)
  const after = Math.min(before + 1, frames.length - 1)
  const t = hour - before
  const a = frames[before] as number[]
  const b = frames[after] as number[]
  const now = new Float32Array(a.length)
  for (let i = 0; i < a.length; i++) {
    const from = a[i] as number
    const to = b[i] as number
    now[i] = from < 0 || to < 0 ? -1 : from + (to - from) * t
  }
  for (let p = 0; p < pixels.length; p++) {
    let sum = 0
    let total = 0
    for (let k = p * NEIGHBOURS; k < (p + 1) * NEIGHBOURS; k++) {
      const value = now[nodeIndex[k] as number] as number
      const w = nodeWeight[k] as number
      if (value < 0) continue
      sum += value * w
      total += w
    }
    const at = (pixels[p] as number) * 4
    if (total < 1e-6) {
      out[at + 3] = 0
      continue
    }
    const color = Math.min(RAMP_STEPS - 1, Math.round((sum / total) * 10)) * 3
    out[at] = PALETTE[color] as number
    out[at + 1] = PALETTE[color + 1] as number
    out[at + 2] = PALETTE[color + 2] as number
    out[at + 3] = alpha[p] as number
  }
}

export function createHeatField(heatmap: Heatmap, routes: Route[]): HeatField | null {
  const geometry = buildGeometry(heatmap, routes)
  const canvas = document.createElement('canvas')
  canvas.width = geometry.width
  canvas.height = geometry.height
  const context = canvas.getContext('2d')
  if (!context) return null
  const image = context.createImageData(geometry.width, geometry.height)
  const { west, east, south, north } = geometry.bounds
  return {
    canvas,
    corners: [[west, north], [east, north], [east, south], [west, south]],
    draw(layer, hour) {
      paint(geometry, heatmap.layers[layer], hour, image.data)
      context.putImageData(image, 0, 0)
    },
  }
}

/** Two-pass chamfer distance transform: pixels to the nearest route, in O(pixels). */
function distanceToRoutes(
  routes: Route[],
  width: number,
  height: number,
  toX: (lon: number) => number,
  toY: (lat: number) => number,
): Float32Array {
  const field = new Float32Array(width * height).fill(1e6)
  for (const route of routes) {
    for (let i = 1; i < route.path.length; i++) {
      const [lonA, latA] = route.path[i - 1] as [number, number, number]
      const [lonB, latB] = route.path[i] as [number, number, number]
      const x0 = toX(lonA)
      const y0 = toY(latA)
      const dx = toX(lonB) - x0
      const dy = toY(latB) - y0
      const steps = Math.max(1, Math.ceil(Math.hypot(dx, dy)))
      for (let s = 0; s <= steps; s++) {
        const x = Math.round(x0 + (dx * s) / steps)
        const y = Math.round(y0 + (dy * s) / steps)
        if (x >= 0 && y >= 0 && x < width && y < height) field[y * width + x] = 0
      }
    }
  }
  const sweep = (y: number, x: number, dir: 1 | -1) => {
    let best = field[y * width + x] as number
    const look = (nx: number, ny: number, cost: number) => {
      if (nx >= 0 && nx < width && ny >= 0 && ny < height) {
        best = Math.min(best, (field[ny * width + nx] as number) + cost)
      }
    }
    look(x - dir, y, 1)
    look(x, y - dir, 1)
    look(x - dir, y - dir, Math.SQRT2)
    look(x + dir, y - dir, Math.SQRT2)
    field[y * width + x] = best
  }
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) sweep(y, x, 1)
  for (let y = height - 1; y >= 0; y--) for (let x = width - 1; x >= 0; x--) sweep(y, x, -1)
  return field
}

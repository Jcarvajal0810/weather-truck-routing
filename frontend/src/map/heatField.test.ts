import { expect, test } from 'vitest'
import type { Heatmap, Route } from '../api'
import { buildGeometry, paint } from './heatField'
import { truckAt } from './truck'

const path: Route['path'] = [[-100, 40, 0], [-99, 40, 60], [-98, 40, 180]]
const route = { path } as Route

function heatmap(frames: number[][]): Heatmap {
  const nodes: [number, number][] = []
  for (const lon of [-100, -99.5, -99, -98.5, -98]) nodes.push([lon, 40])
  const layer = frames.map((frame) => (frame.length === 1 ? nodes.map(() => frame[0] as number) : frame))
  return { spacingMi: 26, nodes, layers: { risk: layer, wind: layer, rain: layer, snow: layer } }
}

function render(frames: number[][], hour: number) {
  const map = heatmap(frames)
  const geometry = buildGeometry(map, [route])
  const out = new Uint8ClampedArray(geometry.width * geometry.height * 4)
  paint(geometry, map.layers.risk, hour, out)
  const pixel = (x: number, y: number) => {
    const at = (Math.round(y * (geometry.height - 1)) * geometry.width + Math.round(x * (geometry.width - 1))) * 4
    return [...out.slice(at, at + 4)] as [number, number, number, number]
  }
  return pixel
}

test('colour is the value, not the density of points', () => {
  const [r, g, b] = render([[25]], 0)(0.5, 0.5)
  expect(r).toBeGreaterThan(240) // High is orange everywhere, however many nodes are near.
  expect(g).toBeGreaterThan(100)
  expect(b).toBeLessThan(80)
})

test('the field is strongest on the route and fades to nothing beside it', () => {
  const pixel = render([[25]], 0)
  expect(pixel(0.5, 0.5)[3]).toBeGreaterThan(180)
  expect(pixel(0.5, 0)[3]).toBeLessThan(10)
})

test('hours without a forecast stay transparent instead of looking safe', () => {
  expect(render([[-1]], 0)(0.5, 0.5)[3]).toBe(0)
})

test('values between two hours are interpolated', () => {
  const half = render([[0], [48]], 0.5)(0.5, 0.5)
  expect(half).toEqual(render([[24]], 0)(0.5, 0.5))
})

test('the last hour can be painted', () => {
  expect(render([[5], [35]], 1)(0.5, 0.5)).toEqual(render([[35]], 0)(0.5, 0.5))
})

test('the truck follows the clock and stops at the destination', () => {
  expect(truckAt(path, 30).lngLat[0]).toBeCloseTo(-99.5)
  expect(truckAt(path, 120).lngLat[0]).toBeCloseTo(-98.5)
  expect(truckAt(path, 30).heading).toBeCloseTo(90)
  expect(truckAt(path, 999)).toMatchObject({ lngLat: [-98, 40], arrived: true })
})

import 'maplibre-gl/dist/maplibre-gl.css'
import {
  AttributionControl,
  LngLatBounds,
  Map as MapLibre,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type CanvasSource,
  type ExpressionSpecification,
  type GeoJSONSource,
  type StyleSpecification,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import { LEVELS, type Checkpoint, type HeatLayer, type TripPlan } from '../api'
import type { Clock } from '../clock'
import { duration, placeName, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'
import { createHeatField } from './heatField'
import { truckAt } from './truck'

setWorkerUrl(workerUrl)

const BASEMAP = 'https://tiles.openfreemap.org/styles/dark'
const BASEMAP_TIMEOUT_MS = 6000
/** Routes and weather must stay usable when the free tile server is not. */
const BLANK: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#0b161c' } }],
}

const levelColor = [
  'match',
  ['get', 'level'],
  ...LEVELS.flatMap((level) => [level, LEVEL_STYLE[level].color]),
  LEVEL_STYLE.UNKNOWN.color,
] as unknown as ExpressionSpecification

const isSelected = (id: string): ExpressionSpecification => ['==', ['get', 'route'], id]

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  focused: { checkpoint: Checkpoint } | null
  layer: HeatLayer
  clock: Clock
  onSelectRoute: (id: string) => void
  onSelectCheckpoint: (routeId: string, index: number) => void
}

async function loadStyle(): Promise<StyleSpecification> {
  try {
    const response = await fetch(BASEMAP, { signal: AbortSignal.timeout(BASEMAP_TIMEOUT_MS) })
    if (response.ok) return (await response.json()) as StyleSpecification
  } catch {
    // Fall through to the blank map.
  }
  return BLANK
}

export function MapView(props: Props) {
  const { plan, selectedId, focused, layer, clock, onSelectRoute, onSelectCheckpoint } = props
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibre | null>(null)
  const [failed, setFailed] = useState(false)
  const handlers = useRef({ onSelectRoute, onSelectCheckpoint })
  useEffect(() => {
    handlers.current = { onSelectRoute, onSelectCheckpoint }
  })

  useEffect(() => {
    let disposed = false
    let instance: MapLibre | undefined
    void loadStyle().then((style) => {
      if (disposed || !container.current) return
      try {
        instance = new MapLibre({
          container: container.current,
          style,
          center: [-96.5, 39.2],
          zoom: 3.6,
          attributionControl: false,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
        })
      } catch {
        setFailed(true) // WebGL is off or not supported.
        return
      }
      instance.touchZoomRotate.disableRotation()
      instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
      instance.addControl(
        new AttributionControl({
          compact: true,
          customAttribution: '<a href="https://open-meteo.com/">Weather data by Open-Meteo.com</a>',
        }),
        'bottom-right',
      )
      const ready = instance
      instance.once('load', () => {
        if (disposed) return
        addLayers(ready)
        if (innerWidth <= 900) {
          // Starts open and covers the routes on a phone. It stays one tap away.
          const credits = container.current?.querySelector('.maplibregl-ctrl-attrib')
          credits?.classList.remove('maplibregl-compact-show')
          credits?.removeAttribute('open')
        }
        connectEvents(ready, handlers)
        setMap(ready)
      })
    })
    return () => {
      disposed = true
      instance?.remove()
      setMap(null)
    }
  }, [])

  // Geometry: only when a new plan arrives.
  useEffect(() => {
    if (!map) return
    const { lines, points } = toGeoJson(plan)
    void (map.getSource('routes') as GeoJSONSource).setData(lines)
    void (map.getSource('checkpoints') as GeoJSONSource).setData(points)
    if (!plan) return
    const bounds = new LngLatBounds()
    plan.routes.forEach((r) => r.path.forEach(([lng, lat]) => bounds.extend([lng, lat])))
    map.fitBounds(bounds, { padding: { top: 72, right: 84, bottom: 48, left: 64 }, duration: reducedMotion() ? 0 : 900 })
    const ends = (['origin', 'destination'] as const).map((end) => {
      const element = document.createElement('div')
      element.className = `endpoint endpoint-${end}`
      element.textContent = placeName(plan.trip[end].label)
      return new Marker({ element, anchor: 'bottom', offset: [0, -10] })
        .setLngLat([plan.trip[end].lon, plan.trip[end].lat])
        .addTo(map)
    })
    return () => ends.forEach((marker) => marker.remove())
  }, [map, plan])

  // Selection: paint changes only.
  useEffect(() => {
    if (!map || !plan || !selectedId) return
    const chosen = isSelected(selectedId)
    map.setPaintProperty('route-line', 'line-width', ['case', chosen, 5.5, 3])
    map.setPaintProperty('route-line', 'line-opacity', ['case', chosen, 1, 0.55])
    map.setPaintProperty('route-casing', 'line-width', ['case', chosen, 10, 5])
    map.setPaintProperty('route-casing', 'line-color', ['case', chosen, '#f4f7f8', '#08131a'])
    map.setLayoutProperty('route-line', 'line-sort-key', ['case', chosen, 1, 0])
    map.setLayoutProperty('route-casing', 'line-sort-key', ['case', chosen, 1, 0])
    map.setPaintProperty('checkpoint', 'circle-opacity', ['case', chosen, 1, 0.5])
    map.setPaintProperty('checkpoint', 'circle-stroke-opacity', ['case', chosen, 1, 0.4])
    map.setLayoutProperty('checkpoint', 'circle-sort-key', ['case', chosen, 1, 0])
    map.setFilter('checkpoint-eta', chosen)

    const tags = plan.routes.map((route) => {
      const element = document.createElement('button')
      element.type = 'button'
      element.className = 'route-tag'
      element.dataset.selected = String(route.id === selectedId)
      element.setAttribute('aria-label', `Select route ${route.rank}`)
      element.innerHTML = `<b>${route.rank}</b><span>${duration(route.durationMin)}</span>`
      element.addEventListener('click', () => handlers.current.onSelectRoute(route.id))
      // Spread the tags along the trip so that close routes do not stack them.
      const share = 0.3 + 0.2 * (route.rank - 1)
      const { lngLat } = truckAt(route.path, route.durationMin * share)
      return new Marker({ element, anchor: 'bottom', offset: [0, -12] }).setLngLat(lngLat).addTo(map)
    })
    return () => tags.forEach((tag) => tag.remove())
  }, [map, plan, selectedId])

  // Weather field: one canvas per plan, repainted when the hour or the layer changes.
  useEffect(() => {
    if (!map || !plan) return
    const field = createHeatField(plan.heatmap, plan.routes)
    if (!field) return
    field.draw(layer, clock.get())
    map.addSource('heat', {
      type: 'canvas',
      canvas: field.canvas,
      coordinates: field.corners,
      animate: false,
    })
    map.addLayer(
      {
        id: 'heat',
        type: 'raster',
        source: 'heat',
        paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' },
      },
      'route-casing',
    )
    const source = map.getSource('heat') as CanvasSource
    let frame = 0
    const redraw = () => {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        field.draw(layer, clock.get())
        // A paused canvas source uploads its pixels only when told to.
        source.play()
        source.pause()
        map.triggerRepaint()
      })
    }
    const stop = clock.subscribe(redraw)
    return () => {
      stop()
      cancelAnimationFrame(frame)
      if (!map.style) return // The map was removed first.
      map.removeLayer('heat')
      map.removeSource('heat')
    }
  }, [map, plan, layer, clock])

  // Truck: follows the clock along the selected route.
  useEffect(() => {
    const route = plan?.routes.find((r) => r.id === selectedId)
    if (!map || !route) return
    const element = document.createElement('div')
    element.className = 'truck'
    element.innerHTML =
      '<svg viewBox="0 0 28 28" aria-hidden="true"><path d="M14 3 23 24 14 19.5 5 24Z"/></svg>'
    const arrow = element.firstElementChild as SVGElement
    const marker = new Marker({ element }).setLngLat(route.path[0]?.slice(0, 2) as [number, number])
    marker.addTo(map)
    const move = () => {
      const { lngLat, heading } = truckAt(route.path, clock.get() * 60)
      marker.setLngLat(lngLat)
      arrow.style.transform = `rotate(${heading}deg)`
    }
    move()
    const stop = clock.subscribe(move)
    return () => {
      stop()
      marker.remove()
    }
  }, [map, plan, selectedId, clock])

  // Checkpoint detail.
  useEffect(() => {
    if (!map || !focused) return
    const { checkpoint } = focused
    const at: [number, number] = [checkpoint.lon, checkpoint.lat]
    const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 14, maxWidth: '260px' })
      .setLngLat(at)
      .setDOMContent(describe(checkpoint))
      .addTo(map)
    if (!map.getBounds().contains(at)) map.easeTo({ center: at, duration: reducedMotion() ? 0 : 500 })
    return () => {
      popup.remove()
    }
  }, [map, focused])

  return (
    <div className="map">
      <div ref={container} className="map-canvas" />
      {failed && (
        <p className="map-failed" role="alert">
          This browser cannot draw the map because WebGL is off. The route comparison still works.
        </p>
      )}
    </div>
  )
}

const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

function addLayers(map: MapLibre) {
  const empty: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
  map.addSource('routes', { type: 'geojson', data: empty })
  map.addSource('checkpoints', { type: 'geojson', data: empty })
  // Keep the basemap's place names readable above the weather field.
  const labels = map.getStyle().layers.find((l) => l.type === 'symbol')?.id
  const line = { type: 'line', source: 'routes', layout: { 'line-cap': 'round', 'line-join': 'round' } } as const
  map.addLayer({ ...line, id: 'route-casing' }, labels)
  map.addLayer({ ...line, id: 'route-line', paint: { 'line-color': levelColor } }, labels)
  map.addLayer({ ...line, id: 'route-hit', paint: { 'line-width': 18, 'line-opacity': 0 } })
  map.addLayer({
    id: 'checkpoint',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': levelColor,
      'circle-radius': [
        'interpolate', ['linear'], ['zoom'],
        3.5, ['case', ['in', ['get', 'level'], ['literal', ['SEVERE', 'NO_TRAVEL']]], 3.4, 2.6],
        5, ['case', ['in', ['get', 'level'], ['literal', ['SEVERE', 'NO_TRAVEL']]], 5, 4],
        8, ['case', ['in', ['get', 'level'], ['literal', ['SEVERE', 'NO_TRAVEL']]], 8, 6.5],
      ],
      'circle-stroke-color': '#0b161c',
      'circle-stroke-width': 1.5,
    },
  })
  map.addLayer({
    id: 'checkpoint-eta',
    type: 'symbol',
    source: 'checkpoints',
    layout: {
      'text-field': ['get', 'eta'],
      'text-font': ['Noto Sans Regular'],
      'text-size': 11.5,
      'text-offset': [0, 1.1],
      'text-anchor': 'top',
      'text-padding': 14,
      'symbol-sort-key': ['get', 'order'],
    },
    paint: { 'text-color': '#f4f7f8', 'text-halo-color': '#0b161c', 'text-halo-width': 1.6 },
  })
}

function connectEvents(
  map: MapLibre,
  handlers: { current: Pick<Props, 'onSelectRoute' | 'onSelectCheckpoint'> },
) {
  map.on('click', (event) => {
    const { x, y } = event.point
    const around: [[number, number], [number, number]] = [[x - 7, y - 7], [x + 7, y + 7]]
    const hit =
      map.queryRenderedFeatures(around, { layers: ['checkpoint'] })[0] ??
      map.queryRenderedFeatures(event.point, { layers: ['route-hit'] })[0]
    if (!hit) return
    const { route, index } = hit.properties as { route: string; index?: number }
    if (index === undefined) handlers.current.onSelectRoute(route)
    else handlers.current.onSelectCheckpoint(route, index)
  })
  for (const id of ['checkpoint', 'route-hit']) {
    map.on('mouseenter', id, () => (map.getCanvas().style.cursor = 'pointer'))
    map.on('mouseleave', id, () => (map.getCanvas().style.cursor = ''))
  }
}

function toGeoJson(plan: TripPlan | null) {
  const lines: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
  const points: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
  for (const route of plan?.routes ?? []) {
    for (const { level, from, to } of route.segments) {
      const coordinates = route.path.slice(from, to + 1).map(([lng, lat]) => [lng, lat])
      lines.features.push({
        type: 'Feature',
        properties: { route: route.id, level },
        geometry: { type: 'LineString', coordinates },
      })
    }
    route.checkpoints.forEach(({ level, lon, lat, eta, timezone }, index) => {
      points.features.push({
        type: 'Feature',
        properties: {
          route: route.id,
          level,
          index,
          eta: placeTime(eta, timezone, false),
          order: index % 4 === 0 ? 0 : 1,
        },
        geometry: { type: 'Point', coordinates: [lon, lat] },
      })
    })
  }
  return { lines, points }
}

function describe(checkpoint: Checkpoint): HTMLElement {
  const { label, color } = LEVEL_STYLE[checkpoint.level]
  const root = document.createElement('div')
  root.className = 'popup'
  const add = (tag: string, text: string, className = '') => {
    const element = document.createElement(tag)
    element.textContent = text
    element.className = className
    root.append(element)
    return element
  }
  add('strong', label).style.setProperty('--level', color)
  add('p', `Mile ${Math.round(checkpoint.mile)}, ${placeTime(checkpoint.eta, checkpoint.timezone)}`)
  add('p', checkpoint.reason)
  if (checkpoint.weather) {
    const { windMph, gustMph, rainInHr, snowInHr } = checkpoint.weather
    const gusts = gustMph === null ? '' : `, gusts ${gustMph.toFixed(1)}`
    add('p', `Wind ${windMph.toFixed(1)} mph${gusts}`, 'popup-data')
    add('p', `Rain ${rainInHr.toFixed(2)} in/hr, snow ${snowInHr.toFixed(1)} in/hr`, 'popup-data')
  }
  return root
}

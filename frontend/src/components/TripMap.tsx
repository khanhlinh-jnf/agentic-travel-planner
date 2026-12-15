import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Expand, LocateFixed, MapPin, MapPinned, X } from 'lucide-react'
import { safeUrl } from '../lib/api'
import { ExternalLink, IconButton } from './ui'
import type { Plan, Place } from '../lib/types'

type Location = { lat: number; lon: number; label: string }
type LocatedPlace = Place & Location
const cache = new Map<string, Location | null>()
function cacheLocation(key: string, value: Location | null) {
  if (cache.size >= 100) cache.delete(cache.keys().next().value!)
  cache.set(key, value)
}
const normalized = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .toLowerCase()
function coreName(value: string) {
  return normalized(value)
    .replace(
      /bai bien|beach|bao tang|museum|da nang|viet nam|vietnam|market|restaurant|temple/g,
      '',
    )
    .replace(/[^a-z0-9 ]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}
function cityQuery(destination: string) {
  const value = normalized(destination)
  return /da nang|dad/.test(value)
    ? 'Da Nang Vietnam'
    : /phu quoc|pqc/.test(value)
      ? 'Phu Quoc Vietnam'
      : /tokyo|nrt/.test(value)
        ? 'Tokyo Japan'
        : destination
}
async function locate(
  query: string,
  signal: AbortSignal,
  near?: Location,
  expectedName?: string,
): Promise<Location | null> {
  const key = `${query}|${near ? `${near.lat.toFixed(1)},${near.lon.toFixed(1)}` : ''}`
  if (cache.has(key)) return cache.get(key) || null
  try {
    const params = new URLSearchParams({ q: query, limit: '5' })
    if (near) {
      params.set('lat', String(near.lat))
      params.set('lon', String(near.lon))
    }
    const response = await fetch(`https://photon.komoot.io/api/?${params}`, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(7_000)]),
    })
    if (!response.ok) return null
    const data = await response.json()
    for (const feature of data.features || []) {
      if (feature.geometry?.type !== 'Point') continue
      if (expectedName) {
        const candidate = coreName(feature.properties?.name || '')
        const wanted = coreName(expectedName)
        if (
          feature.properties?.osm_key === 'highway' ||
          candidate.length < 3 ||
          wanted.length < 3 ||
          (!candidate.includes(wanted) && !wanted.includes(candidate))
        )
          continue
      }
      const [lon, lat] = feature.geometry.coordinates
      if (
        !Number.isFinite(lat) ||
        !Number.isFinite(lon) ||
        Math.abs(lat) > 90 ||
        Math.abs(lon) > 180
      )
        continue
      if (near && L.latLng(lat, lon).distanceTo([near.lat, near.lon]) > 120_000) continue
      const location = { lat, lon, label: feature.properties?.name || query }
      cacheLocation(key, location)
      return location
    }
    cacheLocation(key, null)
    return null
  } catch {
    return null
  }
}

export function TripMap({
  plan,
  destination,
  day,
  selected,
  onSelect,
  onClose,
}: {
  plan?: Plan
  destination: string
  day: number
  selected: string | null
  onSelect: (name: string) => void
  onClose: () => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const layer = useRef<L.LayerGroup | null>(null)
  const [locations, setLocations] = useState<LocatedPlace[]>([])
  const [status, setStatus] = useState<'idle' | 'loading' | 'ready' | 'unavailable'>('idle')
  const [tileError, setTileError] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [visible, setVisible] = useState(true)
  const [mapSize, setMapSize] = useState('')
  const retry = useRef(0)
  const [attempt, setAttempt] = useState(0)
  const names =
    plan?.itinerary
      .find((item) => item.day === day)
      ?.activities.map((activity) => activity.place_name)
      .filter(Boolean) || []
  const visiblePlaces = locations.filter((place) => names.includes(place.name))
  const selectedPlace = locations.find((place) => place.name === selected)

  useEffect(() => {
    if (!container.current) return
    const instance = L.map(container.current, {
      zoomControl: false,
      scrollWheelZoom: false,
      attributionControl: true,
    }).setView([20, 0], 2)
    L.control.zoom({ position: 'bottomright' }).addTo(instance)
    const tiles = L.tileLayer(
      import.meta.env.VITE_MAP_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      {
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a>',
        maxZoom: 19,
      },
    ).addTo(instance)
    tiles.on('tileerror', () => setTileError(true))
    map.current = instance
    layer.current = L.layerGroup().addTo(instance)
    const observer = new ResizeObserver(() => {
      instance.invalidateSize()
      const width = container.current?.clientWidth || 0
      const height = container.current?.clientHeight || 0
      setMapSize(width && height ? `${width}x${height}` : '')
    })
    observer.observe(container.current)
    return () => {
      observer.disconnect()
      instance.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    const abort = new AbortController()
    setLocations([])
    if (!destination) {
      setStatus('idle')
      return () => abort.abort()
    }
    setStatus('loading')
    async function resolve() {
      const city = await locate(cityQuery(destination), abort.signal)
      if (abort.signal.aborted) return
      if (city) map.current?.setView([city.lat, city.lon], 12)
      const scheduled = new Set(
        plan?.itinerary.flatMap((day) => day.activities.map((item) => item.place_name)),
      )
      const places = (plan?.places || [])
        .filter(
          (place) =>
            place.source_url && !/điểm tham quan trung tâm|quán ăn địa phương/i.test(place.name),
        )
        .sort((a, b) => Number(scheduled.has(b.name)) - Number(scheduled.has(a.name)))
        .slice(0, Math.max(12, scheduled.size))
      const resolved: LocatedPlace[] = []
      for (const place of places) {
        if (abort.signal.aborted) return
        const point = await locate(
          `${place.name}, ${destination}`,
          abort.signal,
          city || undefined,
          place.name,
        )
        if (point) {
          resolved.push({ ...place, ...point })
          if (!abort.signal.aborted) setLocations([...resolved])
        }
      }
      if (!abort.signal.aborted) setStatus(city || resolved.length ? 'ready' : 'unavailable')
    }
    void resolve()
    return () => abort.abort()
  }, [destination, plan?.places, attempt])

  useEffect(() => {
    if (!map.current || !layer.current || !mapSize) return
    layer.current.clearLayers()
    visiblePlaces.forEach((place, index) => {
      const icon = L.divIcon({
        className: 'map-pin-wrapper',
        html: `<span class="map-pin ${place.name === selected ? 'is-selected' : ''}">${index + 1}</span>`,
        iconSize: [36, 42],
        iconAnchor: [18, 40],
      })
      const marker = L.marker([place.lat, place.lon], {
        icon,
        title: place.name,
        alt: place.name,
        keyboard: true,
      }).addTo(layer.current!)
      marker.on('click', () => onSelect(place.name))
      const label = document.createElement('span')
      label.textContent = place.name
      marker.bindTooltip(label, { direction: 'top', offset: [0, -36] })
    })
    if (visiblePlaces.length > 1 && !selected)
      map.current.fitBounds(L.latLngBounds(visiblePlaces.map((place) => [place.lat, place.lon])), {
        padding: [45, 70],
        maxZoom: 14,
      })
    if (selectedPlace)
      map.current.flyTo([selectedPlace.lat, selectedPlace.lon], 15, {
        animate: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        duration: 0.5,
      })
    // The parent callback is stable; marker state is rebuilt only when the view changes.
  }, [locations, day, selected, onSelect, mapSize])

  useEffect(() => {
    map.current?.invalidateSize()
  }, [fullscreen, visible])
  function fit() {
    if (locations.length)
      map.current?.fitBounds(L.latLngBounds(locations.map((place) => [place.lat, place.lon])), {
        padding: [48, 70],
        maxZoom: 14,
      })
  }
  return (
    <section
      className={`map-panel ${fullscreen ? 'map-panel--fullscreen' : ''}`}
      aria-label="Bản đồ chuyến đi"
    >
      <div className="panel-heading">
        <div>
          <MapPinned size={17} aria-hidden="true" />
          <h2>Bản đồ</h2>
        </div>
        <div>
          <IconButton
            label={fullscreen ? 'Thu nhỏ bản đồ' : 'Mở rộng bản đồ'}
            onClick={() => setFullscreen(!fullscreen)}
          >
            <Expand size={16} />
          </IconButton>
          <IconButton
            label="Ẩn bản đồ"
            onClick={() => {
              setFullscreen(false)
              onClose()
            }}
          >
            <X size={17} />
          </IconButton>
        </div>
      </div>
      <div className="map-area">
        <div
          ref={container}
          className="leaflet-map"
          aria-label={`Bản đồ ${destination || 'điểm đến'}`}
        />
        <div className="map-location-label">
          <MapPin size={14} aria-hidden="true" />
          {destination || 'Chờ điểm đến'}
        </div>
        <button
          className="map-fit icon-button"
          aria-label="Xem tất cả địa điểm"
          title="Xem tất cả địa điểm"
          onClick={fit}
          disabled={!locations.length}
        >
          <LocateFixed size={19} />
        </button>
        {(!plan || status === 'unavailable' || tileError) && (
          <div className="map-notice">
            <MapPin size={21} aria-hidden="true" />
            <strong>
              {!plan
                ? 'Một hành trình đang hình thành'
                : tileError
                  ? 'Chưa tải được nền bản đồ'
                  : 'Chưa xác định được tọa độ'}
            </strong>
            <p>
              {!plan
                ? 'Địa điểm từ kế hoạch sẽ xuất hiện ở đây khi có kết quả.'
                : 'Bạn vẫn có thể xem địa điểm qua liên kết nguồn trong lịch trình.'}
            </p>
            {plan && (
              <button
                className="text-link"
                onClick={() => {
                  setTileError(false)
                  retry.current += 1
                  setAttempt(retry.current)
                  map.current?.eachLayer((item) => {
                    if (item instanceof L.TileLayer) item.redraw()
                  })
                }}
              >
                Thử tải bản đồ
              </button>
            )}
          </div>
        )}
        {selectedPlace && (
          <div className="map-selected">
            <div>
              <MapPin size={17} aria-hidden="true" />
              <strong>{selectedPlace.name}</strong>
              <IconButton label="Đóng địa điểm đã chọn" onClick={() => onSelect('')}>
                <X size={15} />
              </IconButton>
            </div>
            <p>{selectedPlace.address}</p>
            {safeUrl(selectedPlace.source_url) && (
              <ExternalLink href={safeUrl(selectedPlace.source_url)!}>
                Xem trên Google Maps
              </ExternalLink>
            )}
          </div>
        )}
      </div>
      <div className="map-legend">
        <span className="map-dot" />
        {status === 'loading'
          ? 'Đang xác định vị trí từ OpenStreetMap…'
          : `${visiblePlaces.length} địa điểm xác định được${day ? ` · Ngày ${day}` : ''}`}
        <button onClick={() => setVisible(!visible)} aria-expanded={visible}>
          {visible ? 'Ẩn' : 'Xem'} ghi chú
        </button>
      </div>
      {visible && (
        <p className="map-disclaimer">
          Vị trí tra cứu gần đúng qua Photon / OpenStreetMap. Chưa có tính năng tối ưu tuyến đường.
        </p>
      )}
    </section>
  )
}

import type { SavedTrip } from './types'

const TRIPS_KEY = 'agentic-travel.trips.v1'
export function readTrips(): SavedTrip[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(TRIPS_KEY) || '[]')
    return Array.isArray(parsed)
      ? parsed
          .filter(
            (item) =>
              typeof item?.id === 'string' &&
              typeof item?.result?.thread_id === 'string' &&
              typeof item?.result?.state?.raw_request === 'string' &&
              typeof item?.result?.status === 'string' &&
              Array.isArray(item?.result?.observability?.runs) &&
              Array.isArray(item?.messages) &&
              item.messages.every(
                (message: { role?: unknown; text?: unknown }) =>
                  (message.role === 'user' || message.role === 'assistant') &&
                  typeof message.text === 'string',
              ),
          )
          .slice(0, 12)
      : []
  } catch {
    return []
  }
}
export function writeTrips(trips: SavedTrip[]) {
  localStorage.setItem(TRIPS_KEY, JSON.stringify(trips.slice(0, 12)))
}
export function browserId() {
  const key = 'agentic-travel.visitor.v1'
  try {
    const value = localStorage.getItem(key) || crypto.randomUUID()
    localStorage.setItem(key, value)
    return value
  } catch {
    return crypto.randomUUID()
  }
}

import type { Activity, Hotel, Plan } from './types'
import { timeLabels } from './content'

function mapsSearch(...parts: (string | null)[]) {
  const query = parts.filter(Boolean).join(', ')
  return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(query)
}

export function activityPeriod(item: Activity) {
  return /^(ăn trưa|bữa trưa|lunch)/i.test(item.title) ? 'Buổi trưa' : timeLabels[item.time_of_day]
}

export function activityMap(item: Activity, destination: string) {
  if (!item.place_name || /^(điểm tham quan trung tâm|quán ăn địa phương)/i.test(item.place_name))
    return
  if (item.maps_url && /^https:\/\/(www\.)?google\.com\/maps\//i.test(item.maps_url))
    return item.maps_url
  return mapsSearch(item.place_name, item.address || destination)
}

export function trackerDays(
  plan: Plan,
  hotelForDate: (date: string) => Hotel,
  hotelText: (value: string, date: string) => string,
) {
  return plan.itinerary.map((day) => {
    const hotel = hotelForDate(day.date)
    const rows = day.activities.map((item) => {
      const evidence = plan.places.find((p) => p.name === item.place_name)
      return {
        period: activityPeriod(item),
        title: hotelText(item.title, day.date),
        description: hotelText(item.description, day.date),
        name: item.place_name,
        address: item.address || evidence?.address,
        source: item.place_source || evidence?.source,
        guide: evidence?.guide_url,
        map: activityMap(item, hotel.destination),
        estimate: item.estimated_cost_per_person,
      }
    })
    return {
      day: day.day,
      date: day.date,
      hotel,
      hotelMap:
        hotel.source === 'mock' ? undefined : mapsSearch(hotel.name, hotel.area, hotel.destination),
      rows,
      total: rows.reduce((sum, row) => sum + row.estimate, 0),
    }
  })
}
export type TrackerDays = ReturnType<typeof trackerDays>

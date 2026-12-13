import type { Flight, Hotel, Plan } from './types'

/** Match Python's round-to-even for VND budget previews. API remains authoritative. */
function roundEven(value: number) {
  const floor = Math.floor(value)
  return value - floor === 0.5 ? (floor % 2 === 0 ? floor : floor + 1) : Math.round(value)
}
export function hotelNights(plan: Plan) {
  const nights: { date: string; hotelId: string }[] = []
  for (const stay of plan.hotel_stays) {
    for (let index = 0; index < stay.nights; index++) {
      const date = new Date(`${stay.check_in_date}T12:00:00Z`)
      date.setUTCDate(date.getUTCDate() + index)
      nights.push({ date: date.toISOString().slice(0, 10), hotelId: stay.hotel.id })
    }
  }
  return nights
}
export function previewBudget(plan: Plan, flight: Flight, hotels: Hotel[]) {
  const hotel = hotels.reduce((total, item) => total + item.nightly_price, 0)
  const subtotal =
    flight.total_price +
    hotel +
    plan.budget.activities +
    plan.budget.food +
    plan.budget.local_transport
  const buffer = roundEven(subtotal * plan.budget.buffer_rate)
  const estimated_total = subtotal + buffer
  return {
    ...plan.budget,
    flight: flight.total_price,
    hotel,
    buffer,
    estimated_total,
    remaining_budget: plan.budget.total_budget - estimated_total,
    is_over_budget: estimated_total > plan.budget.total_budget,
  }
}

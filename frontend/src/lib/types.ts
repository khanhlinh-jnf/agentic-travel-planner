export interface TripRequest {
  origin: string | null
  destination: string | null
  departure_date: string | null
  return_date: string | null
  duration_days: number | null
  travelers: number | null
  total_budget: number | null
  interests: string[]
  travel_pace: string | null
}
export interface FlightSegment {
  airline: string
  flight_number?: string | null
  origin_airport: string
  destination_airport: string
  departure_at: string
  arrival_at: string
}
export interface FlightLeg {
  segments: FlightSegment[]
  duration_minutes?: number | null
  stops?: number | null
}
export interface Flight {
  id: string
  airline: string
  origin: string
  destination: string
  departure_date: string
  return_date: string | null
  departure_time: string | null
  arrival_time: string | null
  price_per_person: number
  total_price: number
  source: string
  source_url: string | null
  stops?: number | null
  duration_minutes?: number | null
  price_scope: string
  price_note?: string | null
  fare_source?: 'google_flights' | 'separate_tickets' | 'google_travel_explore' | null
  outbound_leg?: FlightLeg | null
  return_leg?: FlightLeg | null
}
export interface Hotel {
  id: string
  name: string
  destination: string
  area: string | null
  rating: number | null
  rating_scale?: 5 | 10
  stars: number | null
  nightly_price: number
  total_price: number
  nights: number
  source: string
  source_url: string | null
  image_url: string | null
  amenities: string[]
  room_type?: string | null
}
export interface Place {
  guide_url?: string | null
  name: string
  address: string | null
  category?: string | null
  rating?: number | null
  review_count?: number | null
  source: string
  source_url: string | null
  image_url?: string | null
}
export interface Activity {
  time_of_day: 'morning' | 'afternoon' | 'evening' | 'flexible'
  title: string
  description: string
  estimated_cost_per_person: number
  needs_verification: boolean
  place_name: string | null
  address: string | null
  maps_url: string | null
  place_source: string | null
  image_url: string | null
  rating?: number | null
  review_count?: number | null
}
export interface Day {
  day: number
  date: string
  title: string
  activities: Activity[]
}
export interface Budget {
  flight: number
  hotel: number
  activities: number
  food: number
  local_transport: number
  buffer: number
  estimated_total: number
  total_budget: number
  remaining_budget: number
  is_over_budget: boolean
  buffer_rate: number
  line_items: {
    category: string
    label: string
    quantity: number
    unit_price: number
    total: number
    note?: string | null
  }[]
}
export interface Plan {
  selected_flight_id: string
  selected_hotel_id: string
  recommended_flight: Flight
  alternative_flights: Flight[]
  recommended_hotel: Hotel
  alternative_hotels: Hotel[]
  hotel_stays: {
    check_in_date: string
    check_out_date: string
    hotel: Hotel
    nights: number
    total_price: number
  }[]
  places: Place[]
  itinerary: Day[]
  budget: Budget
  rationale: string
  warnings: string[]
}
export interface ProgressEvent {
  run_id: string
  seq: number
  actor: string
  status: string
  kind: string
  detail: string
  elapsed_ms: number
  duration_ms?: number
  thread_id?: string
  agents?: string[]
  parent?: string | null
  engine?: string
  deep_search?: boolean
}
export interface Run {
  run_id: string
  action: string
  status: string
  elapsed_ms: number
  llm_calls: number
  input_tokens: number
  output_tokens: number
  cost_usd: number | null
  mcp_tool_calls: number
  usage_incomplete: boolean
  events: ProgressEvent[]
  trace_url: string | null
  prompts: unknown[]
}
export interface TripResponse {
  messages?: Message[]
  thread_id: string
  status: string
  phase: string
  interrupt: { kind: 'clarification' | 'plan_review'; message: string; questions?: string[] } | null
  state: {
    llm_model?: TripModel | null
    raw_request: string
    trip_request?: TripRequest
    trip_plan?: Plan
    errors: string[]
    warnings: string[]
    missing_fields?: string[]
    validation_errors?: string[]
    metrics?: Record<string, number>
  }
  observability: { runs: Run[]; latest: Run | null }
}
export interface Message {
  role: 'user' | 'assistant'
  text: string
}
export interface SavedTrip {
  id: string
  updated: string
  result: TripResponse
  messages: Message[]
}
export interface ResumePayload {
  action?: 'revise' | 'approve'
  message?: string
  selected_flight_id?: string
  hotel_selection_ids?: string[]
}
export const modelNames = {
  'gpt-6-luna': 'GPT-6 Luna',
  'gpt-6.1-terra': 'GPT-6.1 Terra',
  'gemini-3.5-flash-lite': 'Gemini 3.5 Flash Lite',
} as const
export type TripModel = keyof typeof modelNames
export interface Capabilities {
  available_models?: TripModel[]
  openai_gateway?: string
  llm_mode: string
  llm_provider: 'gemini' | 'openai'
  llm_model: string
  travel_data_mode: string
  trip_persistence: string
}
export interface FlightOffer {
  seller: string
  price: number | null
  currency: string
  booking_url: string | null
  requires_provider_form: boolean
  baggage: string[]
}
export interface FlightLookup {
  source: string
  warning: string | null
  results: FlightOffer[]
}
export interface HotelLookup {
  source: string
  warning: string | null
  hotel: Hotel | null
}

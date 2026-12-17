import { useState } from 'react'
import {
  ArrowRight,
  BedDouble,
  ChevronDown,
  ExternalLink as ExternalIcon,
  LoaderCircle,
  Plane,
  Star,
} from 'lucide-react'
import type { Flight, FlightLookup, Hotel, HotelLookup, Plan } from '../lib/types'
import { money, shortDate } from '../lib/content'
import { request, safeUrl } from '../lib/api'
import { hotelNights } from '../lib/budget'
import { Alert, Button, ExternalLink, Source } from './ui'
import { ProviderPhoto } from './ProviderPhoto'

export function TravelOptions({
  plan,
  threadId,
  flightId,
  hotelIds,
  onFlightChange,
  onHotelChange,
  readonly,
  travelers,
}: {
  plan: Plan
  threadId: string
  flightId: string
  hotelIds: string[]
  onFlightChange: (id: string) => void
  onHotelChange: (index: number, id: string) => void
  readonly: boolean
  travelers?: number | null
}) {
  const [lookupBusy, setLookupBusy] = useState('')
  const [error, setError] = useState('')
  const [flightLookup, setFlightLookup] = useState<{ id: string; data: FlightLookup } | null>(null)
  const [hotelLookup, setHotelLookup] = useState<{ id: string; data: HotelLookup } | null>(null)
  const [detailHotelId, setDetailHotelId] = useState(plan.selected_hotel_id)
  const flights = [plan.recommended_flight, ...plan.alternative_flights]
  const hotels = [plan.recommended_hotel, ...plan.alternative_hotels]
  const selectedFlight = flights.find((flight) => flight.id === flightId) || plan.recommended_flight
  const selectedHotel = hotels.find((hotel) => hotel.id === detailHotelId) || plan.recommended_hotel
  const nights = hotelNights(plan)
  async function lookup(kind: 'flight' | 'hotel', id: string) {
    setLookupBusy(kind)
    setError('')
    try {
      if (kind === 'flight')
        setFlightLookup({
          id,
          data: await request<FlightLookup>(`/api/trips/${threadId}/flight-booking-options`, {
            option_id: id,
          }),
        })
      else
        setHotelLookup({
          id,
          data: await request<HotelLookup>(`/api/trips/${threadId}/hotel-details`, {
            option_id: id,
          }),
        })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Chưa tra cứu được lựa chọn này.')
    } finally {
      setLookupBusy('')
    }
  }
  return (
    <div className="travel-options">
      <div className="subsection-title">
        <Plane size={18} aria-hidden="true" />
        <h3>Chuyến bay của bạn</h3>
        <span>{selectedFlight.price_scope === 'round_trip' ? 'Khứ hồi' : 'Một chiều'}</span>
      </div>
      <div className="flight-options">
        {flights.map((flight) => (
          <label
            className={`flight-option ${flight.id === flightId ? 'is-selected' : ''}`}
            key={flight.id}
          >
            <input
              type="radio"
              name="flight"
              value={flight.id}
              checked={flightId === flight.id}
              onChange={() => onFlightChange(flight.id)}
              disabled={readonly}
            />
            <span className="flight-option-body">
              <span className="flight-airline">
                {flight.airline}
                {flight.fare_source === 'google_travel_explore' ? (
                  <span className="source">Google Travel Explore · SerpApi</span>
                ) : (
                  <Source source={flight.source} />
                )}
              </span>
              <span className="flight-route">
                {flight.fare_source === 'google_travel_explore' ? (
                  <strong className="no-flight-time">Giá tham khảo · Chưa có giờ bay</strong>
                ) : (
                  <>
                    <strong>{flight.departure_time?.slice(0, 5) || 'Chưa có giờ'}</strong>
                    <span className="flight-path">
                      {flight.duration_minutes != null && (
                        <span className="flight-duration">
                          {Math.floor(flight.duration_minutes / 60)} giờ{' '}
                          {flight.duration_minutes % 60
                            ? `${flight.duration_minutes % 60} phút`
                            : ''}
                        </span>
                      )}
                      <span>
                        {flight.stops === 0
                          ? 'Bay thẳng'
                          : flight.stops != null
                            ? `${flight.stops} điểm dừng`
                            : 'Xem chi tiết'}
                      </span>
                      <span className="flight-line">
                        <Plane size={13} aria-hidden="true" />
                      </span>
                    </span>
                    <strong>{flight.arrival_time?.slice(0, 5) || 'Chưa có giờ'}</strong>
                  </>
                )}
              </span>
              <span className="flight-cities">
                <span>
                  {flight.outbound_leg?.segments[0]?.origin_airport && (
                    <span className="flight-airport">
                      {flight.outbound_leg.segments[0].origin_airport}
                    </span>
                  )}
                  {flight.origin}
                </span>
                <span>
                  {flight.outbound_leg?.segments.at(-1)?.destination_airport && (
                    <span className="flight-airport">
                      {flight.outbound_leg.segments.at(-1)!.destination_airport}
                    </span>
                  )}
                  {flight.destination}
                </span>
              </span>
              <span className="flight-price">
                <span className="flight-total">
                  <span>
                    {flight.price_scope === 'round_trip' ? 'Tổng khứ hồi' : 'Tổng tiền vé'}
                    {travelers ? ` · ${travelers} người` : ''}
                  </span>
                  <strong>{money(flight.total_price)}</strong>
                </span>
                <small>{money(flight.price_per_person)}/người</small>
              </span>
            </span>
          </label>
        ))}
      </div>
      <FlightDetail flight={selectedFlight} />
      <div className="option-actions">
        {safeUrl(selectedFlight.source_url) && (
          <ExternalLink href={safeUrl(selectedFlight.source_url)!}>
            Xem nguồn chuyến bay
          </ExternalLink>
        )}
        {selectedFlight.fare_source !== 'google_travel_explore' &&
          selectedFlight.fare_source !== 'separate_tickets' && (
            <Button
              variant="secondary"
              disabled={!!lookupBusy || readonly}
              onClick={() => void lookup('flight', selectedFlight.id)}
            >
              {lookupBusy === 'flight' ? (
                <LoaderCircle size={15} className="spin" />
              ) : (
                <ExternalIcon size={14} />
              )}
              Tra nơi bán vé
            </Button>
          )}
      </div>
      {flightLookup?.id === selectedFlight.id && (
        <div className="lookup-result">
          <Source source={flightLookup.data.source} />
          {flightLookup.data.warning && <p className="muted">{flightLookup.data.warning}</p>}
          {flightLookup.data.results.length ? (
            flightLookup.data.results.map((offer, index) => (
              <div className="offer-row" key={index}>
                <div>
                  <strong>{offer.seller}</strong>
                  <small>
                    {offer.price == null
                      ? 'Chưa có giá'
                      : offer.currency === 'VND'
                        ? money(offer.price)
                        : `${offer.price} ${offer.currency}`}
                  </small>
                  {offer.baggage?.length > 0 && <small>{offer.baggage.join(' · ')}</small>}
                </div>
                {safeUrl(offer.booking_url) ? (
                  <ExternalLink href={safeUrl(offer.booking_url)!}>Xem nơi bán</ExternalLink>
                ) : (
                  <span className="muted">
                    {offer.requires_provider_form
                      ? 'Tiếp tục tại nhà cung cấp'
                      : 'Chưa có liên kết'}
                  </span>
                )}
              </div>
            ))
          ) : (
            <p>Chưa có nơi bán vé trả về.</p>
          )}
          <p className="small-note">Tra cứu thông tin; chưa đặt vé hoặc giữ chỗ.</p>
        </div>
      )}
      <div className="subsection-title stays-heading">
        <BedDouble size={18} aria-hidden="true" />
        <h3>Một nơi để trở về</h3>
        <span>{nights.length} đêm</span>
      </div>
      <div className="night-selections">
        {nights.map((night, index) => (
          <label className="night-field" key={`${night.date}-${index}`}>
            <span>
              Đêm {index + 1}
              <small>{shortDate(night.date)}</small>
            </span>
            <span className="select-wrap">
              <select
                aria-label={`Khách sạn đêm ${index + 1}`}
                value={hotelIds[index] || night.hotelId}
                onChange={(event) => onHotelChange(index, event.target.value)}
                disabled={readonly}
              >
                {hotels.map((hotel) => (
                  <option value={hotel.id} key={hotel.id}>
                    {hotel.name} · {money(hotel.nightly_price)}
                  </option>
                ))}
              </select>
              <ChevronDown size={14} aria-hidden="true" />
            </span>
          </label>
        ))}
      </div>
      <div className="hotel-detail">
        <label className="field">
          Khách sạn cần xem chi tiết
          <select
            value={detailHotelId}
            onChange={(event) => {
              setDetailHotelId(event.target.value)
              setHotelLookup(null)
            }}
          >
            {hotels.map((hotel) => (
              <option key={hotel.id} value={hotel.id}>
                {hotel.name}
              </option>
            ))}
          </select>
        </label>
        <HotelDetail hotel={selectedHotel} />
        <div className="option-actions">
          {safeUrl(selectedHotel.source_url) && (
            <ExternalLink href={safeUrl(selectedHotel.source_url)!}>
              Xem nguồn khách sạn
            </ExternalLink>
          )}
          <Button
            variant="secondary"
            disabled={!!lookupBusy || readonly}
            onClick={() => void lookup('hotel', selectedHotel.id)}
          >
            {lookupBusy === 'hotel' ? (
              <LoaderCircle size={15} className="spin" />
            ) : (
              <BedDouble size={15} />
            )}
            Tra lại giá & phòng
          </Button>
        </div>
      </div>
      {hotelLookup?.id === selectedHotel.id && (
        <div className="lookup-result">
          <Source source={hotelLookup.data.source} kind="hotel" />
          {hotelLookup.data.warning && <p className="muted">{hotelLookup.data.warning}</p>}
          {hotelLookup.data.hotel ? (
            <HotelDetail hotel={hotelLookup.data.hotel} />
          ) : (
            <p>Nhà cung cấp chưa trả thông tin phòng.</p>
          )}
        </div>
      )}
      {error && <Alert>{error}</Alert>}
    </div>
  )
}

function FlightDetail({ flight }: { flight: Flight }) {
  return (
    <div className="flight-detail">
      {[flight.outbound_leg, flight.return_leg].map((leg, index) => (
        <div key={index}>
          <strong>
            {index === 0 ? 'Chiều đi' : 'Chiều về'}
            <small>{shortDate(index === 0 ? flight.departure_date : flight.return_date)}</small>
          </strong>
          {leg?.segments.length ? (
            leg.segments.map((segment, segmentIndex) => (
              <p key={segmentIndex}>
                <span>
                  {segment.origin_airport} <ArrowRight size={12} aria-hidden="true" />{' '}
                  {segment.destination_airport}
                </span>
                <span>
                  {segment.departure_at.slice(11, 16)} — {segment.arrival_at.slice(11, 16)}
                </span>
                <small>
                  {segment.airline}
                  {segment.flight_number ? ` · ${segment.flight_number}` : ''}
                </small>
              </p>
            ))
          ) : (
            <p className="muted">Chưa có chi tiết chặng bay</p>
          )}
        </div>
      ))}
      {flight.price_note && <p className="small-note">{flight.price_note}</p>}
    </div>
  )
}
function HotelDetail({ hotel }: { hotel: Hotel }) {
  return (
    <div className="hotel-preview">
      <ProviderPhoto src={hotel.image_url} alt={`Ảnh ${hotel.name} từ nhà cung cấp`} />
      <div>
        <Source source={hotel.source} kind="hotel" />
        <h4>{hotel.name}</h4>
        <p>{hotel.area || hotel.destination}</p>
        {hotel.rating != null && (
          <p>
            <Star size={13} aria-hidden="true" /> {hotel.rating}/{hotel.rating_scale ?? 10}{' '}
            {hotel.stars ? `· ${hotel.stars} sao` : ''}
          </p>
        )}
        <strong>
          {money(hotel.nightly_price)}
          <small> / đêm</small>
        </strong>
        {hotel.amenities?.length > 0 && <p className="small-note">{hotel.amenities.join(' · ')}</p>}
        {hotel.room_type && <p className="small-note">{hotel.room_type}</p>}
      </div>
    </div>
  )
}

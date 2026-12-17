import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, PointerEvent } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronRight,
  Compass,
  Download,
  List,
  Map,
  MessageCircle,
  PanelLeftOpen,
  Plane,
  RefreshCw,
  Users,
  Wallet,
  X,
} from 'lucide-react'
import type { Planner } from '../lib/usePlanner'
import { money, shortDate } from '../lib/content'
import { hotelNights, previewBudget } from '../lib/budget'
import {
  panelWidths,
  desktopWorkspaceWidth,
  PANEL_GAP,
  PANEL_MIN,
  DETAILS_MIN,
} from '../lib/workspaceLayout'
import type { PanelRatios } from '../lib/workspaceLayout'
import { Assistant } from '../components/Assistant'
import { Itinerary } from '../components/Itinerary'
import { TravelOptions } from '../components/TravelOptions'
import { BudgetView } from '../components/BudgetView'
import { missingLabels } from '../components/Clarification'
import { Alert, Button, Dialog, EmptyState, IconButton } from '../components/ui'

const TripMap = lazy(() =>
  import('../components/TripMap').then((module) => ({ default: module.TripMap })),
)
type CenterTab = 'itinerary' | 'travel' | 'budget'
type MobileTab = 'assistant' | 'itinerary' | 'map'

export function Workspace({ planner }: { planner: Planner }) {
  const { result, previous, busy, stale } = planner
  const plan = result?.state.trip_plan
  const trip = result?.state.trip_request
  const [day, setDay] = useState(1)
  const [tab, setTab] = useState<CenterTab>('travel')
  const [mobileTab, setMobileTab] = useState<MobileTab>('itinerary')
  const [assistantVisible, setAssistantVisible] = useState(true)
  const [mapVisible, setMapVisible] = useState(true)
  const [assistantWidth, setAssistantWidth] = useState(
    () => panelWidths(desktopWorkspaceWidth(window.innerWidth)).assistant,
  )
  const [mapWidth, setMapWidth] = useState(
    () => panelWidths(desktopWorkspaceWidth(window.innerWidth)).map,
  )
  const [selectedPlace, setSelectedPlace] = useState<string | null>(null)
  const [flightId, setFlightId] = useState('')
  const [hotelIds, setHotelIds] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [approve, setApprove] = useState(false)
  const [notice, setNotice] = useState('')
  const centerScroll = useRef<HTMLDivElement>(null)
  const workspaceGrid = useRef<HTMLDivElement>(null)
  const customRatios = useRef<PanelRatios | null>(null)
  useEffect(() => {
    function fitPanels() {
      const widths = panelWidths(
        workspaceGrid.current?.clientWidth || desktopWorkspaceWidth(window.innerWidth),
        customRatios.current,
      )
      setAssistantWidth(widths.assistant)
      setMapWidth(widths.map)
    }
    function fitHeight() {
      const grid = workspaceGrid.current
      if (!grid) return
      const height = `${Math.max(420, window.innerHeight - grid.getBoundingClientRect().top - window.scrollY - 18)}px`
      if (grid.style.getPropertyValue('--workspace-height') !== height)
        grid.style.setProperty('--workspace-height', height)
    }
    const observer = new ResizeObserver(fitHeight)
    if (workspaceGrid.current?.parentElement) observer.observe(workspaceGrid.current.parentElement)
    window.addEventListener('resize', fitPanels)
    window.addEventListener('resize', fitHeight)
    fitPanels()
    fitHeight()
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', fitPanels)
      window.removeEventListener('resize', fitHeight)
    }
  }, [])
  useEffect(() => {
    if (centerScroll.current) {
      centerScroll.current.scrollTop = 0
      centerScroll.current.classList.remove('days-pinned')
    }
  }, [tab, day])
  useEffect(() => {
    if (plan) {
      setFlightId(plan.selected_flight_id)
      setHotelIds(hotelNights(plan).map((night) => night.hotelId))
      setDay((current) =>
        plan.itinerary.some((item) => item.day === current) ? current : plan.itinerary[0]?.day || 1,
      )
      setSelectedPlace(null)
    }
  }, [plan])
  useEffect(() => {
    if (result?.interrupt?.kind === 'clarification' || (!result && busy)) setMobileTab('assistant')
    else if (result?.state.trip_plan) setMobileTab('itinerary')
  }, [result?.thread_id, result?.interrupt?.kind, !!plan])
  useEffect(() => {
    if (mobileTab !== 'itinerary' || !selectedPlace) return
    const frame = requestAnimationFrame(() =>
      document.querySelector('.activity-card.is-selected')?.scrollIntoView({ block: 'nearest' }),
    )
    return () => cancelAnimationFrame(frame)
  }, [mobileTab, selectedPlace])
  const onMapSelect = useCallback(
    (name: string) => {
      if (name) setTab('itinerary')
      setSelectedPlace(name || null)
      if (!name) return
      const matchingDay = plan?.itinerary.find((item) =>
        item.activities.some((activity) => activity.place_name === name),
      )
      if (matchingDay)
        setDay((current) =>
          plan?.itinerary
            .find((item) => item.day === current)
            ?.activities.some((activity) => activity.place_name === name)
            ? current
            : matchingDay.day,
        )
    },
    [plan],
  )
  function onItineraryPlace(name: string) {
    setSelectedPlace(name)
    setMapVisible(true)
    setMobileTab('map')
  }
  function revise(instruction: string) {
    setDraft(instruction)
    setAssistantVisible(true)
    setMobileTab('assistant')
    setNotice('Yêu cầu đã được điền vào ô trò chuyện. Bạn có thể chỉnh lại trước khi gửi.')
  }
  const selectedFlight =
    (plan &&
      [plan.recommended_flight, ...plan.alternative_flights].find(
        (item) => item.id === flightId,
      )) ||
    plan?.recommended_flight
  const hotels = plan ? [plan.recommended_hotel, ...plan.alternative_hotels] : []
  const selectedHotels = hotelIds
    .map((id) => hotels.find((hotel) => hotel.id === id))
    .filter((item) => item !== undefined)
  const budget =
    plan && selectedFlight ? previewBudget(plan, selectedFlight, selectedHotels) : plan?.budget
  const pendingSelections =
    !!plan &&
    (flightId !== plan.selected_flight_id ||
      JSON.stringify(hotelIds) !== JSON.stringify(hotelNights(plan).map((night) => night.hotelId)))
  const canEdit = !busy && !stale && result?.interrupt?.kind === 'plan_review'
  // On desktop the map joins the grid only once there are places to plot.
  const mapDocked = mapVisible && !!plan
  const tabs: { id: CenterTab; label: string; icon: typeof List }[] = [
    { id: 'travel', label: 'Di chuyển & ở', icon: Plane },
    { id: 'itinerary', label: 'Lịch trình', icon: List },
    { id: 'budget', label: 'Ngân sách', icon: Wallet },
  ]
  function maximumPanelWidth(which: 'assistant' | 'map') {
    const width = workspaceGrid.current?.clientWidth || desktopWorkspaceWidth(window.innerWidth)
    const otherVisible = which === 'assistant' ? mapDocked : assistantVisible
    return Math.max(
      PANEL_MIN,
      width -
        DETAILS_MIN -
        PANEL_GAP * (otherVisible ? 2 : 1) -
        (otherVisible ? (which === 'assistant' ? mapWidth : assistantWidth) : 0),
    )
  }
  function updatePanel(next: number, which: 'assistant' | 'map') {
    const value = Math.round(Math.max(PANEL_MIN, Math.min(maximumPanelWidth(which), next)))
    const available = Math.max(
      1,
      (workspaceGrid.current?.clientWidth || desktopWorkspaceWidth(window.innerWidth)) -
        PANEL_GAP * 2,
    )
    customRatios.current = {
      assistant: (which === 'assistant' ? value : assistantWidth) / available,
      map: (which === 'map' ? value : mapWidth) / available,
    }
    if (which === 'assistant') setAssistantWidth(value)
    else setMapWidth(value)
  }
  function resize(event: PointerEvent<HTMLDivElement>, which: 'assistant' | 'map') {
    const node = event.currentTarget
    node.setPointerCapture(event.pointerId)
    const startX = event.clientX
    const initial = which === 'assistant' ? assistantWidth : mapWidth
    function move(moveEvent: globalThis.PointerEvent) {
      updatePanel(initial + (moveEvent.clientX - startX) * (which === 'assistant' ? 1 : -1), which)
    }
    function end() {
      node.removeEventListener('pointermove', move)
      node.removeEventListener('pointerup', end)
      node.removeEventListener('pointercancel', end)
    }
    node.addEventListener('pointermove', move)
    node.addEventListener('pointerup', end)
    node.addEventListener('pointercancel', end)
  }
  function exportPlan() {
    if (!result) return
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }),
    )
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `agentic-travel-${result.thread_id}.json`
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return (
    <main id="main-content" tabIndex={-1} className="workspace-page">
      <div className="workspace-breadcrumb">
        <button
          onClick={() => {
            window.location.hash = '/trips'
          }}
          disabled={busy}
        >
          <ArrowLeft size={14} aria-hidden="true" />
          Chuyến đi của tôi
        </button>
        <ChevronRight size={12} aria-hidden="true" />
        <span>{trip?.destination || 'Chuyến đi mới'}</span>
        <span className={`save-state ${busy ? 'is-busy' : ''}`}>
          <span className="save-dot" aria-hidden="true" />
          {busy
            ? 'Đang xử lý yêu cầu'
            : stale
              ? 'Bản lưu trên trình duyệt'
              : result?.status === 'completed'
                ? 'Đã duyệt kế hoạch'
                : result
                  ? 'Bản nháp đã lưu trên trình duyệt'
                  : 'Đang bắt đầu'}
        </span>
      </div>
      <div className="workspace-title">
        <div className="workspace-trip-summary">
          <h1>
            {trip?.destination || 'Chuyến đi mới'}
            {trip?.origin && <span className="trip-origin">từ {trip.origin}</span>}
          </h1>
          <div className="trip-facts">
            {trip?.departure_date && (
              <span>
                <CalendarDays size={14} aria-hidden="true" />
                {shortDate(trip.departure_date)} — {shortDate(trip.return_date, true)}
              </span>
            )}
            {trip?.travelers && (
              <span>
                <Users size={14} aria-hidden="true" />
                {trip.travelers} người
              </span>
            )}
            {trip?.duration_days && <span>{trip.duration_days} ngày</span>}
          </div>
        </div>
        <div className="workspace-actions">
          <IconButton label="Tải kế hoạch JSON" disabled={!result || busy} onClick={exportPlan}>
            <Download size={18} />
          </IconButton>
          {canEdit && (
            <Button onClick={() => setApprove(true)}>
              <Check size={16} aria-hidden="true" />
              Duyệt kế hoạch
            </Button>
          )}
          {result?.status === 'completed' && (
            <span className="confirmed-label">
              <Check size={17} />
              Đã duyệt
            </span>
          )}
        </div>
      </div>
      {(planner.error || planner.storageError) && (
        <Alert>
          <div className="workspace-error">
            <p>{planner.error || planner.storageError}</p>
            <div>
              {planner.canRetry && (
                <Button disabled={busy} onClick={() => void planner.retry()}>
                  <RefreshCw size={16} aria-hidden="true" /> Thử lại yêu cầu
                </Button>
              )}
              {(result || planner.events.some((event) => event.thread_id)) && (
                <Button variant="secondary" disabled={busy} onClick={() => void planner.recover()}>
                  Kiểm tra trạng thái
                </Button>
              )}
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  window.location.hash = '/'
                }}
              >
                Tạo chuyến mới
              </Button>
            </div>
          </div>
        </Alert>
      )}
      {notice && (
        <Alert kind="info">
          <div className="inline-notice">
            <p>{notice}</p>
            <IconButton label="Đóng thông báo" onClick={() => setNotice('')}>
              <X size={15} />
            </IconButton>
          </div>
        </Alert>
      )}
      <div className="mobile-workspace-tabs" role="tablist" aria-label="Các phần của chuyến đi">
        {(
          [
            { id: 'assistant', label: 'Trợ lý', icon: MessageCircle },
            { id: 'itinerary', label: 'Lịch trình', icon: List },
            { id: 'map', label: 'Bản đồ', icon: Map },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            role="tab"
            aria-selected={mobileTab === item.id}
            tabIndex={mobileTab === item.id ? 0 : -1}
            aria-controls={`mobile-panel-${item.id}`}
            id={`mobile-tab-${item.id}`}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
              event.preventDefault()
              const ids: MobileTab[] = ['assistant', 'itinerary', 'map']
              const next =
                ids[
                  (ids.indexOf(mobileTab) + (event.key === 'ArrowRight' ? 1 : -1) + ids.length) %
                    ids.length
                ]
              const target = document.getElementById(`mobile-tab-${next}`)
              target?.click()
              target?.focus()
            }}
            onClick={() => {
              setMobileTab(item.id)
              if (item.id === 'assistant') setAssistantVisible(true)
              if (item.id === 'map') setMapVisible(true)
            }}
          >
            <item.icon size={16} aria-hidden="true" />
            {item.label}
          </button>
        ))}
      </div>
      <div
        className={`workspace-grid ${!assistantVisible ? 'without-assistant' : ''} ${!mapDocked ? 'without-map' : ''}`}
        ref={workspaceGrid}
        style={
          {
            '--assistant-width': `${assistantWidth}px`,
            '--map-width': `${mapWidth}px`,
          } as CSSProperties
        }
      >
        <div
          id="mobile-panel-assistant"
          className={`workspace-assistant-slot ${mobileTab === 'assistant' ? 'mobile-active' : ''}`}
          hidden={!assistantVisible}
        >
          <Assistant
            planner={planner}
            selections={
              plan
                ? {
                    selected_flight_id: flightId || plan.selected_flight_id,
                    hotel_selection_ids: hotelIds,
                  }
                : undefined
            }
            draft={draft}
            onDraftChange={setDraft}
            onClose={() => {
              setAssistantVisible(false)
              setMobileTab('itinerary')
            }}
          />
        </div>
        {assistantVisible && (
          <div
            className="panel-resizer resizer-assistant"
            role="separator"
            aria-label="Chiều rộng khung trợ lý"
            aria-orientation="vertical"
            aria-valuemin={280}
            aria-valuemax={Math.round(maximumPanelWidth('assistant'))}
            aria-valuenow={assistantWidth}
            tabIndex={0}
            onPointerDown={(event) => resize(event, 'assistant')}
            onKeyDown={(event) => {
              if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                event.preventDefault()
                updatePanel(assistantWidth + (event.key === 'ArrowRight' ? 20 : -20), 'assistant')
              }
            }}
          />
        )}
        <section
          id="mobile-panel-itinerary"
          className={`itinerary-panel ${mobileTab === 'itinerary' ? 'mobile-active' : ''}`}
          aria-label="Kế hoạch chuyến đi"
        >
          <div className="center-panel-heading">
            {!assistantVisible && (
              <IconButton label="Mở trợ lý" onClick={() => setAssistantVisible(true)}>
                <PanelLeftOpen size={17} />
              </IconButton>
            )}
            <div className="center-tabs" role="tablist" aria-label="Chi tiết chuyến đi">
              {tabs.map((item) => (
                <button
                  role="tab"
                  aria-selected={tab === item.id}
                  tabIndex={tab === item.id ? 0 : -1}
                  aria-controls="center-content"
                  id={`center-tab-${item.id}`}
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  onKeyDown={(event) => {
                    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                      event.preventDefault()
                      const next =
                        tabs[
                          (tabs.findIndex((item) => item.id === tab) +
                            (event.key === 'ArrowRight' ? 1 : -1) +
                            tabs.length) %
                            tabs.length
                        ]
                      setTab(next.id)
                      document.getElementById(`center-tab-${next.id}`)?.focus()
                    }
                  }}
                >
                  <item.icon size={15} aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              ))}
            </div>
            {!mapVisible && plan && (
              <IconButton label="Mở bản đồ" onClick={() => setMapVisible(true)}>
                <Map size={17} />
              </IconButton>
            )}
          </div>
          <div
            className="center-scroll"
            ref={centerScroll}
            onScroll={({ currentTarget }) => {
              const intro = currentTarget.querySelector<HTMLElement>('.plan-introduction')
              currentTarget.classList.toggle(
                'days-pinned',
                !!intro && currentTarget.scrollTop >= intro.offsetHeight,
              )
            }}
            id="center-content"
            role="tabpanel"
            aria-labelledby={`center-tab-${tab}`}
          >
            {plan && budget ? (
              <>
                {tab === 'itinerary' && (
                  <>
                    <details className="plan-introduction">
                      <summary>
                        <Compass size={15} aria-hidden="true" />
                        <span>Về lịch trình này</span>
                        <ChevronDown size={14} aria-hidden="true" />
                      </summary>
                      <p>{plan.rationale}</p>
                    </details>
                    <Itinerary
                      plan={plan}
                      budget={budget}
                      previous={previous?.state.trip_plan}
                      day={day}
                      onDayChange={(value) => {
                        setDay(value)
                        setSelectedPlace(null)
                      }}
                      selectedPlace={selectedPlace}
                      onPlaceSelect={onItineraryPlace}
                      onRevise={revise}
                      readonly={!canEdit}
                      hotelsByNight={selectedHotels}
                      onChangeHotel={() => setTab('travel')}
                    />
                  </>
                )}
                {tab === 'travel' && (
                  <TravelOptions
                    travelers={trip?.travelers}
                    key={`${result!.thread_id}-${result!.observability.runs.length}`}
                    plan={plan}
                    threadId={result!.thread_id}
                    flightId={flightId || plan.selected_flight_id}
                    hotelIds={hotelIds}
                    onFlightChange={setFlightId}
                    onHotelChange={(index, id) =>
                      setHotelIds((values) =>
                        values.map((value, itemIndex) => (itemIndex === index ? id : value)),
                      )
                    }
                    readonly={!canEdit}
                  />
                )}
                {tab === 'budget' && (
                  <BudgetView budget={budget} plan={plan} pending={pendingSelections} />
                )}
                {plan.warnings.length > 0 && (
                  <details className="plan-warnings">
                    <summary>{plan.warnings.length} lưu ý về dữ liệu & giá</summary>
                    <ul>
                      {[...new Set(plan.warnings)].map((warning, index) => (
                        <li key={index}>{warning}</li>
                      ))}
                    </ul>
                  </details>
                )}
                {tab === 'travel' && (
                  <div className="travel-next">
                    <Button onClick={() => setTab('itinerary')}>
                      Xem lịch trình chi tiết <ArrowRight size={18} aria-hidden="true" />
                    </Button>
                  </div>
                )}
              </>
            ) : busy ? (
              <div className="planning-empty">
                <span className="planning-compass">
                  <Compass size={34} strokeWidth={1.2} />
                </span>
                <h2>
                  Để chuyến đi
                  <br />
                  <em>bắt đầu từ đây.</em>
                </h2>
                <p>Trợ lý đang xử lý yêu cầu. Các bước thực hiện sẽ hiện trong khung trò chuyện.</p>
                <div className="skeleton-lines" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            ) : result?.interrupt?.kind === 'clarification' ? (
              <div className="empty-state clarify-empty">
                <span className="empty-icon">
                  <Compass size={30} />
                </span>
                <h2>Thêm một chút thông tin</h2>
                <p>Trợ lý sẽ tìm chuyến bay và nơi ở ngay khi có đủ những điều sau:</p>
                <ul aria-label="Thông tin còn thiếu">
                  {missingLabels(result).map((label) => (
                    <li key={label}>{label}</li>
                  ))}
                </ul>
                <Button
                  onClick={() => {
                    setAssistantVisible(true)
                    setMobileTab('assistant')
                    requestAnimationFrame(() => document.getElementById('assistant-reply')?.focus())
                  }}
                >
                  Trả lời trợ lý
                </Button>
              </div>
            ) : (
              <EmptyState
                icon={<Compass size={30} />}
                title="Chưa có lịch trình"
                action={
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setAssistantVisible(true)
                      setMobileTab('assistant')
                    }}
                  >
                    Mở trợ lý
                  </Button>
                }
              >
                Xem thông tin từ trợ lý hoặc tạo một chuyến đi mới.
              </EmptyState>
            )}
          </div>
          {budget && (
            <div className="center-budget-bar">
              <div>
                <span>{pendingSelections ? 'Dự kiến theo lựa chọn mới' : 'Tổng dự kiến'}</span>
                <strong>{money(budget.estimated_total)}</strong>
              </div>
              <button className="text-link" onClick={() => setTab('budget')}>
                Chi tiết ngân sách <ChevronRight size={15} />
              </button>
              <small className="verification-help">
                <span>“Cần xác minh”</span> nghĩa là giá, địa chỉ hoặc giờ mở cửa chưa được xác
                nhận.
              </small>
            </div>
          )}
        </section>
        {mapDocked && (
          <div
            className="panel-resizer resizer-map"
            role="separator"
            aria-label="Chiều rộng bản đồ"
            aria-orientation="vertical"
            aria-valuemin={280}
            aria-valuemax={Math.round(maximumPanelWidth('map'))}
            aria-valuenow={mapWidth}
            tabIndex={0}
            onPointerDown={(event) => resize(event, 'map')}
            onKeyDown={(event) => {
              if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                event.preventDefault()
                updatePanel(mapWidth + (event.key === 'ArrowLeft' ? 20 : -20), 'map')
              }
            }}
          />
        )}
        <div
          id="mobile-panel-map"
          className={`workspace-map-slot ${mobileTab === 'map' ? 'mobile-active' : ''} ${plan ? '' : 'awaiting-plan'}`}
          hidden={!mapVisible}
        >
          <Suspense
            fallback={
              <div className="map-loading" role="status">
                Đang tải bản đồ…
              </div>
            }
          >
            <TripMap
              plan={plan}
              destination={trip?.destination || ''}
              day={day}
              selected={selectedPlace}
              onSelect={onMapSelect}
              onClose={() => {
                setMapVisible(false)
                setMobileTab('itinerary')
              }}
            />
          </Suspense>
        </div>
      </div>
      {approve && plan && budget && (
        <Dialog title="Duyệt kế hoạch của bạn" onClose={() => setApprove(false)}>
          <p className="dialog-description">
            Xác nhận lịch trình và các lựa chọn hiện tại. Thao tác này không đặt vé, đặt phòng hoặc
            thanh toán.
          </p>
          <div className="approval-review">
            <div>
              <span>Điểm đến</span>
              <strong>{trip?.destination}</strong>
            </div>
            <div>
              <span>Chuyến bay</span>
              <strong>{selectedFlight?.airline}</strong>
            </div>
            <div>
              <span>Lưu trú</span>
              <strong>
                {hotelIds.length} đêm · {new Set(hotelIds).size} khách sạn
              </strong>
            </div>
            <div>
              <span>Tổng dự kiến</span>
              <strong>{money(budget.estimated_total)}</strong>
            </div>
          </div>
          {budget.is_over_budget && (
            <Alert>Kế hoạch đang vượt ngân sách {money(Math.abs(budget.remaining_budget))}.</Alert>
          )}
          <div className="dialog-actions">
            <Button variant="ghost" onClick={() => setApprove(false)}>
              Xem lại
            </Button>
            <Button
              onClick={() => {
                setApprove(false)
                void planner.resume({
                  action: 'approve',
                  selected_flight_id: flightId,
                  hotel_selection_ids: hotelIds,
                })
              }}
            >
              <Check size={16} />
              Xác nhận kế hoạch
            </Button>
          </div>
        </Dialog>
      )}
    </main>
  )
}

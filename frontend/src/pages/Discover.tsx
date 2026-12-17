import { useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  ChevronDown,
  Compass,
  SlidersHorizontal,
  Sparkles,
  Users,
} from 'lucide-react'
import { destinations, futureDate, samplePrompt, suggestion } from '../lib/content'
import { Alert, Button, Dialog } from '../components/ui'
import { modelNames, type TripModel, type Capabilities } from '../lib/types'

export function Discover({
  demo = false,
  onStart,
  capabilities,
  connecting = false,
}: {
  onStart: (message: string, model?: TripModel) => void
  capabilities: Capabilities | null
  connecting?: boolean
  demo?: boolean
}) {
  const [prompt, setPrompt] = useState(demo ? 'Tôi muốn đi Đà Nẵng.' : '')
  const [preferences, setPreferences] = useState(false)
  const [travelers, setTravelers] = useState(2)
  const [origin, setOrigin] = useState('TP.HCM')
  const [departure, setDeparture] = useState(futureDate())
  const [returnDate, setReturnDate] = useState(futureDate(33))
  const [budget, setBudget] = useState('20000000')
  const [pace, setPace] = useState('Cân bằng')
  const [customized, setCustomized] = useState(false)
  const [error, setError] = useState('')
  const textarea = useRef<HTMLTextAreaElement>(null)
  const [sample] = useState(samplePrompt)
  const [choice, setChoice] = useState<TripModel>()
  const available = capabilities?.available_models
  const preferred = capabilities?.llm_model as TripModel | undefined
  const model =
    choice && available?.includes(choice)
      ? choice
      : preferred && available?.includes(preferred)
        ? preferred
        : available?.[0]
  const live = capabilities && capabilities.llm_mode !== 'mock'
  const unavailable = !!live && !model && !!available
  function submit(text = prompt) {
    if (connecting || unavailable) return
    if (text.trim().length < 3) {
      setError('Hãy viết điểm đến hoặc mô tả chuyến đi bạn muốn.')
      textarea.current?.focus()
      return
    }
    const extras = customized
      ? `\nThông tin bổ sung: khởi hành từ ${origin}, ngày đi ${departure}, ngày về ${returnDate}, ${travelers} người, ngân sách tổng ${budget} VND, nhịp độ ${pace}.`
      : ''
    onStart(text.trim() + extras, model)
  }
  function fill(destination: (typeof destinations)[number]) {
    setPrompt(suggestion(destination))
    setCustomized(false)
    setError('')
    textarea.current?.focus()
    document.getElementById('trip-input')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
  return (
    <main id="main-content" tabIndex={-1} className="discover-page">
      <section className="discover-hero" aria-labelledby="discover-title">
        <div className="hero-photo">
          <img
            src="/images/hero-hoi-an.webp"
            alt="Phố cổ Hội An bên dòng sông với những ngôi nhà vàng và đèn lồng"
            fetchPriority="high"
            width="1600"
            height="900"
            data-source="stand-in"
            data-subject="Hoi An, Vietnam"
          />
          <div className="hero-photo-label">
            <span>Hội An, Việt Nam</span>
          </div>
        </div>
        <div className="hero-copy" data-enter>
          <span className="eyebrow">
            <span className="tiny-line" /> CHUYẾN ĐI TIẾP THEO CỦA BẠN
          </span>
          <h1 id="discover-title">
            Một ý tưởng.
            <br />
            Cả một <em>hành trình.</em>
          </h1>
          <p>
            Kể nơi bạn muốn đến. Cùng trợ lý AI tìm chuyến bay, chọn chỗ ở và lên lịch trình theo
            cách của bạn.
          </p>
          <p className="hero-signature">
            <span className="tiny-line" aria-hidden="true" />
            <span>
              A personal project by{' '}
              <a
                href="https://www.linkedin.com/in/linh-nguyen-t-khanh-9a3913341/"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="Khánh Linh trên LinkedIn (mở tab mới)"
              >
                Khánh Linh
              </a>{' '}
              — built for someone who would always rather be somewhere new.
            </span>
          </p>
        </div>
        <form
          className="trip-composer"
          id="trip-input"
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          <div className="composer-heading">
            <label htmlFor="trip-prompt">
              <Sparkles size={17} aria-hidden="true" /> Bạn đang nghĩ về chuyến đi nào?
            </label>
            {live && available && (
              <div className="model-picker">
                <select
                  aria-label="Mô hình AI cho chuyến đi"
                  value={model ?? ''}
                  disabled={unavailable || connecting}
                  onChange={(event) => setChoice(event.target.value as TripModel)}
                >
                  {!model && <option value="">Chưa có mô hình</option>}
                  {Object.entries(modelNames).map(([id, label]) => {
                    const enabled = available.includes(id as TripModel)
                    return (
                      <option key={id} value={id} disabled={!enabled}>
                        {label}
                        {enabled ? '' : ' · Chưa cấu hình'}
                      </option>
                    )
                  })}
                </select>
                <ChevronDown size={15} aria-hidden="true" />
              </div>
            )}
          </div>
          <textarea
            id="trip-prompt"
            ref={textarea}
            value={prompt}
            onChange={(event) => {
              setPrompt(event.target.value)
              setError('')
            }}
            placeholder={sample}
            onKeyDown={(event) => {
              if (event.nativeEvent.isComposing || event.keyCode === 229) return
              const empty = !prompt.trim()
              if (event.key === 'Tab' && !event.shiftKey && empty) {
                // Accept the suggestion like an autocomplete; Tab again moves focus as usual.
                event.preventDefault()
                setPrompt(sample)
                setError('')
              } else if (event.key === 'Enter' && !event.shiftKey && !event.repeat) {
                event.preventDefault()
                if (empty) setPrompt(sample)
                submit(empty ? sample : prompt)
              }
            }}
            maxLength={3500}
            aria-invalid={!!error}
            aria-describedby={error ? 'prompt-error' : 'prompt-shortcut prompt-hint'}
            rows={3}
          />
          <p id="prompt-shortcut" className="composer-shortcut" hidden={!!prompt.trim()}>
            Lười gõ? Nhấn <kbd>Tab</kbd> để dùng câu gợi ý, hoặc <kbd>Enter</kbd> để gửi luôn.
          </p>
          {error && (
            <p id="prompt-error" className="field-error">
              {error}
            </p>
          )}
          <div className="composer-bottom">
            <div className="composer-preferences">
              <button type="button" onClick={() => setPreferences(true)}>
                <CalendarDays size={16} aria-hidden="true" />
                <span>
                  {customized
                    ? `${departure.slice(8)}/${departure.slice(5, 7)} — ${returnDate.slice(8)}/${returnDate.slice(5, 7)}`
                    : 'Ngày linh hoạt'}
                </span>
                <ChevronDown size={13} />
              </button>
              <span className="preference-divider" />
              <button type="button" onClick={() => setPreferences(true)}>
                <Users size={16} aria-hidden="true" />
                <span>{customized ? `${travelers} người` : 'Số người'}</span>
                <ChevronDown size={13} />
              </button>
              <button
                type="button"
                className="more-preferences"
                aria-label="Tùy chỉnh sở thích chuyến đi"
                onClick={() => setPreferences(true)}
              >
                <SlidersHorizontal size={16} />
              </button>
            </div>
            <Button type="submit" disabled={connecting || unavailable}>
              {connecting ? 'Đang kết nối trợ lý…' : 'Lập kế hoạch'}
              <ArrowRight size={18} aria-hidden="true" />
            </Button>
          </div>
        </form>
        <div className="hero-footnote" id="prompt-hint">
          <span>
            <Compass size={14} aria-hidden="true" />
            {model?.startsWith('gpt-') && capabilities?.openai_gateway === 'ModelAPI.vn'
              ? 'Yêu cầu được gửi qua ModelAPI.vn. Tránh nhập thông tin nhạy cảm.'
              : 'Bạn chọn điểm đến. Bạn quyết định hành trình.'}
          </span>
          {capabilities?.travel_data_mode === 'mock' && (
            <span className="demo-note">Đang dùng dữ liệu du lịch mô phỏng</span>
          )}
          {capabilities?.llm_mode === 'mock' && <span>AI mô phỏng · không gọi model</span>}
          {unavailable && <span role="alert">Chưa có mô hình AI nào được cấu hình.</span>}
        </div>
      </section>
      <section className="inspiration-section" aria-labelledby="inspiration-title">
        <div className="section-heading">
          <div>
            <span className="eyebrow">MỘT CHÚT CẢM HỨNG</span>
            <h2 id="inspiration-title">
              Đi đâu để thấy <em>điều mới?</em>
            </h2>
          </div>
          <p>
            Bắt đầu từ một điểm đến.
            <br />
            Phần còn lại, cùng lên kế hoạch.
          </p>
        </div>
        <div className="destination-grid">
          {destinations.map((destination, index) => (
            <button
              className="destination-card"
              key={destination.name}
              onClick={() => fill(destination)}
              aria-label={`Lên kế hoạch đi ${destination.name}`}
            >
              <div className="destination-photo">
                <img
                  src={destination.image}
                  alt={
                    destination.name === 'Đà Nẵng'
                      ? 'Cảnh quan ven biển Đà Nẵng'
                      : destination.name === 'Phú Quốc'
                        ? 'Bãi biển cát trắng và hàng dừa ở Phú Quốc'
                        : 'Đền Sensō-ji tại Tokyo vào buổi tối'
                  }
                  loading="lazy"
                  width="700"
                  height="520"
                  data-source="stand-in"
                />
                <span className="destination-number">0{index + 1}</span>
                <span className="destination-arrow">
                  <ArrowUpRight size={20} aria-hidden="true" />
                </span>
              </div>
              <div className="destination-caption">
                <div>
                  <h3>{destination.name}</h3>
                  <p>{destination.label}</p>
                </div>
                <span>{destination.country}</span>
              </div>
            </button>
          ))}
        </div>
      </section>
      <div className="planning-note">
        <Compass size={24} strokeWidth={1.2} aria-hidden="true" />
        <p>
          Một kế hoạch để bạn tự do điều chỉnh.
          <br />
          <span>
            Đổi nơi ở, chọn chuyến bay khác, hay dành thêm thời gian cho một nơi bạn thích.
          </span>
        </p>
      </div>
      <footer className="site-footer">
        <span>Agentic Travel · Một dự án cá nhân của Khánh Linh.</span>
        <a href="/photo-credits.html" target="_blank" rel="noreferrer">
          Ảnh từ Unsplash
        </a>
        <span>Giá tham khảo · Không thực hiện đặt chỗ</span>
      </footer>
      {preferences && (
        <Dialog title="Một vài điều về chuyến đi" onClose={() => setPreferences(false)}>
          <p className="dialog-description">Các thông tin này sẽ được gửi cùng yêu cầu của bạn.</p>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              if (returnDate < departure) {
                setError('Ngày về cần bằng hoặc sau ngày đi.')
                return
              }
              setCustomized(true)
              setPreferences(false)
              setError('')
            }}
          >
            <div className="form-grid">
              <label className="field field--full">
                Khởi hành từ
                <input
                  value={origin}
                  onChange={(event) => setOrigin(event.target.value)}
                  required
                  maxLength={80}
                />
              </label>
              <label className="field">
                Ngày đi
                <input
                  type="date"
                  min={futureDate(0)}
                  value={departure}
                  onChange={(event) => setDeparture(event.target.value)}
                  required
                />
              </label>
              <label className="field">
                Ngày về
                <input
                  type="date"
                  min={departure}
                  value={returnDate}
                  onChange={(event) => setReturnDate(event.target.value)}
                  required
                />
              </label>
              <label className="field">
                Số người
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={travelers}
                  onChange={(event) => setTravelers(Number(event.target.value))}
                  required
                />
              </label>
              <label className="field">
                Ngân sách tổng (VND)
                <input
                  type="number"
                  min={100000}
                  step={100000}
                  value={budget}
                  onChange={(event) => setBudget(event.target.value)}
                  required
                />
              </label>
              <label className="field field--full">
                Nhịp độ
                <select value={pace} onChange={(event) => setPace(event.target.value)}>
                  <option>Thư thả</option>
                  <option>Cân bằng</option>
                  <option>Nhiều trải nghiệm</option>
                </select>
              </label>
            </div>
            {error && <Alert>{error}</Alert>}
            <div className="dialog-actions">
              <Button variant="ghost" type="button" onClick={() => setPreferences(false)}>
                Để sau
              </Button>
              <Button type="submit">
                Lưu tùy chọn <ArrowRight size={16} />
              </Button>
            </div>
          </form>
        </Dialog>
      )}
    </main>
  )
}

import { useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { Chapter, Handbook } from '../components/Handbook'
import type { Capabilities } from '../lib/types'

const chapters = ['Kiến trúc', 'Swarm & MCP', 'Chỉnh kế hoạch', 'Dữ liệu & vận hành']
const agents = [
  [
    'Flight Agent',
    'Chuyến bay',
    'Tra vé đi và về. Lọc theo khung giờ, hãng và giới hạn giá, rồi ưu tiên chuyến bay thẳng và giá thấp.',
    'Google Flights qua SerpApi MCP',
  ],
  [
    'Hotel Agent',
    'Lưu trú',
    'Tìm nơi ở theo ngày nhận và trả phòng, số người, khu vực, hạng sao và giá mỗi đêm. Người dùng chọn khách sạn cho từng đêm.',
    'Google Hotels qua SerpApi MCP',
  ],
  [
    'Place Agent',
    'Địa điểm',
    'Tra riêng điểm tham quan và quán ăn. Khi nguồn có dữ liệu, mỗi điểm đi kèm địa chỉ, ảnh, đánh giá và liên kết bản đồ.',
    'Google Maps qua SerpApi MCP',
  ],
  [
    'Planner Agent',
    'Lịch trình',
    'Kết hợp yêu cầu, vé, chỗ ở và địa điểm để lập lịch từng ngày. Backend đối chiếu giờ bay, gắn thông tin đúng địa điểm và tính chi phí.',
    'Mô hình ngôn ngữ và hàm tính ngân sách bằng Python',
  ],
]
const examples = [
  {
    name: 'Đổi giờ bay',
    quote: 'Tôi muốn bay sau 14:00, giữ nguyên khách sạn.',
    run: [0, 3],
    note: 'Ở chuyến mẫu, giờ đi chuyển từ 11:10 sang 14:30. Vì giờ đến mới là 15:55, lịch bỏ bữa trưa tại Đà Nẵng ngày đầu. Tổng dự kiến đổi từ 9.156.000 ₫ thành 9.240.000 ₫.',
  },
  {
    name: 'Đổi lịch tham quan',
    quote: 'Ngày 2 đi nhẹ nhàng hơn, giữ nguyên chuyến bay và khách sạn.',
    run: [2, 3],
    note: 'Trợ lý tra lại địa điểm và chuyển yêu cầu cho Planner cùng lịch hiện có. Planner có thể sắp xếp lại các hoạt động liên quan. Hãy xem dấu thay đổi ở từng ngày trước khi duyệt.',
  },
  {
    name: 'Đổi điểm đến',
    quote: 'Đổi điểm đến sang Phú Quốc, giữ ngày đi và ngày về.',
    run: [0, 1, 2, 3],
    note: 'Đổi điểm đến ảnh hưởng cả đường bay, nơi ở và điểm tham quan. Các agent cần tra lại cả ba nguồn trước khi lập lịch.',
  },
  {
    name: 'Đổi ngân sách',
    quote: 'Tăng ngân sách lên 22 triệu đồng.',
    run: [3],
    note: 'Nếu lịch hiện tại nằm trong ngân sách và chỉ đổi hạn mức, hệ thống dùng lại các kết quả tra cứu. Nếu kế hoạch cũ đã vượt ngân sách, hệ thống có thể tìm lại vé và phòng.',
  },
]
function RevisionExample() {
  const [choice, setChoice] = useState(0)
  const example = examples[choice]
  return (
    <div className="doc-block">
      <h3>Phần nào cần chạy lại?</h3>
      <p>
        Khi bạn gửi yêu cầu sửa, bộ định tuyến đọc các thay đổi và các lựa chọn cần giữ. LangGraph
        đưa những phần cần tìm lại vào hàng đợi và luôn kết thúc bằng Planner. Chọn một tình huống
        để xem cách phân công.
      </p>
      <div className="doc-choices" role="group" aria-label="Ví dụ chỉnh kế hoạch">
        {examples.map((ex, i) => (
          <button key={ex.name} aria-pressed={choice === i} onClick={() => setChoice(i)}>
            {ex.name}
          </button>
        ))}
      </div>
      <div className="doc-example" aria-live="polite">
        <blockquote>“{example.quote}”</blockquote>
        <ol className="doc-rerun">
          {agents.map(([name], i) => (
            <li key={name} className={example.run.includes(i) ? 'rerun' : ''}>
              <strong>{name}</strong>
              <span>
                {example.run.includes(i)
                  ? i === 3
                    ? 'Cập nhật lịch và chi phí'
                    : 'Tra cứu lại'
                  : 'Dùng kết quả cũ'}
              </span>
            </li>
          ))}
        </ol>
        <p>{example.note}</p>
      </div>
      <p className="doc-footnote">
        Đây là minh họa quy tắc trong <code>constraint_patch.py</code>. Khi chạy thực tế, mở Hoạt
        động của trợ lý để xem các bước đã diễn ra.
      </p>
    </div>
  )
}

export function Documentation({
  capabilities: c,
  status,
}: {
  capabilities: Capabilities | null
  status: string
}) {
  const mode =
    c?.llm_mode === 'mock'
      ? 'Mô phỏng, không gọi LLM'
      : c?.llm_mode === 'unconfigured'
        ? 'Chưa cấu hình mô hình'
        : c?.llm_model
  return (
    <Handbook
      label="TÀI LIỆU KỸ THUẬT"
      title="Bên trong Agentic Travel"
      intro="Từ một tin nhắn tiếng Việt, hệ thống xác định yêu cầu, tìm dữ liệu du lịch và lập kế hoạch để bạn kiểm tra. Bạn quyết định khi nào cần chỉnh và khi nào có thể duyệt."
      action={{ href: '#/guide', label: 'Xem hướng dẫn' }}
      chapters={chapters}
    >
      <Chapter index={0} title={chapters[0]}>
        <div className="doc-block">
          <h3>Một chuyến đi, một luồng xử lý</h3>
          <ol className="doc-flow">
            {[
              ['React + TypeScript', 'Trò chuyện, lịch và bản đồ'],
              ['FastAPI', 'API và sự kiện tiến trình'],
              ['LangGraph', 'Trạng thái và phân công'],
              ['MCP + LLM', 'Tra cứu và lập lịch'],
            ].map(([name, detail], i) => (
              <li key={name}>
                <strong>{name}</strong>
                <span>{detail}</span>
                {i !== 3 && <ArrowRight size={17} aria-hidden="true" />}
              </li>
            ))}
          </ol>
          <p>
            Giao diện Vite gửi yêu cầu tới FastAPI. Mỗi chuyến có một <code>thread_id</code> để tiếp
            tục đúng cuộc trò chuyện. Máy chủ gửi sự kiện về trình duyệt qua Server-Sent Events
            (SSE). Bảng Hoạt động của trợ lý hiển thị tiến trình từ các sự kiện này.
          </p>
          <dl className="doc-facts">
            <dt>Hiểu yêu cầu</dt>
            <dd>
              GPT-6 Luna là lựa chọn mặc định. Bạn có thể chọn GPT-6.1 Terra hoặc Gemini 3.5 Flash
              Lite khi tạo chuyến. Trợ lý giữ lựa chọn này khi hỏi lại và chỉnh lịch. Pydantic kiểm
              tra kết quả có cấu trúc trước khi cập nhật yêu cầu chuyến đi.
            </dd>
            <dt>Hỏi lại khi thiếu</dt>
            <dd>
              Nếu thiếu điểm đi, điểm đến, ngày đi, ngày về hoặc thời lượng, số người hay ngân sách,
              LangGraph tạm dừng. Trợ lý gộp câu trả lời với thông tin đã biết và kiểm tra lại trước
              khi tra cứu.
            </dd>
            <dt>Chờ người duyệt</dt>
            <dd>
              Sau khi có lịch, hệ thống dừng lần nữa để bạn chọn vé, chọn nơi ở, yêu cầu sửa hoặc
              duyệt. Cơ chế này gọi là human-in-the-loop. Xác nhận chỉ lưu kế hoạch. Ứng dụng không
              đặt vé, đặt phòng hay thanh toán.
            </dd>
          </dl>
        </div>
      </Chapter>
      <Chapter index={1} title={chapters[1]}>
        <div className="doc-block">
          <h3>Các agent bàn giao công việc thế nào?</h3>
          <p>
            Swarm ở đây là cách tổ chức các agent chuyên trách trên một đồ thị LangGraph. Chúng dùng
            chung trạng thái <code>TravelState</code>. Mỗi agent ghi kết quả vào trạng thái rồi
            chuyển quyền xử lý cho agent kế tiếp trong hàng đợi. Các bước chạy tuần tự.
          </p>
          <p>
            MCP (Model Context Protocol) là giao thức để gọi công cụ bên ngoài. Một agent có thể gọi
            nhiều công cụ. Ví dụ, tìm điểm tham quan và tìm quán ăn là hai lượt tra cứu riêng khi
            dùng Google Maps.
          </p>
          <ol className="agent-list">
            {agents.map(([name, task, detail, provider]) => (
              <li key={name}>
                <div>
                  <strong>{name}</strong>
                  <span>{task}</span>
                </div>
                <div>
                  {detail}
                  <small>{provider}</small>
                </div>
              </li>
            ))}
          </ol>
          <p className="doc-footnote">
            Khi dùng chế độ demo, ứng dụng gọi máy chủ MCP mô phỏng tại máy. Nếu một nguồn trực
            tuyến gặp lỗi, kết quả dự phòng có nhãn riêng. Gợi ý từ MICHELIN Guide là dữ liệu tham
            khảo đã lưu.
          </p>
        </div>
      </Chapter>
      <Chapter index={2} title={chapters[2]}>
        <RevisionExample />
      </Chapter>
      <Chapter index={3} title={chapters[3]}>
        <div className="doc-block">
          <h3>Cấu hình phiên hiện tại</h3>
          {c ? (
            <dl className="runtime-info">
              <dt>Mô hình</dt>
              <dd>{mode}</dd>
              <dt>Nguồn du lịch</dt>
              <dd>{c.travel_data_mode === 'mock' ? 'Mô phỏng' : 'Trực tuyến, có dự phòng'}</dd>
              <dt>Lưu trạng thái</dt>
              <dd>{c.trip_persistence === 'postgres' ? 'PostgreSQL' : 'Bộ nhớ máy chủ (RAM)'}</dd>
            </dl>
          ) : (
            <p role="status">
              {status === 'offline'
                ? 'Không kết nối được máy chủ để đọc cấu hình.'
                : 'Đang đọc cấu hình từ máy chủ…'}
            </p>
          )}
          <dl className="doc-facts">
            <dt>Ngân sách</dt>
            <dd>
              Backend cộng vé cho cả nhóm, phòng theo đêm, ăn uống, hoạt động và di chuyển tại điểm
              đến, rồi tính 5% dự phòng. Giá hiển thị là ước tính. File Excel có trang riêng để ghi
              thực chi.
            </dd>
            <dt>Dữ liệu khách sạn</dt>
            <dd>
              Google Hotels được tra qua SerpApi MCP với giá VND. Điểm đánh giá dùng thang 5. Kết
              quả tìm kiếm hợp lệ được lưu tối đa 5 phút để giảm lượt gọi lặp; tiến trình ghi rõ khi
              dùng cache. Nút tra lại giá gọi đúng mã khách sạn và bỏ qua cache. Vé, khách sạn và
              địa điểm dùng chung quota SerpApi.
            </dd>
            <dt>Bản đồ</dt>
            <dd>
              Leaflet hiển thị bản đồ OpenStreetMap. Photon tìm tọa độ theo tên địa điểm. Nếu chưa
              xác định được vị trí, hãy dùng liên kết Google Maps ở hoạt động tương ứng.
            </dd>
            <dt>Lưu và khôi phục</dt>
            <dd>
              Trình duyệt giữ bản sao chuyến đi. Khi dùng RAM, máy chủ khởi động lại có thể khiến
              bản sao chỉ còn đọc được. PostgreSQL lưu hội thoại, trạng thái tạm dừng và lịch sử
              chạy qua các lần khởi động. Quyền truy cập gắn với trình duyệt.
            </dd>
            <dt>Quan sát và kiểm thử</dt>
            <dd>
              Nhật ký ghi thời gian, số lần gọi mô hình và công cụ. Token và phí ước tính phụ thuộc
              dữ liệu nhà cung cấp. Có thể bật Langfuse để theo dõi từng lượt chạy. Bộ đánh giá
              ngoại tuyến kiểm tra các tình huống lập lịch và chỉnh sửa.
            </dd>
          </dl>
          <a
            className="text-link doc-source"
            href="https://github.com/khanhlinh-jnf/agentic-travel-planner"
            target="_blank"
            rel="noopener noreferrer"
          >
            Mã nguồn trên GitHub ↗
          </a>
        </div>
      </Chapter>
    </Handbook>
  )
}

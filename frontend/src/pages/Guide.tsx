import { useState } from 'react'
import { ZoomIn } from 'lucide-react'
import { Handbook, Chapter } from '../components/Handbook'
import { Dialog } from '../components/ui'

const chapters = ['Bắt đầu trò chuyện', 'Xem đề xuất', 'Đổi giờ bay', 'Chốt kế hoạch']
const steps = [
  {
    part: 0,
    image: 'start',
    size: [960, 301],
    title: 'Bắt đầu với một điểm đến',
    body: 'Ở Khám phá, nhập “Tôi muốn đi Đà Nẵng.” rồi bấm Lập kế hoạch. Lần này, hãy thử để trống ngày đi và ngân sách.',
    hint: 'Trợ lý sẽ ghi nhận Đà Nẵng và hỏi những thông tin còn thiếu. Nếu đã có đủ thông tin, bạn có thể gửi tất cả ngay từ đầu.',
    alt: 'Ô nhập yêu cầu ở trang Khám phá với câu Tôi muốn đi Đà Nẵng.',
  },
  {
    part: 0,
    image: 'clarify',
    size: [1748, 1039],
    title: 'Trả lời cả 5 câu hỏi trong một tin nhắn',
    body: 'Chọn Trả lời trợ lý, rồi nhập nơi khởi hành, ngày đi và về, số người, ngân sách. Bạn cũng có thể thêm sở thích để trợ lý chọn địa điểm.',
    hint: '“Khởi hành từ TP.HCM, từ 2027-01-13 đến 2027-01-16, 2 người, ngân sách 20 triệu VND, thích biển và ẩm thực.”',
    alt: 'Trợ lý đã hiểu điểm đến và liệt kê 5 mục cần bổ sung trước khi tra cứu.',
  },
  {
    part: 1,
    image: 'search',
    size: [1246, 1013],
    title: 'Xem trợ lý đã tìm những gì',
    body: 'Mở Hoạt động của trợ lý bên dưới đoạn chat. Mỗi bước cho biết agent đang làm gì, công cụ MCP nào được gọi và thời gian thực hiện.',
    hint: 'Lượt đầu tìm cả vé, chỗ ở và địa điểm. Hãy nhớ giờ cất cánh của chuyến được chọn để so sánh sau khi đổi lịch.',
    alt: 'Nhật ký các lượt gọi MCP và danh sách chuyến bay ban đầu.',
  },
  {
    part: 1,
    image: 'hotel',
    size: [799, 731],
    title: 'Chọn chỗ ở cho từng đêm',
    body: 'Trong Di chuyển & ở, cuộn xuống phần lưu trú. Mở danh sách ở từng đêm để xem các lựa chọn. Giá dự kiến thay đổi khi bạn đổi phòng.',
    hint: 'Ở ví dụ này, giữ nguyên khách sạn cho cả ba đêm. Bạn có thể tra lại giá và phòng trước khi quyết định.',
    alt: 'Danh sách khách sạn theo đêm cùng thông tin nơi lưu trú đã chọn.',
  },
  {
    part: 1,
    image: 'itinerary',
    size: [831, 1013],
    title: 'Xem ngày thứ hai sẽ đi đâu, ăn gì',
    body: 'Mở Lịch trình, chọn Ngày 2. Bấm tên địa điểm để xem trên bản đồ. Nếu cần chỉ đường, mở Google Maps từ thẻ hoạt động.',
    hint: 'Muốn sửa riêng một hoạt động? Bấm biểu tượng bút chì bên cạnh hoạt động đó, mô tả thay đổi rồi gửi tin nhắn cho trợ lý.',
    alt: 'Lịch ngày 2 với khách sạn, bữa sáng, địa chỉ và chi phí dự kiến.',
  },
  {
    part: 2,
    image: 'edit',
    size: [1246, 1013],
    title: 'Nói rõ điều muốn đổi và điều muốn giữ',
    body: 'Bạn có việc vào buổi sáng. Quay lại Di chuyển & ở, nhập yêu cầu vào ô Điều chỉnh cùng trợ lý rồi bấm mũi tên gửi.',
    hint: '“Tôi muốn bay sau 14:00, giữ nguyên khách sạn.”',
    alt: 'Ô trò chuyện chứa yêu cầu đổi giờ bay và giữ khách sạn cạnh vé ban đầu.',
  },
  {
    part: 2,
    image: 'revision',
    size: [1246, 1013],
    title: 'Kiểm tra vì sao chỉ tìm lại chuyến bay',
    body: 'Mở lại Hoạt động của trợ lý. Hệ thống phân tích yêu cầu, tìm chuyến bay phù hợp rồi lập lại lịch và tính chi phí theo giờ đến mới.',
    hint: 'Chuyến mới khởi hành lúc 14:30. Nhật ký lần này không có bước tìm lại khách sạn hoặc địa điểm. Trợ lý dùng lại các kết quả đó.',
    alt: 'Nhật ký sửa kế hoạch với bước tìm chuyến bay và vé mới khởi hành lúc 14 giờ 30.',
  },
  {
    part: 3,
    image: 'budget',
    size: [831, 1013],
    title: 'Đối chiếu chi phí với 20 triệu đồng',
    body: 'Chọn Ngân sách để xem tổng dự kiến cho hai người. Mở bảng chi tiết để kiểm tra tiền vé, phòng, bữa ăn, hoạt động, đi lại và dự phòng.',
    hint: 'Giá trên thẻ hoạt động tính theo người. Tổng ngân sách tính cho cả nhóm.',
    alt: 'Tổng chi phí, số dư so với ngân sách và các khoản dự kiến.',
  },
  {
    part: 3,
    image: 'export',
    size: [1495, 1170],
    title: 'Mang lịch trình theo bằng Excel',
    body: 'Trong Lịch trình, bấm Xem dạng bảng. Lọc theo ngày, mở liên kết Google Maps hoặc chọn Tải Excel toàn chuyến để lưu file .xlsx.',
    hint: 'Nhập thực chi vào các ô vàng trong file. Trang Ngân sách tự cộng chi phí hoạt động của cả nhóm. Bộ lọc trên web không làm mất các ngày khác trong file.',
    alt: 'Bảng có bộ lọc, cột Google Maps và nút tải Excel toàn chuyến.',
  },
  {
    part: 3,
    image: 'approve',
    size: [670, 561],
    title: 'Duyệt khi đã hài lòng',
    body: 'Bấm Duyệt kế hoạch, kiểm tra lại chuyến bay, chỗ ở và chi phí. Nếu cần sửa, đóng hộp thoại để quay lại. Khi đã sẵn sàng, chọn Xác nhận kế hoạch.',
    hint: 'Sau khi duyệt, lịch chuyển sang chế độ xem. Thao tác này không giữ vé, đặt phòng hay thanh toán.',
    alt: 'Hộp thoại kiểm tra và xác nhận kế hoạch trước khi lưu.',
  },
  {
    part: 3,
    image: 'saved',
    size: [555, 745],
    title: 'Mở lại chuyến đi đã lưu',
    body: 'Vào Chuyến đi của tôi, tìm Đà Nẵng rồi chọn Xem kế hoạch. Bạn có thể xem lại lịch từng ngày và tải lại file Excel.',
    hint: 'Hãy dùng đúng trình duyệt đã tạo chuyến đi. Ứng dụng hiện chưa đồng bộ qua tài khoản cá nhân.',
    alt: 'Thẻ Đà Nẵng đã duyệt trong danh sách chuyến đi.',
  },
]

export function Guide() {
  const [zoom, setZoom] = useState<(typeof steps)[number] | null>(null)
  return (
    <Handbook
      label="HƯỚNG DẪN SỬ DỤNG"
      title="Bốn ngày ở Đà Nẵng"
      intro="Thử lên lịch cho hai người từ TP.HCM, đổi giờ bay rồi xuất lịch trình ra Excel. Bấm vào ảnh để xem rõ từng bước trong chuyến đi mô phỏng."
      chapters={chapters}
      action={{ label: 'Thử với câu mẫu', href: '#/demo' }}
    >
      {chapters.map((chapter, part) => (
        <Chapter index={part} key={chapter} title={chapter}>
          {steps.map(
            (step, i) =>
              step.part === part && (
                <article className="walk-step" key={step.image}>
                  <div>
                    <span className="step-count">
                      Bước {i + 1} ·{' '}
                      {part === 0
                        ? 'Khởi tạo'
                        : part === 1
                          ? 'Bản kế hoạch đầu tiên'
                          : part === 2
                            ? 'Chỉnh kế hoạch'
                            : 'Xem lại và lưu'}
                    </span>
                    <h3>{step.title}</h3>
                    <p>{step.body}</p>
                    {step.image === 'revision' && (
                      <table className="walk-compare">
                        <caption className="sr-only">
                          So sánh hai lượt lập kế hoạch mô phỏng
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Thay đổi</th>
                            <th scope="col">Ban đầu</th>
                            <th scope="col">Sau khi sửa</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <th scope="row">Giờ bay</th>
                            <td>11:10</td>
                            <td>14:30</td>
                          </tr>
                          <tr>
                            <th scope="row">Lượt gọi MCP</th>
                            <td>3</td>
                            <td>1</td>
                          </tr>
                          <tr>
                            <th scope="row">Cả chuyến</th>
                            <td>9.156.000 ₫</td>
                            <td>9.240.000 ₫</td>
                          </tr>
                        </tbody>
                      </table>
                    )}
                    <p className="step-note">
                      <b>
                        {step.image === 'edit' || step.image === 'clarify'
                          ? 'Tin nhắn mẫu'
                          : step.image === 'revision'
                            ? 'Kết quả'
                            : 'Lưu ý'}
                      </b>{' '}
                      {step.hint}
                    </p>
                  </div>
                  <button
                    className="walk-image"
                    aria-label={'Phóng to ảnh bước ' + (i + 1)}
                    onClick={() => setZoom(step)}
                  >
                    <img
                      src={'/guide/' + step.image + '.jpg'}
                      width={step.size[0]}
                      height={step.size[1]}
                      alt={step.alt}
                      loading={i < 2 ? 'eager' : 'lazy'}
                    />
                    <span>
                      <ZoomIn size={18} aria-hidden="true" />
                    </span>
                  </button>
                </article>
              ),
          )}
        </Chapter>
      ))}
      {zoom && (
        <Dialog title={zoom.title} onClose={() => setZoom(null)} wide>
          <div className="walk-zoom" role="region" aria-label="Ảnh hướng dẫn phóng to" tabIndex={0}>
            <img src={'/guide/' + zoom.image + '.jpg'} alt={zoom.alt} />
          </div>
        </Dialog>
      )}
    </Handbook>
  )
}

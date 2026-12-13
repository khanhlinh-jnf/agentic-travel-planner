import { BusFront, CircleDollarSign, Coffee, Hotel, Plane, ShieldCheck, Ticket } from 'lucide-react'
import type { Budget, Plan } from '../lib/types'
import { money } from '../lib/content'

export function BudgetView({
  budget,
  plan,
  pending,
}: {
  budget: Budget
  plan: Plan
  pending: boolean
}) {
  const categories = [
    { key: 'flight' as const, label: 'Chuyến bay', icon: Plane },
    { key: 'hotel' as const, label: 'Lưu trú', icon: Hotel },
    { key: 'activities' as const, label: 'Trải nghiệm', icon: Ticket },
    { key: 'food' as const, label: 'Ăn uống', icon: Coffee },
    { key: 'local_transport' as const, label: 'Di chuyển', icon: BusFront },
    {
      key: 'buffer' as const,
      label: `Dự phòng (${Math.round(budget.buffer_rate * 100)}%)`,
      icon: ShieldCheck,
    },
  ]
  return (
    <div className="budget-view">
      <div className="budget-total">
        <span className="eyebrow">NGÂN SÁCH DỰ KIẾN</span>
        <h3>{money(budget.estimated_total)}</h3>
        <p>Cho toàn bộ chuyến đi{pending ? ' · Bản xem trước lựa chọn' : ''}</p>
        <div
          className="budget-progress"
          role="meter"
          aria-label="Tỷ lệ sử dụng ngân sách"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.min(
            100,
            Math.round((budget.estimated_total / budget.total_budget) * 100),
          )}
        >
          <span
            style={{
              width: `${Math.min(100, (budget.estimated_total / budget.total_budget) * 100)}%`,
            }}
          />
        </div>
        <div className="budget-limit">
          <span>Ngân sách {money(budget.total_budget)}</span>
          <strong className={budget.is_over_budget ? 'over-budget' : ''}>
            {budget.is_over_budget ? 'Vượt' : 'Còn'} {money(Math.abs(budget.remaining_budget))}
          </strong>
        </div>
      </div>
      <div className="budget-categories">
        {categories.map(({ key, label, icon: Icon }) => (
          <div className="budget-category" key={key}>
            <span>
              <Icon size={17} aria-hidden="true" />
              {label}
            </span>
            <strong>{money(budget[key])}</strong>
          </div>
        ))}
      </div>
      <div className="estimate-note">
        <CircleDollarSign size={18} aria-hidden="true" />
        <p>
          Đây là dự trù từ dữ liệu trong kế hoạch. Giá vé, phòng và chi phí địa phương cần kiểm tra
          lại trước khi đặt.
        </p>
      </div>
      <details className="line-items">
        <summary>Xem các khoản trong kế hoạch gốc</summary>
        <div className="table-scroll">
          <table>
            <caption className="sr-only">Chi tiết chi phí từ backend</caption>
            <thead>
              <tr>
                <th scope="col">Khoản chi</th>
                <th scope="col">Số lượng</th>
                <th scope="col">Thành tiền</th>
              </tr>
            </thead>
            <tbody>
              {plan.budget.line_items.map((item, index) => (
                <tr key={index}>
                  <td>
                    {item.label}
                    {item.note && <small>{item.note}</small>}
                  </td>
                  <td>{item.quantity}</td>
                  <td>{money(item.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {pending && <p className="muted">Bảng gốc sẽ cập nhật sau khi bạn duyệt lựa chọn.</p>}
      </details>
    </div>
  )
}

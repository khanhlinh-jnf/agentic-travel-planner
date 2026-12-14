import ExcelJS from 'exceljs'
import type { TrackerDays } from './tracker'
import type { Budget } from './types'

const green = 'FF305B47'
const currency = '#,##0" ₫";[Red](#,##0" ₫");"–"'
function styleSheet(sheet: ExcelJS.Worksheet, widths: number[]) {
  sheet.views = [{ state: 'frozen', ySplit: 1, xSplit: 1 }]
  sheet.columns = widths.map((width) => ({ width }))
  const head = sheet.getRow(1)
  head.height = 32
  head.eachCell((cell) => {
    cell.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: green } }
    cell.font = { bold: true, color: { argb: 'FFFFFFFF' } }
    cell.alignment = { vertical: 'middle', indent: 1 }
  })
}
function link(cell: ExcelJS.Cell, url: string | undefined, text: string) {
  if (!url) return
  cell.value = { text, hyperlink: url }
  cell.font = { color: { argb: green }, underline: true, bold: true }
}
export async function exportTracker(days: TrackerDays, budget: Budget) {
  const book = new ExcelJS.Workbook()
  book.creator = 'Agentic Travel'
  book.calcProperties.fullCalcOnLoad = true
  const sheet = book.addWorksheet('Lịch trình')
  sheet.addRow([
    'Ngày',
    'Buổi',
    'Hoạt động & món ăn',
    'Địa điểm',
    'Google Maps',
    'Dự kiến/người',
    'Thực chi cả nhóm',
    'Trạng thái',
    'Ghi chú cá nhân',
    'Địa chỉ',
    'Chi tiết',
    'Khách sạn',
    'Bản đồ khách sạn',
    'Nguồn địa điểm',
  ])
  styleSheet(sheet, [16, 16, 41, 31, 19, 21, 23, 20, 32, 43, 56, 32, 24, 23])
  for (const day of days) {
    for (const item of day.rows) {
      const row = sheet.addRow([
        new Date(day.date + 'T00:00:00Z'),
        item.period,
        item.title,
        item.name,
        null,
        item.estimate,
        null,
        'Chưa đi',
        null,
        item.address,
        item.description,
        day.hotel.name + (day.hotel.source === 'mock' ? ' (mô phỏng)' : ''),
        null,
        item.source === 'mock' ? 'Mô phỏng' : item.source === 'serpapi' ? 'Google · SerpApi' : null,
      ])
      row.height = Math.max(
        58,
        16 *
          Math.ceil(
            Math.max(
              item.description.length / 46,
              item.title.length / 32,
              (item.name?.length || 0) / 24,
            ),
          ) +
          12,
      )
      row.getCell(1).numFmt = 'dd/mm/yyyy'
      row.getCell(6).numFmt = currency
      row.getCell(7).numFmt = currency
      row.getCell(7).dataValidation = {
        type: 'whole',
        operator: 'greaterThanOrEqual',
        formulae: [0],
        allowBlank: true,
        showErrorMessage: true,
        error: 'Nhập số tiền bằng VND.',
      }
      row.getCell(8).dataValidation = {
        type: 'list',
        formulae: ['"Chưa đi,Đã đi,Bỏ qua"'],
        showErrorMessage: true,
      }
      link(row.getCell(5), item.map, 'Mở bản đồ')
      link(row.getCell(13), day.hotelMap, 'Mở khách sạn')
      if (item.guide?.startsWith('https://guide.michelin.com/'))
        link(row.getCell(14), item.guide, 'MICHELIN Guide')
      for (let i = 1; i <= 14; i++) {
        const cell = row.getCell(i)
        cell.alignment = { vertical: 'middle', wrapText: true, indent: 1 }
        const color = [7, 8, 9].includes(i) ? 'FFFFF3D9' : day.day % 2 ? 'FFE9F0E7' : 'FFFCFDF9'
        cell.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: color } }
      }
    }
  }
  sheet.autoFilter = 'A1:N' + sheet.rowCount
  const costs = book.addWorksheet('Ngân sách')
  costs.addRow(['Khoản chi cả nhóm', 'Dự kiến', 'Thực chi', 'Ghi chú'])
  styleSheet(costs, [34, 22, 22, 68])
  costs.addRow([
    'Ăn uống và hoạt động',
    budget.food + budget.activities,
    { formula: "SUM('Lịch trình'!G:G)", result: 0 },
    'Tự cộng từ cột Thực chi cả nhóm trong Lịch trình.',
  ])
  costs.addRow(['Vé máy bay', budget.flight, null, 'Nhập tổng tiền vé thực tế của cả nhóm.'])
  costs.addRow([
    'Lưu trú',
    budget.hotel,
    null,
    'Tổng chi phí các đêm, không tính lại vào từng hoạt động.',
  ])
  costs.addRow(['Di chuyển tại điểm đến', budget.local_transport])
  costs.addRow(['Dự phòng và chi khác', budget.buffer])
  costs.addRow([
    'Tổng cộng',
    { formula: 'SUM(B2:B6)', result: budget.estimated_total },
    { formula: 'SUM(C2:C6)', result: 0 },
  ])
  costs.addRow(['Ngân sách ban đầu', budget.total_budget])
  costs.addRow([
    'Còn lại',
    { formula: 'B8-B7', result: budget.remaining_budget },
    { formula: 'B8-C7', result: budget.total_budget },
    'Ô vàng dùng để nhập liệu. Giá dự kiến chỉ để tham khảo.',
  ])
  for (let i = 2; i <= 9; i++) {
    const row = costs.getRow(i)
    row.height = 34
    row.alignment = { vertical: 'middle', wrapText: true, indent: 1 }
    row.getCell(2).numFmt = currency
    row.getCell(3).numFmt = currency
    if (i >= 3 && i <= 6)
      row.getCell(3).fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFFFF3D9' } }
    if (i === 7 || i === 9) row.font = { bold: true, color: { argb: green } }
  }
  const data = await book.xlsx.writeBuffer()
  const url = URL.createObjectURL(
    new Blob([data], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }),
  )
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'Travel-Tracker-' + days[0].date + '.xlsx'
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

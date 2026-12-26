import { useMemo, useState } from 'react'
import { fmt, getAvailableMonths, getDaysForMonth, getLastNDays, SITE_LABELS } from '../utils/dataUtils'
import RatioToggle from './RatioToggle'

export default function OverviewCards({ data, showRatio, setShowRatio }) {
  const [period, setPeriod] = useState('recent')
  const months = useMemo(() => getAvailableMonths(data).reverse(), [data])
  const rows = useMemo(() => {
    if (period === 'recent') return getLastNDays(data)
    const [year, month] = period.split('-').map(Number)
    return getDaysForMonth(data, year, month).reverse()
  }, [data, period])

  return (
    <section aria-labelledby="daily-heading" className="overflow-hidden rounded-xl border border-gray-700 bg-gray-800">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-gray-700 px-4 py-3">
        <h2 id="daily-heading" className="font-semibold">일별 발전량</h2>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <select
            aria-label="일별 발전량 조회 기간"
            value={period}
            onChange={event => setPeriod(event.target.value)}
            className="min-h-9 rounded-md border border-gray-600 bg-gray-800 px-2 text-sm text-gray-100"
          >
            <option value="recent">최근 10일</option>
            {months.map(month => {
              const [year, number] = month.split('-')
              return <option key={month} value={month}>{year}년 {Number(number)}월</option>
            })}
          </select>
          <RatioToggle showRatio={showRatio} setShowRatio={setShowRatio} />
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs tabular-nums sm:text-sm">
          <thead className="border-b border-gray-700 text-gray-300">
            <tr>
              <th scope="col" className="px-2 py-3 text-left sm:px-4">날짜</th>
              <th scope="col" className="px-2 py-3 text-right sm:px-4">
                {SITE_LABELS.site_8023} <span className="block font-normal text-gray-400 sm:inline">(kWh)</span>
              </th>
              <th scope="col" className="px-2 py-3 text-right sm:px-4">
                {SITE_LABELS.site_8024} <span className="block font-normal text-gray-400 sm:inline">(kWh)</span>
              </th>
              {showRatio && <th scope="col" className="px-2 py-3 text-right sm:px-4" title="호란발전소 ÷ 소미발전소">비율</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-700/60">
            {rows.map(row => (
              <tr key={row.date}>
                <td className="whitespace-nowrap px-2 py-2.5 text-gray-300 sm:px-4">{row.month}월 {row.day}일</td>
                <td className="px-2 py-2.5 text-right text-blue-300 sm:px-4">{fmt(row.site_8023, 1)}</td>
                <td className="px-2 py-2.5 text-right text-orange-300 sm:px-4">{fmt(row.site_8024, 1)}</td>
                {showRatio && (
                  <td className="px-2 py-2.5 text-right text-gray-300 sm:px-4">
                    {row.ratio !== null ? `${fmt(row.ratio * 100, 1)}%` : '–'}
                  </td>
                )}
              </tr>
            ))}
            {!rows.length && (
              <tr><td colSpan={showRatio ? 4 : 3} className="p-4 text-center text-gray-400">표시할 발전량이 없습니다.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}

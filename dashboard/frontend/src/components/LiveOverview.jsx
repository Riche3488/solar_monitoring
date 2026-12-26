import { useEffect, useState } from 'react'
import { initializeApp } from 'firebase/app'
import { doc, getFirestore, onSnapshot } from 'firebase/firestore'
import { SITE_LABELS } from '../utils/dataUtils'

const firestore = getFirestore(initializeApp({
  apiKey: 'AIzaSyC2SaDsWOalqBZFlngQ_lvVYrv7fMqg2Eo',
  appId: '1:526900820758:web:c901a4d8271bf66037ae37',
  projectId: 'solar-monitoring-eb12a',
}))
const interval = 20 * 60 * 1000
const dateFormat = new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', timeZone: 'Asia/Seoul' })
const timeFormat = new Intl.DateTimeFormat('ko-KR', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' })
const numberFormat = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 })

function kstDate(timestamp) {
  return new Date(timestamp + 9 * 60 * 60 * 1000).toISOString().slice(0, 10)
}

function collectionStatus(reading, connection, now) {
  const sunrise = reading?.sunriseAt?.toMillis()
  const sunset = reading?.sunsetAt?.toMillis()
  const nextSunrise = reading?.nextSunriseAt?.toMillis()
  const collected = reading?.collectedAt?.toMillis()

  if (now >= sunset && now < nextSunrise) return '일몰 후 수집 중지'
  if (now < sunrise) return '일출 전 · 수집 대기'
  if (connection === 'error') return '연결 오류'
  if (connection === undefined) return '연결 중'

  const dayStart = now >= nextSunrise ? nextSunrise : sunrise
  if (!collected || collected < dayStart) {
    return now - dayStart >= interval * 2 ? '첫 수집 지연' : '첫 수집 대기'
  }
  if (now - collected >= interval * 2) return '수집 지연'
  return '최근 수집'
}

function Metric({ label, value, unit, timestamp, now, source }) {
  const time = timestamp?.toDate()
  return (
    <div>
      <dt className="text-sm text-gray-300">{label}</dt>
      <dd className="mt-1 whitespace-nowrap text-2xl font-semibold tabular-nums sm:text-3xl">
        {Number.isFinite(value) ? numberFormat.format(value) : '–'}{' '}
        <span className="text-xs font-medium text-gray-400 sm:text-sm">{unit}</span>
      </dd>
      {(time || source) && (
        <dd className="mt-1 text-xs text-gray-400">
          {time ? (
            <time dateTime={time.toISOString()}>
              {kstDate(time.getTime()) !== kstDate(now) && `${dateFormat.format(time)} `}
              {timeFormat.format(time)}
            </time>
          ) : source}
        </dd>
      )}
    </div>
  )
}

export default function LiveOverview({ data }) {
  const [sites, setSites] = useState({})
  const [now, setNow] = useState(Date.now)
  const today = kstDate(now)

  useEffect(() => {
    const refreshClock = window.setInterval(() => setNow(Date.now()), 30000)
    const unsubscribe = Object.keys(SITE_LABELS).map(site => onSnapshot(
      doc(firestore, 'live_generation', site),
      snapshot => setSites(previous => ({
        ...previous, [site]: { reading: snapshot.data(), connection: 'ready' },
      })),
      () => setSites(previous => ({
        ...previous, [site]: { ...previous[site], connection: 'error' },
      })),
    ))

    return () => {
      window.clearInterval(refreshClock)
      unsubscribe.forEach(stop => stop())
    }
  }, [])

  return (
    <section className="mb-6" aria-labelledby="today-heading">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="today-heading" className="text-lg font-semibold">오늘 발전 현황</h2>
        <p className="text-xs text-gray-400">
          <time dateTime={today}>{dateFormat.format(now)}</time> · 한국 시간 · 20분 간격
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {Object.entries(SITE_LABELS).map(([site, name]) => {
          const { reading, connection } = sites[site] ?? {}
          const status = collectionStatus(reading, connection, now)
          const energyAt = reading?.energyCollectedAt
          const liveEnergy = energyAt && kstDate(energyAt.toMillis()) === today
            ? reading.todayEnergyKwh
            : null
          const excelEnergy = data.find(row => row.site_id === site && row.date === today)?.generation_kwh
          // Excel can contain a mid-day total or a later total after live collection ends.
          const showExcel = Number.isFinite(excelEnergy)
            && (!Number.isFinite(liveEnergy) || (status === '일몰 후 수집 중지' && excelEnergy >= liveEnergy))

          return (
            <article key={site} className="rounded-xl border border-gray-700 bg-gray-800 p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">{name}</h3>
                <p role="status" className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                  status === '최근 수집'
                    ? 'bg-emerald-950 text-emerald-300'
                    : 'bg-gray-700 text-gray-200'
                }`}>{status}</p>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-gray-700 pt-4">
                <Metric
                  label="오늘 누적 발전량"
                  value={showExcel ? excelEnergy : liveEnergy}
                  unit="kWh"
                  timestamp={showExcel || !Number.isFinite(liveEnergy) ? null : energyAt}
                  source={showExcel ? '엑셀 집계' : undefined}
                  now={now}
                />
                <Metric
                  label={reading?.collectedAt && status !== '최근 수집' ? '마지막 출력' : '현재 출력'}
                  value={reading?.powerKw}
                  unit="kW"
                  timestamp={reading?.collectedAt}
                  now={now}
                />
              </dl>
              {reading?.inverters?.length > 0 && (
                <details className="mt-4 border-t border-gray-700 pt-3 text-xs text-gray-300">
                  <summary className="w-fit cursor-pointer">인버터 상세</summary>
                  <ul className="mt-2 space-y-1">
                    {reading.inverters.map(inverter => (
                      <li key={inverter.name}>
                        {inverter.name} · {numberFormat.format(inverter.powerKw)} kW · {inverter.state}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </article>
          )
        })}
      </div>
    </section>
  )
}

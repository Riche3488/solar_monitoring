import { useEffect, useState } from 'react'
import { initializeApp } from 'firebase/app'
import { doc, getFirestore, onSnapshot } from 'firebase/firestore'
import { SITE_LABELS } from '../utils/dataUtils'

const firestore = getFirestore(initializeApp({
  apiKey: 'AIzaSyC2SaDsWOalqBZFlngQ_lvVYrv7fMqg2Eo',
  appId: '1:526900820758:web:c901a4d8271bf66037ae37',
  projectId: 'solar-monitoring-eb12a',
}))
const sites = Object.entries(SITE_LABELS)
const interval = 20 * 60 * 1000
const dateFormat = new Intl.DateTimeFormat('ko-KR', {
  month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Seoul',
})
const powerFormat = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 })

function readingStatus(reading, error, now) {
  if (reading) {
    const sunset = reading.sunsetAt.toMillis()
    const nextSunrise = reading.nextSunriseAt.toMillis()
    if (now >= sunset && now < nextSunrise) return '일몰 후 수집 중지'
    if (now >= nextSunrise && now - nextSunrise <= interval) return '오늘 첫 수집 대기'
    if (error || now - reading.collectedAt.toMillis() >= interval * 2) return '갱신 지연'
    return '최근 수집'
  }
  return error ? '현재 출력 연결 오류' : '첫 수집 대기'
}

export default function LiveOverview() {
  const [readings, setReadings] = useState({})
  const [errors, setErrors] = useState({})
  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    const refreshClock = window.setInterval(() => setNow(Date.now()), 30000)
    const unsubscribe = sites.map(([site]) => onSnapshot(
      doc(firestore, 'live_generation', site),
      snapshot => setReadings(previous => ({ ...previous, [site]: snapshot.data() })),
      () => setErrors(previous => ({ ...previous, [site]: true })),
    ))

    return () => {
      window.clearInterval(refreshClock)
      unsubscribe.forEach(stop => stop())
    }
  }, [])

  return (
    <section className="mb-6" aria-labelledby="live-output-heading">
      <div className="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="live-output-heading" className="text-lg font-semibold">현재 출력</h2>
        <p className="text-xs text-gray-400">일출~일몰 · 20분 간격</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {sites.map(([site, name]) => {
          const reading = readings[site]
          const status = readingStatus(reading, errors[site], now)
          return (
            <article key={site} className="rounded-xl border border-gray-700 bg-gray-800 p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-sm font-semibold">{name}</h3>
                <p className="text-xs text-gray-400" role="status">{status}</p>
              </div>
              {reading && (
                <>
                  <p className="mt-3 text-3xl font-semibold tabular-nums">
                    {powerFormat.format(reading.powerKw)} <span className="text-base text-gray-400">kW</span>
                  </p>
                  <p className="mt-2 text-xs text-gray-400">
                    수집 <time dateTime={reading.collectedAt.toDate().toISOString()}>
                      {dateFormat.format(reading.collectedAt.toDate())} KST
                    </time>
                  </p>
                  <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-gray-700 pt-3 text-xs text-gray-300">
                    {reading.inverters.map(inverter => (
                      <li key={inverter.name}>
                        {inverter.name} · {powerFormat.format(inverter.powerKw)} kW · {inverter.state}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </article>
          )
        })}
      </div>
    </section>
  )
}

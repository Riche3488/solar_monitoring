import { useState } from 'react'
import { useData } from './hooks/useData'
import OverviewCards from './components/OverviewCards'
import MonthlyTrend from './components/MonthlyTrend'
import AnnualAnalysis from './components/AnnualAnalysis'
import LiveOverview from './components/LiveOverview'

const TABS = [
  { id: 'overview', label: '개요' },
  { id: 'monthly', label: '월별 추이' },
  { id: 'annual', label: '연간 분석' },
]

export default function App() {
  const [activeTab, setActiveTab] = useState('overview')
  const [showRatio, setShowRatio] = useState(false)
  const { data, loading, error } = useData()
  const ratioOptions = { showRatio, setShowRatio }

  return (
    <div className="min-h-screen bg-gray-900 text-gray-100">
      <header className="bg-gray-800 border-b border-gray-700 px-4 sm:px-6 py-3 sm:py-4">
        <div className="max-w-7xl mx-auto">
          <h1 className="text-lg sm:text-xl font-bold text-white">태양광 발전 모니터링</h1>
        </div>
      </header>

      <nav aria-label="발전 통계" className="bg-gray-800 border-b border-gray-700 px-2 sm:px-6">
        <div className="max-w-7xl mx-auto flex overflow-x-auto scrollbar-hide">
          {TABS.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              aria-current={activeTab === tab.id ? 'page' : undefined}
              className={`flex-1 sm:flex-none px-3 sm:px-4 py-3 text-xs sm:text-sm font-medium whitespace-nowrap transition-colors border-b-2 ${
                activeTab === tab.id
                  ? 'border-blue-500 text-blue-400'
                  : 'border-transparent text-gray-400 active:text-gray-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-3 sm:px-6 py-4 sm:py-6">
        {activeTab === 'overview' && <LiveOverview data={data} />}
        {loading && <p role="status" className="text-sm text-gray-400">일별 발전량을 불러오는 중입니다.</p>}
        {error && <p role="alert" className="text-sm text-red-400">일별 발전량을 불러올 수 없습니다.</p>}
        {!loading && !error && activeTab === 'overview' && <OverviewCards data={data} {...ratioOptions} />}
        {!loading && !error && activeTab === 'monthly' && <MonthlyTrend data={data} {...ratioOptions} />}
        {!loading && !error && activeTab === 'annual' && <AnnualAnalysis data={data} {...ratioOptions} />}
      </main>
    </div>
  )
}

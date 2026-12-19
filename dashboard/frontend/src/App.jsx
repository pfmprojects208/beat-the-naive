import { useEffect, useState } from 'react'
import Sidebar from './components/Sidebar.jsx'
import TopBar from './components/TopBar.jsx'
import AnalysisHeader from './components/AnalysisHeader.jsx'
import KpiRow from './components/KpiRow.jsx'
import PredictionChartCard from './components/PredictionChartCard.jsx'
import ModelEvolutionCard from './components/ModelEvolutionCard.jsx'
import ModelComparisonCard from './components/ModelComparisonCard.jsx'
import PortfolioCard from './components/PortfolioCard.jsx'
import DashboardFooter from './components/DashboardFooter.jsx'
import { formatDateShort } from './utils/format.js'
import './App.css'

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('/api/dashboard')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(setData)
      .catch((err) => setError(err.message))
  }, [])

  return (
    <div className="app">
      <Sidebar />
      <div className="main">
        <TopBar cutoffDate={data ? formatDateShort(data.test_period.end) : '—'} />
        <div className="analysis-panel">
          {error && <p className="error-banner">No se pudo cargar el dashboard: {error}</p>}
          {!data && !error && <p className="loading-banner">Cargando datos reales…</p>}
          {data && (
            <>
              <AnalysisHeader periodStart={data.test_period.start} periodEnd={data.test_period.end} />
              <KpiRow kpis={data.kpis} />
              <div className="row row--prediction">
                <PredictionChartCard
                  cumulativeImprovement={data.cumulative_improvement}
                  periodStart={data.test_period.start}
                  periodEnd={data.test_period.end}
                />
                <ModelEvolutionCard models={data.model_comparison} />
              </div>
              <div className="row row--portfolio">
                <ModelComparisonCard models={data.model_comparison} />
                <PortfolioCard portfolio={data.portfolio} />
              </div>
            </>
          )}
          <DashboardFooter />
        </div>
      </div>
    </div>
  )
}

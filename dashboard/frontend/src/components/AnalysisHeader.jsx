import { CalendarIcon } from './icons.jsx'
import { formatDateRange } from '../utils/format.js'

export default function AnalysisHeader({ periodStart, periodEnd }) {
  return (
    <div className="analysis-header">
      <div>
        <p className="eyebrow">MONITOREO CUANTITATIVO</p>
        <h1 className="analysis-header__title">Inteligencia de mercado</h1>
        <p className="analysis-header__subtitle">
          Evalúa si la GRU mejora al naive y compara la cartera simulada con SPY.
        </p>
      </div>
      <div className="date-range">
        <CalendarIcon width={16} height={16} />
        <span>{formatDateRange(periodStart, periodEnd)}</span>
      </div>
    </div>
  )
}

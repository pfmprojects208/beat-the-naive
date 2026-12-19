import { useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import Card from './ui/Card.jsx'
import SectionHeader from './ui/SectionHeader.jsx'
import { ChevronDownIcon } from './icons.jsx'
import { formatDateShort } from '../utils/format.js'

export default function PredictionChartCard({ cumulativeImprovement, periodStart, periodEnd }) {
  const tickers = Object.keys(cumulativeImprovement.by_ticker).sort()
  const [selected, setSelected] = useState('all')

  const series = selected === 'all' ? cumulativeImprovement.all : cumulativeImprovement.by_ticker[selected]

  const data = useMemo(
    () => series.dates.map((date, i) => ({ date, improvement: series.values[i] * 100 })),
    [series],
  )

  return (
    <Card className="span-wide">
      <SectionHeader
        title="Mejora acumulada frente al naive"
        subtitle="20 empresas · Horizonte: 5 sesiones"
        action={
          <div className="select-pill">
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              <option value="all">Todas las empresas</option>
              {tickers.map((ticker) => (
                <option key={ticker} value={ticker}>
                  {ticker}
                </option>
              ))}
            </select>
            <ChevronDownIcon />
          </div>
        }
      />

      <div className="legend">
        <span className="legend__item">
          <span className="legend__swatch legend__swatch--accent" />
          GRU
        </span>
        <span className="legend__item">
          <span className="legend__swatch legend__swatch--muted" />
          Naive (0&nbsp;%)
        </span>
      </div>

      <div className="chart-area">
        <ResponsiveContainer width="100%" height={215}>
          <LineChart data={data} margin={{ top: 6, right: 36, left: 0, bottom: 6 }}>
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis
              dataKey="date"
              tickFormatter={formatDateShort}
              stroke="var(--text-muted-2)"
              tick={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}
              minTickGap={40}
            />
            <YAxis
              stroke="var(--text-muted-2)"
              tick={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}
              tickFormatter={(v) => `${v.toFixed(1)} %`}
              width={44}
            />
            <ReferenceLine y={0} stroke="var(--text-muted)" strokeDasharray="4 4" />
            <Tooltip
              contentStyle={{ background: 'var(--bg-hover)', border: '1px solid var(--border)', borderRadius: 8 }}
              labelFormatter={formatDateShort}
              formatter={(value) => [`${value.toFixed(2)} %`, 'Mejora acumulada']}
            />
            <Line type="monotone" dataKey="improvement" stroke="var(--accent)" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="note-row">
        <span>Muestra de evaluación fuera de entrenamiento</span>
        <span className="mono">
          {formatDateShort(periodStart).toUpperCase()} – {formatDateShort(periodEnd).toUpperCase()}
        </span>
      </div>
    </Card>
  )
}

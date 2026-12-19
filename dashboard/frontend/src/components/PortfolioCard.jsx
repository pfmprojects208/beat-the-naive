import { useMemo } from 'react'
import { Line, LineChart, ResponsiveContainer } from 'recharts'
import Card from './ui/Card.jsx'
import Badge from './ui/Badge.jsx'
import { formatDateShort, formatMoney, formatPct } from '../utils/format.js'

function TradeRow({ trade }) {
  return (
    <div className="trades__row">
      <span className="mono">{trade.ticker}</span>
      <span>
        <Badge tone={trade.side === 'compra' ? 'accent-soft' : 'negative'}>
          {trade.side === 'compra' ? 'Compra' : 'Venta'}
        </Badge>
      </span>
      <span className="mono align-end">{trade.qty ?? '—'}</span>
      <span className="mono align-end">{trade.price ? `$${trade.price.toFixed(2)}` : '—'}</span>
      <span className="mono align-end text-muted">{formatDateShort(trade.date)}</span>
    </div>
  )
}

export default function PortfolioCard({ portfolio }) {
  const data = useMemo(
    () =>
      portfolio.curve.dates.map((date, i) => ({
        date,
        portfolio: portfolio.curve.portfolio[i],
        spy: portfolio.curve.spy[i],
      })),
    [portfolio],
  )

  return (
    <Card className="span-narrow">
      <div className="section-header">
        <p className="section-header__title">Rendimiento de la cartera</p>
        <Badge tone="accent-soft" mono>
          <span className="dot" /> SIMULADO
        </Badge>
      </div>

      <div className="portfolio-summary">
        <div className="portfolio-summary__value">
          <span>{formatMoney(portfolio.final_value)}</span>
          <span className="mono text-muted">USD</span>
        </div>
        <div className="portfolio-summary__return">
          <p className="mono">{formatPct(portfolio.return_pct)}</p>
          <p className="mono text-muted">SPY {formatPct(portfolio.spy_return_pct)}</p>
        </div>
      </div>

      <div className="chart-area chart-area--small">
        <ResponsiveContainer width="100%" height={62}>
          <LineChart data={data}>
            <Line type="monotone" dataKey="portfolio" stroke="var(--accent)" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="spy" stroke="var(--text-muted-2)" strokeWidth={1.5} strokeDasharray="3 3" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="note-row note-row--tight">
        <span className="mono">{formatDateShort(portfolio.curve.dates[0]).toUpperCase()}</span>
        <span className="mono">{formatDateShort(portfolio.curve.dates.at(-1)).toUpperCase()}</span>
      </div>

      <div className="trades">
        <div className="trades__header">
          <p className="trades__title">Operaciones del agente</p>
          <p className="mono text-muted trades__tag">ÚLTIMAS {portfolio.recent_trades.length}</p>
        </div>
        <div className="trades__row trades__row--head">
          <span>Activo</span>
          <span>Lado</span>
          <span className="align-end">Cant.</span>
          <span className="align-end">Precio</span>
          <span className="align-end">Ejecución</span>
        </div>
        {portfolio.recent_trades.map((trade, i) => (
          <TradeRow trade={trade} key={`${trade.ticker}-${trade.date}-${i}`} />
        ))}
      </div>
    </Card>
  )
}

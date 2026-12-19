import Card from './ui/Card.jsx'
import SectionHeader from './ui/SectionHeader.jsx'
import Badge from './ui/Badge.jsx'
import InsightCallout from './ui/InsightCallout.jsx'
import { formatPct } from '../utils/format.js'

const ESTADO_TONE = {
  Actual: 'accent-soft',
  Referencia: 'muted',
  Base: 'base',
}

export default function ModelComparisonCard({ models }) {
  return (
    <Card className="span-wide">
      <SectionHeader
        title="Comparativa de modelos"
        subtitle="Mismo universo, horizonte y ventana de evaluación"
        action={
          <Badge tone="muted" mono outline>
            FUERA DE MUESTRA
          </Badge>
        }
      />

      <div className="table">
        <div className="table__row table__row--head">
          <span>Modelo</span>
          <span>Mejora</span>
          <span>Dirección</span>
          <span>MAE (pp)</span>
          <span>RMSE (pp)</span>
          <span>Estado</span>
        </div>
        {models.map((m) => (
          <div
            key={m.model}
            className={`table__row${m.estado === 'Actual' ? ' table__row--active' : ''}${m.estado === 'Base' ? ' table__row--base' : ''}`}
          >
            <span className="mono">{m.model}</span>
            <span className="mono">{formatPct(m.mejora, { sign: true })}</span>
            <span className="mono">{m.direccion === null ? '—' : formatPct(m.direccion, { sign: false })}</span>
            <span className="mono">{(m.mae * 100).toFixed(3)}</span>
            <span className="mono">{(m.rmse * 100).toFixed(3)}</span>
            <span>
              <Badge tone={ESTADO_TONE[m.estado] ?? 'muted'}>{m.estado}</Badge>
            </span>
          </div>
        ))}
      </div>

      <InsightCallout
        title="Cómo leer la comparativa"
        text="El naive predice un exceso de retorno de 0 frente a SPY. Menor MAE o RMSE es mejor."
      />
    </Card>
  )
}

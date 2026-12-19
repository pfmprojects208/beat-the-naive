import KpiCard from './KpiCard.jsx'
import { ShieldIcon, TargetIcon, TrendIcon } from './icons.jsx'
import { formatPct, formatPp, toneForValue } from '../utils/format.js'

export default function KpiRow({ kpis }) {
  const { mejora_vs_naive: mejora, acierto_direccion: acierto, retorno_cartera: retorno, caida_maxima: caida } = kpis

  return (
    <div className="kpi-row">
      <KpiCard
        label="Mejora frente al naive"
        icon={TrendIcon}
        value={formatPct(mejora.value)}
        reference={
          <>
            <span className={`mono tone-${toneForValue(mejora.delta)}`}>{formatPp(mejora.delta)}</span>
            <span className="text-muted">{mejora.delta_label}</span>
          </>
        }
      />
      <KpiCard
        label="Acierto de dirección"
        icon={TargetIcon}
        value={acierto.value === null ? '—' : formatPct(acierto.value, { sign: false })}
        reference={
          acierto.ci && (
            <span className="text-muted">
              IC 95&nbsp;%: {formatPct(acierto.ci[0], { sign: false })}-{formatPct(acierto.ci[1], { sign: false })}
            </span>
          )
        }
      />
      <KpiCard
        label="Retorno de cartera"
        icon={TrendIcon}
        value={formatPct(retorno.value)}
        reference={
          <>
            <span className={`mono tone-${toneForValue(retorno.delta_vs_spy)}`}>{formatPp(retorno.delta_vs_spy)}</span>
            <span className="text-muted">vs. SPY</span>
          </>
        }
      />
      <KpiCard
        label="Caída máxima"
        icon={ShieldIcon}
        value={formatPct(caida.value)}
        reference={<span className="text-muted">En el período</span>}
      />
    </div>
  )
}

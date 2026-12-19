import Card from './ui/Card.jsx'
import SectionHeader from './ui/SectionHeader.jsx'
import Badge from './ui/Badge.jsx'
import ProgressBar from './ui/ProgressBar.jsx'
import InsightCallout from './ui/InsightCallout.jsx'
import { formatPct } from '../utils/format.js'

export default function ModelEvolutionCard({ models }) {
  const ranked = [...models].filter((m) => m.model !== 'Naive').sort((a, b) => b.mejora - a.mejora)
  const active = ranked[0]
  const maxMejora = Math.max(...ranked.map((m) => Math.abs(m.mejora)), 1e-6)

  const ciCrossesChance = active.direccion_ci && active.direccion_ci[0] < 0.5

  return (
    <Card className="span-narrow">
      <SectionHeader
        title="Evolución del modelo"
        subtitle="Mejora frente al naive por modelo"
        action={
          <Badge tone="accent-soft" mono>
            {active.model}
          </Badge>
        }
      />

      <div className="big-stat">
        <p className={`big-stat__value tone-${active.mejora >= 0 ? 'positive' : 'negative'}`}>
          {formatPct(active.mejora)}
        </p>
        <p className="big-stat__caption">frente al naive</p>
      </div>

      <div className="version-list">
        {ranked.map((m) => (
          <div className="version-row" key={m.model}>
            <div className="version-row__top">
              <div className="version-row__label">
                <span className="mono version-row__name">{m.model}</span>
                <span className="text-muted">{m.estado}</span>
              </div>
              <span className="mono">{formatPct(m.mejora, { sign: false })}</span>
            </div>
            <ProgressBar
              fraction={Math.abs(m.mejora) / maxMejora}
              tone={m.model === active.model ? 'accent' : m.mejora >= 0 ? 'positive' : 'negative'}
            />
          </div>
        ))}
      </div>

      <InsightCallout
        title={active.mejora > 0.002 ? 'Mejora moderada.' : 'Mejora pequeña.'}
        text={
          ciCrossesChance
            ? 'El acierto de dirección aún es compatible con el azar (el intervalo de confianza cruza el 50 %).'
            : 'El acierto de dirección se mantiene por encima del azar en este tramo de test.'
        }
      />
    </Card>
  )
}

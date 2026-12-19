import { AgentIcon, ModelsIcon, OverviewIcon, PortfolioIcon, PredictionsIcon, PulseIcon } from './icons.jsx'

const NAV_ITEMS = [
  { label: 'Vista general', icon: OverviewIcon, active: true },
  { label: 'Modelos', icon: ModelsIcon },
  { label: 'Predicciones', icon: PredictionsIcon },
  { label: 'Cartera', icon: PortfolioIcon },
  { label: 'Agente', icon: AgentIcon },
]

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar__top">
        <div className="brand">
          <div className="brand__mark">
            <PulseIcon width={20} height={20} />
          </div>
          <div className="brand__text">
            <p className="brand__name">Signal Lab</p>
            <p className="brand__tagline">TRADING INTELLIGENCE</p>
          </div>
        </div>

        <nav className="nav">
          <p className="nav__label">WORKSPACE</p>
          {NAV_ITEMS.map(({ label, icon: Icon, active }) => (
            <button key={label} className={`nav__item${active ? ' nav__item--active' : ''}`} type="button">
              <Icon width={16} height={16} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
      </div>

      <div className="env-status">
        <div className="env-status__row">
          <span className="env-status__dot" />
          <p className="env-status__title">Paper trading</p>
        </div>
        <p className="env-status__subtitle">Sin órdenes reales</p>
      </div>
    </aside>
  )
}

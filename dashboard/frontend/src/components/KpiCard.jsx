import Card from './ui/Card.jsx'

export default function KpiCard({ label, icon: Icon, value, reference }) {
  return (
    <Card className="kpi-card">
      <div className="kpi-card__header">
        <p className="kpi-card__label">{label}</p>
        <div className="kpi-card__icon">
          <Icon width={15} height={15} />
        </div>
      </div>
      <p className="kpi-card__value">{value}</p>
      <div className="kpi-card__reference">{reference}</div>
    </Card>
  )
}

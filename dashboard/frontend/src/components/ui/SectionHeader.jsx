export default function SectionHeader({ title, subtitle, action }) {
  return (
    <div className="section-header">
      <div className="section-header__text">
        <p className="section-header__title">{title}</p>
        {subtitle && <p className="section-header__subtitle">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

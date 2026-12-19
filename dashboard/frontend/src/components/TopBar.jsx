export default function TopBar({ cutoffDate }) {
  return (
    <div className="topbar">
      <div className="topbar__breadcrumb">
        <span className="topbar__breadcrumb-muted">Workspace</span>
        <span className="topbar__breadcrumb-sep">/</span>
        <span className="topbar__breadcrumb-current">Vista general</span>
      </div>
      <div className="topbar__status">
        <span className="badge badge--accent-soft badge--mono">DATOS REALES</span>
        <span className="topbar__cutoff">Corte al {cutoffDate}</span>
      </div>
    </div>
  )
}

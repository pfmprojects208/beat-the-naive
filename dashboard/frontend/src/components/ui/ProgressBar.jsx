export default function ProgressBar({ fraction, tone = 'accent' }) {
  const pct = Math.max(0, Math.min(1, fraction)) * 100
  return (
    <div className="progress-bar">
      <div className={`progress-bar__fill progress-bar__fill--${tone}`} style={{ width: `${pct}%` }} />
    </div>
  )
}

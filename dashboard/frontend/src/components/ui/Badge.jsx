export default function Badge({ children, tone = 'neutral', mono = false, outline = false }) {
  const classes = ['badge', `badge--${tone}`, mono ? 'badge--mono' : '', outline ? 'badge--outline' : '']
    .filter(Boolean)
    .join(' ')
  return <span className={classes}>{children}</span>
}

export function formatPct(value, { digits = 1, sign = true } = {}) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  const pct = value * 100
  const formatted = pct.toLocaleString('es-ES', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
  const prefix = sign && pct > 0 ? '+' : ''
  return `${prefix}${formatted} %`
}

export function formatPp(value, { digits = 1 } = {}) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  const pp = value * 100
  const formatted = pp.toLocaleString('es-ES', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
  const prefix = pp > 0 ? '+' : ''
  return `${prefix}${formatted} pp`
}

export function formatNumber(value, digits = 3) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toLocaleString('es-ES', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function formatMoney(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toLocaleString('es-ES', { maximumFractionDigits: 0 })
}

export function formatDateShort(isoDate) {
  const d = new Date(`${isoDate}T00:00:00`)
  return d.toLocaleDateString('es-ES', { day: '2-digit', month: 'short' }).replace('.', '')
}

export function formatDateRange(startIso, endIso) {
  return `${formatDateShort(startIso)} – ${formatDateShort(endIso)}`
}

export function toneForValue(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return 'neutral'
  return value >= 0 ? 'positive' : 'negative'
}

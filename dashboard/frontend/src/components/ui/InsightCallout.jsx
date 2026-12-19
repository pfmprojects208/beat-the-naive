import { InfoIcon } from '../icons.jsx'

export default function InsightCallout({ title, text }) {
  return (
    <div className="callout">
      <InfoIcon className="callout__icon" />
      <div>
        <p className="callout__title">{title}</p>
        <p className="callout__text">{text}</p>
      </div>
    </div>
  )
}

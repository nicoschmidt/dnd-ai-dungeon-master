import { useStrings } from '../language/strings.ts'

interface Props {
  large: boolean
  onChange: (large: boolean) => void
}

// Between small round portraits and large rectangular ones, for one list.
export function PortraitSwitch({ large, onChange }: Props) {
  const t = useStrings()
  return (
    <button
      type="button"
      role="switch"
      className="portrait-switch"
      aria-checked={large}
      aria-label={t.state.largePortraits}
      title={t.state.largePortraits}
      onClick={() => onChange(!large)}
    >
      <span className="round" />
      <span className="tall" />
    </button>
  )
}

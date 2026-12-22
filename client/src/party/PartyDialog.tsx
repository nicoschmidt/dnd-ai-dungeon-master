import { Dialog } from '../Dialog.tsx'
import { useStrings } from '../language/strings.ts'
import { PartyForm, type PartyFormProps } from './PartyForm.tsx'

// The party form as a modal dialog.
export function PartyDialog(props: PartyFormProps) {
  const t = useStrings()
  return (
    <Dialog label={t.party.dialog} className="party-dialog" onClose={props.onClose}>
      <PartyForm {...props} />
    </Dialog>
  )
}

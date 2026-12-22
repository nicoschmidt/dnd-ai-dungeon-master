import { type ReactNode, useEffect, useRef } from 'react'

interface Props {
  label: string
  className: string
  onClose: () => void
  children: ReactNode
}

// A modal dialog over the screen: the page behind it is inert, and Escape
// closes it like its own Cancel button does.
export function Dialog({ label, className, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    // Strict mode runs this twice; opening an open dialog would throw.
    if (dialog.current && !dialog.current.open) dialog.current.showModal()
  }, [])

  return (
    <dialog ref={dialog} className={`dialog ${className}`} aria-label={label} onClose={onClose}>
      {children}
    </dialog>
  )
}

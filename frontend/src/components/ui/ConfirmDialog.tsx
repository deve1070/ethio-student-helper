import { Button } from "./Button"

/** A question with two answers, drawn by the app instead of the browser's own confirm box, so the wording and the
 * button sizes are ours. The safe choice ("Stay", "Go back") is the primary button; the other one is secondary.
 * It sits above everything, the full-screen exam included. */
export function ConfirmDialog({
  title,
  message,
  stayLabel,
  goLabel,
  danger,
  onStay,
  onGo,
}: {
  title: string
  message?: string
  stayLabel: string
  goLabel: string
  danger?: boolean
  onStay: () => void
  onGo: () => void
}) {
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-black/50 p-4 sm:items-center" onClick={onStay}>
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        className="flex w-full max-w-sm flex-col gap-4 rounded-2xl bg-white p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom,0px))] shadow-xl sm:pb-5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-col gap-1.5">
          <p id="confirm-title" className="text-lg font-semibold text-zinc-900">
            {title}
          </p>
          {message && <p className="text-[15px] leading-relaxed text-zinc-700">{message}</p>}
        </div>
        <div className="flex flex-col gap-2">
          <Button fullWidth onClick={onStay}>
            {stayLabel}
          </Button>
          <Button fullWidth variant={danger ? "danger" : "secondary"} onClick={onGo}>
            {goLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}

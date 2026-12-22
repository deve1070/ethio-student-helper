import { AlertCircle } from "lucide-react"
import { Button } from "../ui/Button"

/** Shown right under the options when sending an answer failed. On a phone the student is looking at the options,
 * not at the top of the page, so the message is placed here, with a button that sends the same answer again. */
export function AnswerError({ message, onRetry, retrying }: { message: string; onRetry: () => void; retrying?: boolean }) {
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-red-200 bg-red-50 p-3" role="alert">
      <p className="flex items-start gap-2 text-[15px] text-red-800">
        <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
        <span>Your answer was not saved. {message}</span>
      </p>
      <Button variant="secondary" size="sm" onClick={onRetry} loading={retrying}>
        Try again
      </Button>
    </div>
  )
}

import { AlertTriangle } from "lucide-react"
import { MathText } from "../ui/MathText"

/** Shown after answering a question that is faulty as printed in the exam paper: it says that no option is
    correct (and gives the correct answer), or which several options are correct. */
export function PrintedIssueNote({ note }: { note: string }) {
  return (
    <p className="flex gap-2 rounded-lg bg-amber-50 p-3 text-sm leading-relaxed text-amber-900">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        <MathText text={note} />
      </span>
    </p>
  )
}

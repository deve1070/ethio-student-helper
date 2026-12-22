import { Check, ChevronRight } from "lucide-react"
import type { StudyPlanTask } from "../../lib/api"

// Two separate targets, each at least 44px: the circle on the left marks the task done, the rest of the row
// (with its "Start" arrow) opens the task.
export function StudyPlanTaskRow({
  task,
  onToggle,
  onOpen,
}: {
  task: StudyPlanTask
  onToggle: () => void
  onOpen: () => void
}) {
  return (
    <div
      className={
        "flex items-center gap-1 rounded-xl border pr-2 transition-colors " +
        (task.done ? "border-zinc-100 bg-zinc-50" : "border-zinc-200 bg-white")
      }
    >
      <button
        onClick={onToggle}
        aria-label={task.done ? "I have not done this" : "I did this"}
        aria-pressed={task.done}
        className="flex size-12 shrink-0 items-center justify-center"
      >
        <span
          className={
            "flex size-7 items-center justify-center rounded-full border-2 transition-colors " +
            (task.done ? "border-brand-600 bg-brand-600 text-white" : "border-zinc-400")
          }
        >
          {task.done && <Check className="size-4" aria-hidden />}
        </span>
      </button>
      <button onClick={onOpen} className="flex min-h-12 flex-1 items-center gap-2 py-2 text-left">
        <span className="min-w-0 flex-1">
          <span className={"block text-[15px] font-medium " + (task.done ? "text-zinc-500 line-through" : "text-zinc-900")}>
            {task.label}
          </span>
          {task.minutes !== null && <span className="block text-sm text-zinc-600">{task.minutes} minutes</span>}
        </span>
        <span className="flex shrink-0 items-center text-sm font-medium text-brand-700">
          Start <ChevronRight className="size-4" aria-hidden />
        </span>
      </button>
    </div>
  )
}

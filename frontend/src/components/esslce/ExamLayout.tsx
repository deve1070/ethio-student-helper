import { useEffect, useState, type ReactNode } from "react"
import clsx from "clsx"
import { ChevronLeft, ChevronRight, Clock, Flag, LayoutGrid, LogOut, X } from "lucide-react"
import { Button } from "../ui/Button"

/** The mock exam screen, laid out like the national online exam: the question being answered on the left, the
 * grid of all question numbers on the right, and the time left and the Submit button always in view. It covers the
 * whole window (the app's own navigation is hidden while the exam runs). On a phone the grid opens from the
 * "Questions" button instead, since there is no room beside the question. */
export function ExamLayout({
  title,
  count,
  currentIndex,
  answered,
  flagged,
  secondsLeft,
  onJump,
  onToggleFlag,
  onSubmit,
  onExit,
  children,
}: {
  title: string
  count: number
  currentIndex: number
  answered: Set<number>
  flagged: Set<number>
  /** null when the paper has no time limit */
  secondsLeft: number | null
  onJump: (index: number) => void
  onToggleFlag: () => void
  onSubmit: () => void
  onExit: () => void
  /** the current question and its options */
  children: ReactNode
}) {
  const [gridOpen, setGridOpen] = useState(false)
  const isFlagged = flagged.has(currentIndex)

  // the page behind stays still while the exam covers it
  useEffect(() => {
    const before = document.body.style.overflow
    document.body.style.overflow = "hidden"
    return () => {
      document.body.style.overflow = before
    }
  }, [])

  const grid = (
    <QuestionGrid
      count={count}
      currentIndex={currentIndex}
      answered={answered}
      flagged={flagged}
      onJump={(i) => {
        onJump(i)
        setGridOpen(false)
      }}
    />
  )

  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-zinc-100">
      <header className="flex items-center gap-2 border-b border-zinc-200 bg-white px-3 py-2 sm:px-5">
        <button
          onClick={onExit}
          className="flex h-11 items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-zinc-600 hover:bg-zinc-100"
        >
          <LogOut className="size-4" aria-hidden /> Exit
        </button>
        <p className="min-w-0 flex-1 truncate text-sm font-semibold text-zinc-800">{title}</p>
        {secondsLeft !== null && (
          <p
            className={clsx(
              "flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-base font-bold tabular-nums",
              secondsLeft < 300 ? "bg-red-50 text-red-700" : "bg-zinc-100 text-zinc-800",
            )}
            aria-label="Time left"
          >
            <Clock className="size-4" aria-hidden />
            {clock(secondsLeft)}
          </p>
        )}
        <Button size="sm" onClick={onSubmit} className="hidden sm:inline-flex">
          Submit exam
        </Button>
      </header>

      <div className="flex min-h-0 flex-1">
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-5 sm:px-6">
            <div className="flex items-center justify-between gap-2">
              <p className="text-lg font-bold text-zinc-900">
                Question {currentIndex + 1} <span className="text-base font-medium text-zinc-500">of {count}</span>
              </p>
              <button
                onClick={onToggleFlag}
                className={clsx(
                  "flex h-11 items-center gap-1.5 rounded-lg border px-3 text-sm font-medium",
                  isFlagged ? "border-amber-300 bg-amber-50 text-amber-700" : "border-zinc-200 bg-white text-zinc-600",
                )}
              >
                <Flag className={clsx("size-4", isFlagged && "fill-amber-400")} aria-hidden />
                {isFlagged ? "Marked to check later" : "Mark to check later"}
              </button>
            </div>
            {children}
          </div>
        </main>

        <aside className="hidden w-80 shrink-0 overflow-y-auto border-l border-zinc-200 bg-white p-4 lg:block">{grid}</aside>
      </div>

      <footer className="flex items-center gap-2 border-t border-zinc-200 bg-white px-3 py-2.5 pb-[calc(0.625rem+env(safe-area-inset-bottom,0px))] sm:px-5">
        <Button variant="secondary" onClick={() => onJump(currentIndex - 1)} disabled={currentIndex === 0}>
          <ChevronLeft className="size-4" aria-hidden /> Previous
        </Button>
        <Button variant="secondary" onClick={() => setGridOpen(true)} className="lg:hidden">
          <LayoutGrid className="size-4" aria-hidden /> {answered.size}/{count}
        </Button>
        <div className="flex-1" />
        {currentIndex + 1 < count ? (
          <Button onClick={() => onJump(currentIndex + 1)}>
            Next <ChevronRight className="size-4" aria-hidden />
          </Button>
        ) : (
          <Button onClick={onSubmit}>Submit exam</Button>
        )}
      </footer>

      {gridOpen && (
        <div className="fixed inset-0 z-50 flex items-end bg-black/40 lg:hidden" onClick={() => setGridOpen(false)}>
          <div
            className="max-h-[80dvh] w-full overflow-y-auto rounded-t-2xl bg-white p-4 pb-[calc(1rem+env(safe-area-inset-bottom,0px))]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <p className="text-base font-semibold text-zinc-900">All questions</p>
              <button onClick={() => setGridOpen(false)} className="flex size-11 items-center justify-center" aria-label="Close">
                <X className="size-5 text-zinc-500" aria-hidden />
              </button>
            </div>
            {grid}
            <Button fullWidth className="mt-4" onClick={onSubmit}>
              Submit exam
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

function QuestionGrid({
  count,
  currentIndex,
  answered,
  flagged,
  onJump,
}: {
  count: number
  currentIndex: number
  answered: Set<number>
  flagged: Set<number>
  onJump: (index: number) => void
}) {
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-semibold text-zinc-800">
        {answered.size} of {count} answered
      </p>
      <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-sm text-zinc-700">
        <span className="flex items-center gap-1.5">
          <span className="size-3.5 rounded bg-brand-600" /> Answered
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-3.5 rounded border border-zinc-300 bg-white" /> Not answered
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-3.5 rounded border-2 border-zinc-900" /> You are here
        </span>
        <span className="flex items-center gap-1.5">
          <Flag className="size-3.5 fill-amber-400 text-amber-500" aria-hidden /> Check later
        </span>
      </div>
      <div className="grid grid-cols-6 gap-1.5 sm:grid-cols-8 lg:grid-cols-5">
        {Array.from({ length: count }, (_, i) => (
          <button
            key={i}
            onClick={() => onJump(i)}
            aria-label={`Question ${i + 1}${answered.has(i) ? ", answered" : ""}`}
            aria-current={i === currentIndex}
            className={clsx(
              "relative flex h-11 items-center justify-center rounded-lg text-sm font-semibold",
              answered.has(i) ? "bg-brand-600 text-white" : "border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50",
              i === currentIndex && "ring-2 ring-zinc-900 ring-offset-1",
            )}
          >
            {i + 1}
            {flagged.has(i) && <Flag className="absolute -top-1 -right-1 size-3.5 fill-amber-400 text-amber-500" aria-hidden />}
          </button>
        ))}
      </div>
    </div>
  )
}

function clock(total: number): string {
  const s = Math.max(0, total)
  const h = Math.floor(s / 3600)
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0")
  const ss = String(s % 60).padStart(2, "0")
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

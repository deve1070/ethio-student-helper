import { useState } from "react"
import { ChevronDown, TrendingUp } from "lucide-react"
import { Spinner } from "../ui/Primitives"
import { errorMessage, esslce, type UnitInsight } from "../../lib/api"

// "How this topic comes in the exam" under a topic in the exam topic list. Fetched only when opened: the
// first request for a unit generates the summary (several seconds), every later one is cached.
export function UnitInsightPanel({ subject, unit, grade }: { subject: string; unit: string; grade: number }) {
  const [open, setOpen] = useState(false)
  const [insight, setInsight] = useState<UnitInsight | null>(null)
  const [error, setError] = useState<string | null>(null)

  function toggle() {
    const next = !open
    setOpen(next)
    if (next && !insight && !error) {
      esslce
        .unitInsight(subject, unit, grade)
        .then(setInsight)
        .catch((e) => setError(errorMessage(e)))
    }
  }

  return (
    <div className="-mt-1">
      <button
        onClick={toggle}
        aria-expanded={open}
        className="flex h-11 w-full items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-brand-700 hover:bg-brand-50"
      >
        <TrendingUp className="size-4" aria-hidden /> How this topic comes in the exam
        <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <div className="mt-2 rounded-xl border border-zinc-200/70 bg-white p-3 text-sm text-zinc-700">
          {error && <p className="text-red-700">{error}</p>}
          {!insight && !error && (
            <p className="flex items-center gap-2 text-zinc-600">
              <Spinner className="size-4 shrink-0" /> Reading past exams... This can take up to 20 seconds the first time.
            </p>
          )}
          {insight && !insight.available && (
            <p className="text-zinc-600">
              {insight.question_count === 0
                ? "No past exam questions are linked to this topic yet."
                : `Only ${insight.question_count} past question${insight.question_count === 1 ? "" : "s"} from this topic so far. That is not enough to show a pattern.`}
            </p>
          )}
          {insight?.available && (
            <div className="flex flex-col gap-2.5">
              <p className="font-medium text-zinc-900">
                Came in {insight.years_appeared} of the {insight.total_years} past exams we have ({insight.question_count}{" "}
                questions)
              </p>
              <InsightList title="Comes up again and again" items={insight.concepts} />
              <InsightList title="How it's asked" items={insight.styles} />
              <InsightList title="Tips" items={insight.tips} />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function InsightList({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <p className="text-sm font-semibold text-zinc-800">{title}</p>
      <ul className="mt-1 list-disc pl-5">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  )
}

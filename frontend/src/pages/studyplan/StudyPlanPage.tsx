import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { Calendar, Sparkles } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { ErrorBanner, ProgressBar, Spinner } from "../../components/ui/Primitives"
import { StudyPlanTaskRow } from "../../components/ui/StudyPlanTaskRow"
import { errorMessage, studyPlan, type StudyPlanResponse, type StudyPlanTask } from "../../lib/api"
import { subjectName } from "../../lib/examSections"
import { taskHref, todayIso } from "../../lib/studyPlanTasks"

function dayLabel(dateStr: string): string {
  if (dateStr === todayIso()) return "Today"
  return new Date(dateStr + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })
}

export function StudyPlanPage() {
  const navigate = useNavigate()
  const [week, setWeek] = useState<StudyPlanResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    studyPlan
      .week()
      .then(setWeek)
      .catch((e) => setError(errorMessage(e)))
  }, [])

  async function toggleTask(dayIndex: number, taskIndex: number, task: StudyPlanTask) {
    const next = !task.done
    setWeek((cur) => {
      if (!cur) return cur
      const days = cur.days.map((d, i) =>
        i === dayIndex ? { ...d, tasks: d.tasks.map((t, j) => (j === taskIndex ? { ...t, done: next } : t)) } : d,
      )
      return { ...cur, days }
    })
    try {
      await studyPlan.markDone(dayIndex, taskIndex, next)
    } catch {
      setWeek((cur) => {
        if (!cur) return cur
        const days = cur.days.map((d, i) =>
          i === dayIndex ? { ...d, tasks: d.tasks.map((t, j) => (j === taskIndex ? { ...t, done: !next } : t)) } : d,
        )
        return { ...cur, days }
      })
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-semibold text-zinc-900">Your study plan for this week</h2>

      {error && <ErrorBanner message={error} />}
      {!week && !error && (
        <div className="flex min-h-[40vh] items-center justify-center">
          <Spinner />
        </div>
      )}

      {week && (
        <>
          {week.days_remaining !== null && (
            <div className="flex items-center gap-4 rounded-2xl bg-brand-600 p-4 text-white shadow-[var(--shadow-card)]">
              <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-white/15">
                <Calendar className="size-5" aria-hidden />
              </div>
              <p className="text-lg font-semibold leading-tight">{week.days_remaining} days to your national exam</p>
            </div>
          )}

          {!week.realistic && (
            <Card tone="warning" className="flex flex-col items-start gap-3 p-4">
              <p className="text-[15px] text-amber-950">
                You don't have enough time to study everything before the exam. Study {week.shortfall_minutes} more
                minutes a day, or follow this plan: it puts the most-tested topics first.
              </p>
              <Button size="sm" variant="secondary" onClick={() => navigate("/onboarding?edit=1")}>
                Change my daily time
              </Button>
            </Card>
          )}

          {week.missing_subjects.length > 0 && (
            <Card className="flex flex-col items-start gap-3 p-4">
              <p className="text-[15px] text-zinc-700">
                Students in your stream also study:{" "}
                <span className="font-medium capitalize">{week.missing_subjects.map(subjectName).join(", ")}</span>. Add
                them to get a plan for them too.
              </p>
              <Button size="sm" variant="secondary" onClick={() => navigate("/onboarding?edit=1")}>
                Add these subjects
              </Button>
            </Card>
          )}

          {week.weekly_note && (
            <Card className="flex items-start gap-3 p-4">
              <Sparkles className="mt-0.5 size-4 shrink-0 text-brand-600" aria-hidden />
              <p className="text-[15px] text-zinc-700">{week.weekly_note}</p>
            </Card>
          )}

          {Object.keys(week.coverage).length > 0 && (
            <Card className="flex flex-col gap-3 p-4">
              <p className="text-[15px] font-semibold text-zinc-900">How much of each subject you have studied</p>
              {Object.entries(week.coverage).map(([subject, ratio]) => (
                <div key={subject}>
                  <div className="mb-1 flex items-center justify-between text-sm text-zinc-700">
                    <span className="capitalize">{subjectName(subject)}</span>
                    <span>{ratio === null ? "-" : `${Math.round(ratio * 100)}%`}</span>
                  </div>
                  <ProgressBar value={ratio === null ? 0 : ratio * 100} />
                </div>
              ))}
            </Card>
          )}

          <div className="flex flex-col gap-3">
            {week.days.map((day, dayIndex) => (
              <Card key={day.date} className="flex flex-col gap-2 p-4">
                <p className="text-[15px] font-semibold text-zinc-900">{dayLabel(day.date)}</p>
                {day.rationale && <p className="text-sm text-zinc-600">{day.rationale}</p>}
                <div className="flex flex-col gap-2">
                  {day.tasks.map((t, taskIndex) => (
                    <StudyPlanTaskRow
                      key={taskIndex}
                      task={t}
                      onToggle={() => toggleTask(dayIndex, taskIndex, t)}
                      onOpen={() => navigate(taskHref(t.subject, t))}
                    />
                  ))}
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

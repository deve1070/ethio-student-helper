import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { BarChart3, BookText, Calendar, CalendarDays, MessageCircleQuestion, RotateCcw, Sparkles } from "lucide-react"
import { Card } from "../components/ui/Card"
import { InstallAppCard } from "../components/ui/InstallAppCard"
import { ReadinessCard } from "../components/ui/ReadinessCard"
import { Spinner } from "../components/ui/Primitives"
import { StudyPlanTaskRow } from "../components/ui/StudyPlanTaskRow"
import { useAuth } from "../lib/auth"
import { esslce, studyPlan, type ExamKind, type StudyPlanResponse, type StudyPlanTask } from "../lib/api"
import { EXAM_SECTIONS, examPath } from "../lib/examSections"
import { taskHref, todayIso } from "../lib/studyPlanTasks"

function daysUntil(dateStr: string): number {
  const ms = new Date(dateStr + "T00:00:00").getTime() - new Date().setHours(0, 0, 0, 0)
  return Math.round(ms / 86_400_000)
}

export function DashboardPage() {
  const navigate = useNavigate()
  const { gradeLevel, fullProfile } = useAuth()
  const [week, setWeek] = useState<StudyPlanResponse | null | undefined>(undefined)
  const [installDismissed, setInstallDismissed] = useState(() => {
    try {
      return localStorage.getItem("esh_install_dismissed") === "1"
    } catch {
      return false // storage can throw (private browsing, blocked cookies) - just show the banner
    }
  })

  const [review, setReview] = useState<{ kind: ExamKind; subject: string; due: number }[]>([])
  useEffect(() => {
    esslce
      .reviewCount()
      .then((r) => setReview(r.subjects))
      .catch(() => setReview([])) // non-critical, same as the study plan below
  }, [])

  useEffect(() => {
    studyPlan
      .week()
      .then(setWeek)
      .catch(() => setWeek(null)) // non-critical - the rest of the dashboard still works without it
  }, [])

  // the week's plan is keyed by calendar date, not array position - today is usually days[0] (a fresh
  // plan starts on the day it's generated), but can drift if the student opens the app after a gap
  const dayIndex = week ? week.days.findIndex((d) => d.date === todayIso()) : -1
  const today = dayIndex >= 0 ? week!.days[dayIndex] : null
  const plan = today?.tasks ?? null
  const loading = week === undefined

  async function toggleTask(taskIndex: number, task: StudyPlanTask) {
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
      }) // revert on failure
    }
  }

  // Practice and the ESSLCE bank are tabs in the bottom bar, so the shortcuts here are the rest.
  const tiles = [
    { icon: MessageCircleQuestion, title: "Ask a question", hint: `From your Grade ${gradeLevel} textbooks`, to: "/explain", color: "bg-brand-600" },
    { icon: BookText, title: "Study notes", hint: "Summaries and formulas", to: "/notes", color: "bg-emerald-600" },
    { icon: CalendarDays, title: "Study plan", hint: "Your week at a glance", to: "/study-plan", color: "bg-accent-500" },
    { icon: BarChart3, title: "Progress", hint: "Accuracy and weak units", to: "/progress", color: "bg-zinc-800" },
  ]

  return (
    <div className="flex flex-col gap-4">
      {!installDismissed && (
        <InstallAppCard
          onDismiss={() => {
            setInstallDismissed(true)
            try {
              localStorage.setItem("esh_install_dismissed", "1")
            } catch {
              // best-effort only - worst case the banner reappears next visit
            }
          }}
        />
      )}

      {fullProfile?.exam_date && (
        <div className="flex items-center gap-4 rounded-2xl bg-brand-600 p-4 text-white shadow-[var(--shadow-card)]">
          <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-white/15">
            <Calendar className="size-5" aria-hidden />
          </div>
          <div>
            <p className="text-lg font-semibold leading-tight">
              {daysUntil(fullProfile.exam_date) >= 0
                ? `${daysUntil(fullProfile.exam_date)} days to your ESSLCE`
                : "Your ESSLCE date has passed"}
            </p>
            <p className="text-sm text-white/80">{fullProfile.exam_date}</p>
          </div>
        </div>
      )}

      <ReadinessCard />

      {review.length > 0 && (
        <Card className="flex flex-col gap-2 p-4">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
            <RotateCcw className="size-4 text-brand-600" aria-hidden /> Due for review today
          </p>
          <p className="text-sm text-zinc-500">
            Questions you got wrong come back after 1, 3 and 7 days until you get them right.
          </p>
          <div className="flex flex-wrap gap-2">
            {review.map((r) => (
              <button
                key={r.kind + r.subject}
                onClick={() => navigate(`${examPath(r.kind, r.subject)}/session?mode=practice&review=1`)}
                className="rounded-full bg-brand-50 px-3 py-1.5 text-sm font-medium capitalize text-brand-800 hover:bg-brand-100"
              >
                {r.subject.replace(/_/g, " ")}
                {r.kind !== "national" ? ` (${EXAM_SECTIONS[r.kind].label.replace(" exams", "")})` : ""} · {r.due}
              </button>
            ))}
          </div>
        </Card>
      )}

      <Card className="flex flex-col gap-3 p-4">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
            <Sparkles className="size-4 text-brand-600" aria-hidden /> Today's study plan
          </p>
          {week && <button onClick={() => navigate("/study-plan")} className="text-xs font-medium text-brand-600">View full week</button>}
        </div>
        {loading ? (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        ) : !plan ? (
          <p className="text-sm text-zinc-500">Set up your profile to get a personalized plan here.</p>
        ) : (
          <div className="flex flex-col gap-2">
            {today?.rationale && <p className="text-xs text-zinc-500">{today.rationale}</p>}
            {week && !week.realistic && (
              <p className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
                There isn't quite enough time to cover everything before your exam - this plan prioritizes what's tested most.
              </p>
            )}
            {plan.map((t, i) => (
              <StudyPlanTaskRow key={i} task={t} onToggle={() => toggleTask(i, t)} onOpen={() => navigate(taskHref(t.subject, t))} />
            ))}
          </div>
        )}
      </Card>

      <div className="grid grid-cols-2 gap-3">
        {tiles.map((tile) => (
          <button
            key={tile.to}
            onClick={() => navigate(tile.to)}
            className="flex flex-col items-start gap-2.5 rounded-2xl border border-zinc-200/70 bg-white p-3.5 text-left shadow-[var(--shadow-card)] transition-all hover:border-brand-300 active:scale-[0.98]"
          >
            <span className={`flex size-10 items-center justify-center rounded-xl ${tile.color}`}>
              <tile.icon className="size-5 text-white" aria-hidden />
            </span>
            <span>
              <span className="block text-sm font-semibold text-zinc-900">{tile.title}</span>
              <span className="block text-xs text-zinc-500">{tile.hint}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}

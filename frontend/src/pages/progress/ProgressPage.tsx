import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { CheckCircle2, ChevronRight, ClipboardList, Flame, Lightbulb, Target, TrendingUp, Trophy, XCircle } from "lucide-react"
import { Card, CardButton } from "../../components/ui/Card"
import { Badge, EmptyState, ErrorBanner, FullPageSpinner, ProgressBar } from "../../components/ui/Primitives"
import { SourceSwitch } from "../../components/ui/SourceSwitch"
import { AccuracyRing } from "../../components/progress/AccuracyRing"
import { TrendChart } from "../../components/progress/TrendChart"
import { LEVEL_LABEL, LEVEL_TONE } from "../../lib/levels"
import { useAuth } from "../../lib/auth"
import {
  errorMessage,
  esslce,
  practice,
  progress as progressApi,
  type EsslceProgress,
  type PracticeProgress,
  type TrendPoint,
} from "../../lib/api"
import { examPath, subjectName } from "../../lib/examSections"
import { firstSubject, type Source } from "../../lib/sources"

interface MasteryRow {
  key: string
  label: string
  attempts: number
  correct: number
  accuracy: number
  level: string
  kind: "unit" | "skill"
  grade?: number
}

export function ProgressPage() {
  const { gradeLevel, fullProfile } = useAuth()
  const navigate = useNavigate()

  // the national exams first from Grade 11, when they are what most students practise
  const [source, setSource] = useState<Source>(gradeLevel >= 11 ? "national" : "practice")
  const [subjects, setSubjects] = useState<string[] | null>(null)
  const [subject, setSubject] = useState<string | null>(null)
  const [subjectsError, setSubjectsError] = useState<string | null>(null)

  const [streakDays, setStreakDays] = useState<number | null>(null)

  const [practiceData, setPracticeData] = useState<PracticeProgress | null>(null)
  const [esslceData, setEsslceData] = useState<EsslceProgress | null>(null)
  const [dataError, setDataError] = useState<string | null>(null)
  const [loadingData, setLoadingData] = useState(false)

  useEffect(() => {
    progressApi
      .streak()
      .then((r) => setStreakDays(r.streak_days))
      .catch(() => setStreakDays(null)) // non-critical - the page still works without it
  }, [])

  useEffect(() => {
    setSubjects(null)
    setSubject(null)
    setSubjectsError(null)
    setEsslceData(null)
    const request = source === "practice" ? practice.subjects(gradeLevel) : esslce.subjects(source)
    request
      .then((r) => {
        const names = r.subjects.map((s) => s.subject)
        setSubjects(names)
        setSubject(firstSubject(names, fullProfile?.subjects_selected))
      })
      .catch((e) => setSubjectsError(errorMessage(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the profile's subject order only picks the first one shown
  }, [source, gradeLevel])

  useEffect(() => {
    if (!subject) return
    setLoadingData(true)
    setDataError(null)
    const request = source === "practice" ? practice.progress(gradeLevel, subject) : esslce.progress(source, subject)
    request
      .then((r) => {
        if (source === "practice") setPracticeData(r as PracticeProgress)
        else setEsslceData(r as EsslceProgress)
      })
      .catch((e) => setDataError(errorMessage(e)))
      .finally(() => setLoadingData(false))
  }, [source, subject, gradeLevel])

  const attempts = source === "practice" ? practiceData?.attempts ?? 0 : esslceData?.attempted ?? 0
  const correct =
    source === "practice"
      ? practiceData?.units.reduce((sum, u) => sum + u.correct, 0) ?? 0
      : esslceData?.correct ?? 0
  const accuracyPct = attempts > 0 ? (correct / attempts) * 100 : null
  const trend: TrendPoint[] = (source === "practice" ? practiceData?.trend : esslceData?.trend) ?? []

  const masteryRows: MasteryRow[] =
    source === "practice"
      ? (practiceData?.units ?? []).map((u) => ({
          key: u.unit,
          label: u.unit,
          attempts: u.attempts,
          correct: u.correct,
          accuracy: u.accuracy,
          level: u.level,
          kind: "unit" as const,
        }))
      : [
          ...(esslceData?.units ?? []).map((u) => ({
            key: `unit:${u.unit}`,
            label: u.unit,
            attempts: u.attempted,
            correct: u.correct,
            accuracy: u.accuracy,
            level: u.level,
            kind: "unit" as const,
            grade: u.grade,
          })),
          ...(esslceData?.skills ?? []).map((s) => ({
            key: `skill:${s.skill}`,
            label: s.skill,
            attempts: s.attempted,
            correct: s.correct,
            accuracy: s.accuracy,
            level: s.level,
            kind: "skill" as const,
          })),
        ]

  const weakRow = masteryRows.find((r) => r.level === "weak")

  function startWeakPractice() {
    if (!subject) return
    if (source === "practice") {
      if (weakRow) {
        navigate(`/practice/${encodeURIComponent(subject)}/session?units=${encodeURIComponent(weakRow.label)}`)
      } else {
        navigate(`/practice/${encodeURIComponent(subject)}/session`)
      }
    } else if (weakRow) {
      const params = new URLSearchParams({ mode: "practice" })
      if (weakRow.kind === "unit") {
        params.set("unit", weakRow.label)
        if (weakRow.grade) params.set("grade", String(weakRow.grade))
      } else {
        params.set("skill", weakRow.label)
      }
      navigate(`${examPath(source, subject)}/session?${params.toString()}`)
    } else {
      navigate(`${examPath(source, subject)}/session?mode=practice&incorrectOnly=1`)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <SourceSwitch value={source} onChange={setSource} />

      {subjectsError && <ErrorBanner message={subjectsError} />}
      {!subjects && !subjectsError && <FullPageSpinner />}

      {subjects && subjects.length === 0 && (
        <EmptyState icon={Target} title="No progress yet" description="Answer a few questions and your results will show here." />
      )}

      {subjects && subjects.length > 0 && (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-zinc-700">Subject</span>
            <select
              value={subject ?? ""}
              onChange={(e) => setSubject(e.target.value)}
              className="h-12 w-full rounded-lg border border-zinc-300 bg-white px-3 text-base capitalize text-zinc-900 focus:border-brand-500 focus:outline-2 focus:outline-brand-500/30"
            >
              {subjects.map((s) => (
                <option key={s} value={s}>
                  {subjectName(s)}
                </option>
              ))}
            </select>
          </label>

          {streakDays !== null && streakDays > 0 && (
            <Card className="flex items-center gap-3 p-3.5">
              <div className="flex size-9 items-center justify-center rounded-lg bg-accent-100">
                <Flame className="size-5 text-accent-600" aria-hidden />
              </div>
              <p className="text-[15px] text-zinc-700">
                You studied <span className="font-semibold text-zinc-900">{streakDays} {streakDays === 1 ? "day" : "days in a row"}</span>
              </p>
            </Card>
          )}

          {dataError && <ErrorBanner message={dataError} />}
          {loadingData && !dataError && <FullPageSpinner />}

          {!loadingData && !dataError && (practiceData || esslceData) && (
            <>
              {weakRow && (
                <CardButton tone="warning" className="flex items-center gap-3 p-4" onClick={startWeakPractice}>
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white">
                    <Lightbulb className="size-5 text-amber-600" aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-zinc-900">Practise your weakest topic: {weakRow.label}</span>
                    <span className="block text-sm text-zinc-700">{Math.round(weakRow.accuracy * 100)}% correct so far</span>
                  </span>
                  <ChevronRight className="size-5 shrink-0 text-zinc-500" aria-hidden />
                </CardButton>
              )}

              <Card className="flex items-center gap-5 p-5">
                <AccuracyRing value={accuracyPct} />
                <div className="flex flex-1 flex-col gap-2.5">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-zinc-600">Questions answered</span>
                    <span className="font-semibold text-zinc-900">{attempts}</span>
                  </div>
                  <div className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-1.5 text-zinc-600">
                      <CheckCircle2 className="size-4 text-emerald-600" aria-hidden /> Correct
                    </span>
                    <span className="font-semibold text-zinc-900">{correct}</span>
                  </div>
                  <div className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-1.5 text-zinc-600">
                      <XCircle className="size-4 text-red-500" aria-hidden /> Wrong
                    </span>
                    <span className="font-semibold text-zinc-900">{attempts - correct}</span>
                  </div>
                </div>
              </Card>

              <Card className="p-4">
                <p className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                  <TrendingUp className="size-4 text-brand-600" aria-hidden /> Last 7 days
                </p>
                <TrendChart points={trend} />
              </Card>

              {masteryRows.length > 0 && (
                <Card className="flex flex-col gap-3 p-4">
                  <p className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                    <Target className="size-4 text-brand-600" aria-hidden /> Your topics
                  </p>
                  <div className="flex flex-col gap-3">
                    {masteryRows.map((r) => (
                      <div key={r.key}>
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-[15px] font-medium text-zinc-800">{r.label}</p>
                          <Badge tone={LEVEL_TONE[r.level] ?? "neutral"}>{LEVEL_LABEL[r.level] ?? r.level}</Badge>
                        </div>
                        <ProgressBar value={r.accuracy * 100} className="mt-1.5" />
                      </div>
                    ))}
                  </div>
                  <button
                    onClick={() => navigate("/mistakes")}
                    className="mt-1 flex h-12 items-center justify-between rounded-lg px-1 text-left transition-colors hover:bg-zinc-50"
                  >
                    <span className="flex items-center gap-1.5 text-[15px] font-medium text-zinc-800">
                      <ClipboardList className="size-4 text-zinc-500" aria-hidden /> Look at your mistakes again
                    </span>
                    <ChevronRight className="size-5 text-zinc-400" aria-hidden />
                  </button>
                </Card>
              )}

            </>
          )}
        </>
      )}

      <CardButton className="flex items-center gap-3 p-4" onClick={() => navigate("/leaderboard")}>
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent-400/20">
          <Trophy className="size-5 text-accent-600" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block font-medium text-zinc-900">Group practice ranks</span>
          <span className="block text-sm text-zinc-600">The best students in our evening practice on Telegram.</span>
        </span>
        <ChevronRight className="size-5 shrink-0 text-zinc-400" aria-hidden />
      </CardButton>
    </div>
  )
}

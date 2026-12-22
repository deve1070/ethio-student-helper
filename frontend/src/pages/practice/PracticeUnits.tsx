import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { ChevronRight, Play, TrendingDown } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { Badge, ErrorBanner, FullPageSpinner, ProgressBar } from "../../components/ui/Primitives"
import { errorMessage, practice, type PracticeUnit } from "../../lib/api"
import { subjectName } from "../../lib/examSections"
import { LEVEL_LABEL, LEVEL_TONE } from "../../lib/levels"
import { useStudyGrade } from "../../lib/studyGrade"

export function PracticeUnitsPage() {
  const { subject = "" } = useParams()
  const { grade, link, isOwnGrade } = useStudyGrade()
  const navigate = useNavigate()
  const [units, setUnits] = useState<PracticeUnit[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    practice
      .units(grade, subject)
      .then((r) => setUnits(r.units))
      .catch((e) => setError(errorMessage(e)))
  }, [grade, subject])

  const weakUnits = units?.filter((u) => u.level === "weak").map((u) => u.unit) ?? []
  const sessionPath = `/practice/${encodeURIComponent(subject)}/session`

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-semibold capitalize text-zinc-900">
        {subjectName(subject)}
        {!isOwnGrade && <span className="normal-case text-zinc-500">{` · Grade ${grade}`}</span>}
      </h2>

      {error && <ErrorBanner message={error} />}
      {!units && !error && <FullPageSpinner />}

      {units && (
        <>
          <CardButton
            tone="brand"
            className="flex items-center gap-3 p-4"
            onClick={() => navigate(link(sessionPath))}
          >
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/15">
              <Play className="size-5" aria-hidden />
            </span>
            <span className="flex-1">
              <span className="block font-semibold">Practise all topics</span>
              <span className="block text-sm text-white/90">We mix questions from every topic and repeat the ones you miss.</span>
            </span>
            <ChevronRight className="size-5 text-white/80" aria-hidden />
          </CardButton>

          {weakUnits.length > 0 && (
            <CardButton
              className="flex items-center gap-3 p-4"
              onClick={() => navigate(link(sessionPath, { units: weakUnits.join("|") }))}
            >
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-red-50">
                <TrendingDown className="size-5 text-red-600" aria-hidden />
              </span>
              <span className="flex-1">
                <span className="block font-medium text-zinc-900">Practise your weak topics</span>
                <span className="block text-sm text-zinc-600">
                  {weakUnits.length === 1 ? "1 topic needs more work" : `${weakUnits.length} topics need more work`}
                </span>
              </span>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          )}

          <h3 className="mt-2 text-[15px] font-semibold text-zinc-900">Or choose one topic</h3>
          <div className="flex flex-col gap-2.5">
            {units.map((u) => (
              <CardButton key={u.unit} className="p-4" onClick={() => navigate(link(sessionPath, { units: u.unit }))}>
                <div className="flex items-center justify-between gap-3">
                  <p className="font-medium text-zinc-900">{u.unit}</p>
                  <Badge tone={LEVEL_TONE[u.level] ?? "neutral"}>{LEVEL_LABEL[u.level] ?? u.level}</Badge>
                </div>
                <p className="mt-1 text-sm text-zinc-600">
                  {u.questions} questions
                  {u.accuracy !== null ? ` · ${Math.round(u.accuracy * 100)}% correct` : ""}
                </p>
                {u.accuracy !== null && <ProgressBar value={u.accuracy * 100} className="mt-2" />}
              </CardButton>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { ChevronRight, Layers } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { CardButton } from "../../components/ui/Card"
import { UnitInsightPanel } from "../../components/esslce/UnitInsightPanel"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce } from "../../lib/api"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"

interface UnitRow {
  grade: number
  unit: string
  questions: number
}
interface SkillRow {
  skill: string
  questions: number
}

export function EsslceUnitsPage() {
  const kind = useExamKind()
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [units, setUnits] = useState<UnitRow[] | null>(null)
  const [skills, setSkills] = useState<SkillRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([esslce.units(kind, subject), esslce.skills(kind, subject)])
      .then(([u, s]) => {
        setUnits(u.units)
        setSkills(s.skills)
      })
      .catch((e) => setError(errorMessage(e)))
  }, [kind, subject])

  const loaded = units !== null && skills !== null
  const empty = loaded && units!.length === 0 && skills!.length === 0

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-semibold capitalize text-zinc-900">{subjectName(subject)}</h2>
      <p className="-mt-2 text-[15px] text-zinc-700">Choose a topic. You get questions on this topic from all past exams.</p>

      {error && <ErrorBanner message={error} />}
      {!loaded && !error && <FullPageSpinner />}
      {empty && (
        <EmptyState
          icon={Layers}
          title="No topics ready yet"
          description="You can still practise questions from every topic."
          action={
            <Button variant="secondary" onClick={() => navigate(`${examPath(kind, subject)}/session?mode=practice`)}>
              <span className="capitalize">{`Practise all ${subjectName(subject)} questions`}</span>
            </Button>
          }
        />
      )}

      {loaded && units!.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {units!.map((u) => (
            <div key={`${u.grade}-${u.unit}`} className="flex flex-col gap-2">
              <CardButton
                onClick={() =>
                  navigate(
                    `${examPath(kind, subject)}/session?mode=practice&unit=${encodeURIComponent(u.unit)}&grade=${u.grade}`,
                  )
                }
                className="flex items-center justify-between p-4"
              >
                <div>
                  <p className="font-medium text-zinc-900">{u.unit}</p>
                  <p className="text-sm text-zinc-600">
                    Grade {u.grade} · {u.questions} question{u.questions === 1 ? "" : "s"}
                  </p>
                </div>
                <ChevronRight className="size-5 text-zinc-400" aria-hidden />
              </CardButton>
              <UnitInsightPanel subject={subject} unit={u.unit} grade={u.grade} />
            </div>
          ))}
        </div>
      )}

      {loaded && skills!.length > 0 && (
        <div className="flex flex-col gap-2.5">
          <div className="mt-2">
            <h3 className="text-[15px] font-semibold text-zinc-900">Question types</h3>
            <p className="text-sm text-zinc-600">For example: reading, grammar, vocabulary.</p>
          </div>
          {skills!.map((s) => (
            <CardButton
              key={s.skill}
              onClick={() =>
                navigate(
                  `${examPath(kind, subject)}/session?mode=practice&skill=${encodeURIComponent(s.skill)}`,
                )
              }
              className="flex items-center justify-between p-4"
            >
              <div>
                <p className="font-medium text-zinc-900">{s.skill}</p>
                <p className="text-sm text-zinc-600">
                  {s.questions} question{s.questions === 1 ? "" : "s"}
                </p>
              </div>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          ))}
        </div>
      )}
    </div>
  )
}

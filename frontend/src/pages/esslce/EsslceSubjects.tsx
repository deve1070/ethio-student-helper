import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ChevronRight, GraduationCap } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { CardButton } from "../../components/ui/Card"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce } from "../../lib/api"
import { EXAM_SECTIONS, examPath, subjectName, useExamKind } from "../../lib/examSections"

export function EsslceSubjectsPage() {
  const kind = useExamKind()
  const navigate = useNavigate()
  const [subjects, setSubjects] = useState<{ subject: string; questions: number }[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .subjects(kind)
      .then((r) => setSubjects(r.subjects))
      .catch((e) => setError(errorMessage(e)))
  }, [kind])

  if (error) return <ErrorBanner message={error} />
  if (!subjects) return <FullPageSpinner />
  if (subjects.length === 0) {
    return (
      <EmptyState
        icon={GraduationCap}
        title={`No ${EXAM_SECTIONS[kind].label.toLowerCase()} ready yet`}
        description="We are adding more exams. Practise with the national exams for now."
        action={
          kind !== "national" ? (
            <Button variant="secondary" onClick={() => navigate("/exams")}>
              Go to national exams
            </Button>
          ) : undefined
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-2.5">
      <h2 className="text-xl font-semibold text-zinc-900">{EXAM_SECTIONS[kind].label}</h2>
      <p className="mb-1 text-[15px] text-zinc-700">{EXAM_SECTIONS[kind].description} Choose a subject.</p>
      {subjects.map((s) => (
        <CardButton
          key={s.subject}
          onClick={() => navigate(examPath(kind, s.subject))}
          className="flex items-center justify-between p-4"
        >
          <div>
            <p className="font-medium capitalize text-zinc-900">{subjectName(s.subject)}</p>
            <p className="text-sm text-zinc-600">{s.questions} questions</p>
          </div>
          <ChevronRight className="size-5 text-zinc-400" aria-hidden />
        </CardButton>
      ))}
    </div>
  )
}

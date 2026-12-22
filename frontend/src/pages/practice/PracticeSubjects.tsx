import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { BookOpenCheck, ChevronRight } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { EmptyState, FullPageSpinner, ErrorBanner } from "../../components/ui/Primitives"
import { GradePicker } from "../../components/ui/GradePicker"
import { errorMessage, practice } from "../../lib/api"
import { subjectName } from "../../lib/examSections"
import { useStudyGrade } from "../../lib/studyGrade"

export function PracticeSubjectsPage() {
  const { grade, setGrade, link } = useStudyGrade()
  const navigate = useNavigate()
  const [subjects, setSubjects] = useState<{ subject: string; questions: number }[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setSubjects(null)
    setError(null)
    practice
      .subjects(grade)
      .then((r) => setSubjects(r.subjects))
      .catch((e) => setError(errorMessage(e)))
  }, [grade])

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[15px] text-zinc-700">Questions about your textbooks, one topic at a time. Choose a subject.</p>
      <GradePicker grade={grade} onChange={setGrade} />

      {error && <ErrorBanner message={error} />}
      {!subjects && !error && <FullPageSpinner />}

      {subjects && subjects.length === 0 && (
        <EmptyState
          icon={BookOpenCheck}
          title="No textbook questions yet"
          description={`There are no textbook questions for Grade ${grade} yet. Try another grade.`}
        />
      )}

      {subjects && subjects.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {subjects.map((s) => (
            <CardButton
              key={s.subject}
              onClick={() => navigate(link(`/practice/${encodeURIComponent(s.subject)}`))}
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
      )}
    </div>
  )
}

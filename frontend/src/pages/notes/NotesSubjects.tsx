import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { BookText, ChevronRight } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { EmptyState, FullPageSpinner, ErrorBanner } from "../../components/ui/Primitives"
import { GradePicker } from "../../components/ui/GradePicker"
import { errorMessage, notes } from "../../lib/api"
import { subjectName } from "../../lib/examSections"
import { useStudyGrade } from "../../lib/studyGrade"

export function NotesSubjectsPage() {
  const { grade, setGrade, link } = useStudyGrade()
  const navigate = useNavigate()
  const [subjects, setSubjects] = useState<string[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setSubjects(null)
    setError(null)
    notes
      .subjects(grade)
      .then((r) => setSubjects(r.subjects))
      .catch((e) => setError(errorMessage(e)))
  }, [grade])

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[15px] text-zinc-700">Short notes for each topic of your textbooks. Choose a subject.</p>
      <GradePicker grade={grade} onChange={setGrade} />

      {error && <ErrorBanner message={error} />}
      {!subjects && !error && <FullPageSpinner />}

      {subjects && subjects.length === 0 && (
        <EmptyState
          icon={BookText}
          title="No study notes yet"
          description={`Notes for Grade ${grade} are not ready yet. Try another grade or check again soon.`}
        />
      )}

      {subjects && subjects.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {subjects.map((s) => (
            <CardButton
              key={s}
              onClick={() => navigate(link(`/notes/${encodeURIComponent(s)}`))}
              className="flex items-center justify-between p-4"
            >
              <p className="font-medium capitalize text-zinc-900">{subjectName(s)}</p>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          ))}
        </div>
      )}
    </div>
  )
}

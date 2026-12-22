import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { BookText, ChevronRight } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, notes } from "../../lib/api"
import { subjectName } from "../../lib/examSections"
import { useStudyGrade } from "../../lib/studyGrade"

export function NotesUnitsPage() {
  const { subject = "" } = useParams()
  const { grade, link, isOwnGrade } = useStudyGrade()
  const navigate = useNavigate()
  const [units, setUnits] = useState<string[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    notes
      .units(grade, subject)
      .then((r) => setUnits(r.units))
      .catch((e) => setError(errorMessage(e)))
  }, [grade, subject])

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-semibold capitalize text-zinc-900">
        {subjectName(subject)}
        {!isOwnGrade && <span className="normal-case text-zinc-500">{` · Grade ${grade}`}</span>}
      </h2>
      <p className="-mt-2 text-[15px] text-zinc-700">Choose a topic.</p>

      {error && <ErrorBanner message={error} />}
      {!units && !error && <FullPageSpinner />}
      {units && units.length === 0 && <EmptyState icon={BookText} title="No topics ready yet" description="Try another subject or check again soon." />}

      {units && units.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {units.map((u) => (
            <CardButton
              key={u}
              onClick={() => navigate(link(`/notes/${encodeURIComponent(subject)}/${encodeURIComponent(u)}`))}
              className="flex items-center justify-between p-4"
            >
              <p className="font-medium text-zinc-900">{u}</p>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          ))}
        </div>
      )}
    </div>
  )
}

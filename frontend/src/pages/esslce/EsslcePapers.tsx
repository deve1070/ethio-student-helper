import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { Clock, FileText } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { CardButton } from "../../components/ui/Card"
import { Badge, EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce, type EsslcePaper } from "../../lib/api"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"

export function EsslcePapersPage() {
  const kind = useExamKind()
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [papers, setPapers] = useState<EsslcePaper[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .papers(kind, subject)
      .then((r) => setPapers(r.papers))
      .catch((e) => setError(errorMessage(e)))
  }, [kind, subject])

  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-xl font-semibold text-zinc-900">
        <span className="capitalize">{subjectName(subject)}</span>: choose an exam
      </h2>

      {error && <ErrorBanner message={error} />}
      {!papers && !error && <FullPageSpinner />}
      {papers && papers.length === 0 && (
        <EmptyState
          icon={FileText}
          title="No full exams ready yet"
          description="You can still practise questions from past exams."
          action={
            <Button variant="secondary" onClick={() => navigate(`${examPath(kind, subject)}/session?mode=practice`)}>
              Practise questions
            </Button>
          }
        />
      )}

      {papers && papers.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {papers.map((p) => (
            <CardButton
              key={p.id}
              className="flex items-center justify-between gap-3 p-4"
              onClick={() => navigate(`${examPath(kind, subject)}/start?paperId=${p.id}`)}
            >
              <div>
                <p className="font-medium text-zinc-900">{p.title}</p>
                <div className="mt-1 flex items-center gap-2 text-sm text-zinc-600">
                  <span>{p.ready_for_students} questions</span>
                  {p.duration_minutes && (
                    <span className="flex items-center gap-1">
                      <Clock className="size-4" aria-hidden /> {p.duration_minutes} minutes
                    </span>
                  )}
                </div>
              </div>
              <Badge tone="brand" className="shrink-0 py-1 text-sm">
                Start exam
              </Badge>
            </CardButton>
          ))}
        </div>
      )}
    </div>
  )
}

import { useEffect, useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { ArrowLeft, Clock, FileText } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { Badge, EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce, type EsslcePaper, type ExamKind } from "../../lib/api"

// Past national exams (EAES), EAES pilot exams and model exams set by education bureaus and schools are kept in
// separate lists; each paper carries its own descriptive title from the backend.
const KIND_LABELS: Record<ExamKind, string> = {
  national: "Past national exams",
  pilot: "Pilot exams",
  model: "Model exams",
}
const KIND_ORDER: ExamKind[] = ["national", "pilot", "model"]

export function EsslcePapersPage() {
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [papers, setPapers] = useState<EsslcePaper[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .papers(subject)
      .then((r) => setPapers(r.papers))
      .catch((e) => setError(errorMessage(e)))
  }, [subject])

  const kinds = KIND_ORDER.filter((k) => papers?.some((p) => p.exam_kind === k))
  const asked = params.get("kind") as ExamKind | null
  const kind: ExamKind = asked && kinds.includes(asked) ? asked : kinds[0] ?? "national"
  const shown = papers?.filter((p) => p.exam_kind === kind) ?? []

  return (
    <div className="flex flex-col gap-4">
      <button
        onClick={() => navigate(`/esslce/${encodeURIComponent(subject)}`)}
        className="flex items-center gap-1.5 text-sm font-medium text-zinc-500 hover:text-zinc-700"
      >
        <ArrowLeft className="size-4" aria-hidden /> Back
      </button>

      {error && <ErrorBanner message={error} />}
      {!papers && !error && <FullPageSpinner />}
      {papers && papers.length === 0 && (
        <EmptyState icon={FileText} title="No papers ready for a mock exam yet" />
      )}

      {kinds.length > 1 && (
        <div role="tablist" className="flex gap-1 rounded-xl bg-zinc-100 p-1">
          {kinds.map((k) => (
            <button
              key={k}
              role="tab"
              aria-selected={k === kind}
              onClick={() => setParams({ kind: k }, { replace: true })}
              className={`flex-1 rounded-lg px-2 py-1.5 text-sm font-medium ${
                k === kind ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500 hover:text-zinc-700"
              }`}
            >
              {KIND_LABELS[k]}
            </button>
          ))}
        </div>
      )}

      {papers && papers.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {shown.map((p) => (
            <CardButton
              key={p.id}
              className="flex items-center justify-between p-4"
              onClick={() =>
                navigate(`/esslce/${encodeURIComponent(subject)}/start?paperId=${p.id}`)
              }
            >
              <div>
                <p className="font-medium text-zinc-900">{p.title}</p>
                <div className="mt-1 flex items-center gap-2 text-sm text-zinc-500">
                  <span>{p.ready_for_students} questions</span>
                  {p.duration_minutes && (
                    <span className="flex items-center gap-1">
                      <Clock className="size-3.5" aria-hidden /> {p.duration_minutes} min
                    </span>
                  )}
                </div>
              </div>
              <Badge tone="brand">Start</Badge>
            </CardButton>
          ))}
        </div>
      )}
    </div>
  )
}

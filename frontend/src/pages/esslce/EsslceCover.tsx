import { useEffect, useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { FileText } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { MathText } from "../../components/ui/MathText"
import { errorMessage, esslce, type EsslceExamCover } from "../../lib/api"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"

// The page before a full past exam: what the student needs to know before starting (how many questions, the time
// when the paper has one, that answers can be changed, that leaving loses them), then the paper's own printed
// directions. The printed covers only ever show "BOOKLET CODE: 00" / "TIME ALLOWED: 00" as unfilled placeholders,
// so no booklet code is shown, and a time only when the paper's record has one.
export function EsslceCoverPage() {
  const kind = useExamKind()
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const paperId = params.get("paperId") ? Number(params.get("paperId")) : undefined

  const [cover, setCover] = useState<EsslceExamCover | null>(null)
  // undefined until the paper list has answered: Begin waits for it, so the clock is never skipped by accident
  const [minutes, setMinutes] = useState<number | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!paperId) {
      setError("No paper selected.")
      return
    }
    esslce
      .paperCover(paperId)
      .then(setCover)
      .catch((e) => setError(errorMessage(e)))
    // the time limit of this paper, when it has one, starts the exam clock
    esslce
      .papers(kind, subject)
      .then((r) => setMinutes(r.papers.find((p) => p.id === paperId)?.duration_minutes ?? null))
      .catch(() => setMinutes(null))
  }, [paperId, kind, subject])

  return (
    <div className="flex flex-col gap-4">
      {error && <ErrorBanner message={error} />}
      {!cover && !error && <FullPageSpinner />}

      {cover && (
        <>
          <Card className="flex flex-col gap-3 p-5">
            <div className="flex items-center gap-3">
              <FileText className="size-6 shrink-0 text-brand-600" aria-hidden />
              <div>
                <p className="text-lg font-semibold capitalize text-zinc-900">{subjectName(subject)}</p>
                <p className="text-sm text-zinc-600">{cover.title}</p>
              </div>
            </div>
            <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[15px] leading-relaxed text-zinc-700">
              <li>
                <span className="font-semibold text-zinc-900">{cover.item_count} questions</span>
                {minutes ? (
                  <>
                    {" "}in <span className="font-semibold text-zinc-900">{minutes} minutes</span>. The clock starts when you press Begin.
                  </>
                ) : minutes === null ? (
                  ". There is no time limit."
                ) : (
                  "."
                )}
              </li>
              <li>You can go back and change your answers before you submit.</li>
              <li>Your score shows when you press Submit.</li>
              <li>If you leave before you submit, your answers are lost.</li>
            </ul>
          </Card>

          {cover.sections.length > 0 && (
            <Card className="flex flex-col gap-3 p-5">
              <p className="text-[15px] font-semibold text-zinc-900">Instructions from the exam paper</p>
              {cover.sections.map((s, i) => (
                <p key={i} className="text-[15px] leading-relaxed text-zinc-700">
                  <MathText text={s} />
                </p>
              ))}
            </Card>
          )}

          <Button
            variant="primary"
            fullWidth
            size="lg"
            loading={minutes === undefined}
            onClick={() =>
              navigate(`${examPath(kind, subject)}/session?mode=exam&paperId=${cover.paper_id}${minutes ? `&minutes=${minutes}` : ""}`)
            }
          >
            Begin exam
          </Button>
        </>
      )}
    </div>
  )
}

import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { ChevronRight, ClipboardList, Layers, ListChecks, Target, TrendingDown } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce, type EsslceProgress } from "../../lib/api"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"

// One main choice (practise questions with the answer shown straight away) and two smaller ones (a full past exam,
// one topic). The quick level test is offered only to a student who has not answered anything here yet.
export function EsslceModePickerPage() {
  const kind = useExamKind()
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [progress, setProgress] = useState<EsslceProgress | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .progress(kind, subject)
      .then(setProgress)
      .catch((e) => setError(errorMessage(e)))
  }, [kind, subject])

  const rec = progress?.recommendation
  const recLabel = rec ? (rec.kind === "unit" ? rec.unit : rec.skill) : null
  const wrong = progress ? progress.attempted - progress.correct : 0
  const base = examPath(kind, subject)

  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-xl font-semibold capitalize text-zinc-900">{subjectName(subject)}</h2>

      {error && <ErrorBanner message={error} />}
      {!progress && !error && <FullPageSpinner />}

      {progress && (
        <>
          {progress.attempted > 0 && (
            <p className="text-[15px] text-zinc-700">
              You got {progress.correct} of {progress.attempted} right.
              {recLabel ? (
                <>
                  {" "}Your weakest topic: <span className="font-medium text-zinc-900">{recLabel}</span>.
                </>
              ) : null}
            </p>
          )}

          {progress.attempted === 0 && (
            <CardButton tone="accent" className="flex items-center gap-3 p-4" onClick={() => navigate(`${base}/session?mode=diagnostic`)}>
              <IconBubble icon={Target} tone="accent" />
              <div className="flex-1">
                <p className="font-medium text-zinc-900">New here? Take a quick level test</p>
                <p className="text-sm text-zinc-700">15 questions from every topic, to see where you stand.</p>
              </div>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          )}

          <CardButton
            tone="brand"
            className="flex items-center gap-4 p-5"
            onClick={() => navigate(`${base}/session?mode=practice`)}
          >
            <span className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-white/15">
              <ListChecks className="size-6" aria-hidden />
            </span>
            <div className="flex-1">
              <p className="text-lg font-semibold">Practise questions</p>
              <p className="text-sm text-white/90">10 questions, one at a time. You see the right answer straight away.</p>
            </div>
            <ChevronRight className="size-5 text-white/80" aria-hidden />
          </CardButton>

          {wrong > 0 && (
            <CardButton className="flex items-center gap-4 p-4" onClick={() => navigate(`${base}/session?mode=practice&incorrectOnly=1`)}>
              <IconBubble icon={TrendingDown} tone="danger" />
              <div className="flex-1">
                <p className="font-medium text-zinc-900">Practise the ones you got wrong</p>
                <p className="text-sm text-zinc-600">Only the questions you got wrong before.</p>
              </div>
              <ChevronRight className="size-5 text-zinc-400" aria-hidden />
            </CardButton>
          )}

          <CardButton className="flex items-center gap-4 p-4" onClick={() => navigate(`${base}/papers`)}>
            <IconBubble icon={ClipboardList} tone="zinc" />
            <div className="flex-1">
              <p className="font-medium text-zinc-900">Take a full past exam</p>
              <p className="text-sm text-zinc-600">All the questions of one past exam, like the real one. You see your score when you submit.</p>
            </div>
            <ChevronRight className="size-5 text-zinc-400" aria-hidden />
          </CardButton>

          <CardButton className="flex items-center gap-4 p-4" onClick={() => navigate(`${base}/units`)}>
            <IconBubble icon={Layers} tone="zinc" />
            <div className="flex-1">
              <p className="font-medium text-zinc-900">Practise one topic</p>
              <p className="text-sm text-zinc-600">Choose a topic. You get questions on it from all past exams.</p>
            </div>
            <ChevronRight className="size-5 text-zinc-400" aria-hidden />
          </CardButton>
        </>
      )}
    </div>
  )
}

function IconBubble({ icon: Icon, tone }: { icon: typeof ListChecks; tone: "danger" | "zinc" | "accent" }) {
  const tones: Record<string, string> = {
    danger: "bg-red-100 text-red-600",
    zinc: "bg-zinc-100 text-zinc-700",
    accent: "bg-accent-400/20 text-accent-600",
  }
  return (
    <div className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${tones[tone]}`}>
      <Icon className="size-5" aria-hidden />
    </div>
  )
}

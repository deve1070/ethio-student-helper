import { useState } from "react"
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom"
import clsx from "clsx"
import { Check, ChevronDown, Minus, PartyPopper, X } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { ProgressBar } from "../../components/ui/Primitives"
import { MathText } from "../../components/ui/MathText"
import { OptionList } from "../../components/question/OptionList"
import { PrintedIssueNote } from "../../components/question/PrintedIssueNote"
import { ElaboratePanel } from "../../components/esslce/ElaboratePanel"
import { JoinTelegramButton } from "../../components/promo/PromoButtons"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"

export interface ExamResultItem {
  itemNo: number
  questionId: number
  chosenIndex: number
  isCorrect: boolean
  correctIndices: number[]
  answerNote: string | null
  explanation: string | null
  unit: string | null
  skill: string | null
}

/** One question of the finished session, kept for the review on this page (its picture is not kept). */
export interface ReviewQuestion {
  id: number
  itemNo: number
  stem: string
  options: string[]
  hasPicture: boolean
}

interface LocationState {
  mode: string
  subject: string
  results: ExamResultItem[]
  questions?: ReviewQuestion[]
  /** questions in the session: an unanswered exam question counts as wrong */
  total?: number
  timeUp?: boolean
}

const TITLES: Record<string, string> = {
  practice: "Practice set finished",
  exam: "Exam finished",
  diagnostic: "Level test finished",
}

export function EsslceSummaryPage() {
  const kind = useExamKind()
  const { subject: subjectParam = "" } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const state = location.state as LocationState | null
  const [open, setOpen] = useState<number | null>(null)

  if (!state) return <Navigate to={examPath(kind, subjectParam)} replace />

  const { mode, subject, results, timeUp } = state
  const total = Math.max(state.total ?? 0, results.length)
  const correct = results.filter((r) => r.isCorrect).length
  const wrong = results.length - correct
  const pct = total ? Math.round((correct / total) * 100) : 0
  const byId = new Map(results.map((r) => [r.questionId, r]))
  // every question of the session in order, answered or not; an older history entry may carry only the results
  const rows = state.questions?.length
    ? state.questions.map((q) => ({ question: q, result: byId.get(q.id) ?? null }))
    : results.map((r) => ({ question: null, result: r }))
  const base = examPath(kind, subject)

  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col items-center gap-2 p-6 text-center">
        <div className="flex size-12 items-center justify-center rounded-full bg-brand-100">
          <PartyPopper className="size-6 text-brand-700" aria-hidden />
        </div>
        {timeUp && <p className="text-[15px] font-semibold text-red-700">Time is up</p>}
        <p className="text-sm font-medium text-zinc-600">{TITLES[mode] ?? TITLES.practice}</p>
        <p className="text-2xl font-semibold text-zinc-900">
          {correct} / {total}
        </p>
        <p className="text-[15px] text-zinc-700">
          You got {correct} of {total} right ({pct}%).
        </p>
        {total > results.length && (
          <p className="text-sm text-zinc-600">{total - results.length} not answered (counted as wrong)</p>
        )}
        <ProgressBar value={pct} className="mt-2 w-full" />
      </Card>

      {mode === "diagnostic" && (
        <p className="text-[15px] text-zinc-700">
          This test had a few questions from every topic. That is not enough to know your weak topics yet. Keep
          practising and your progress page will show them.
        </p>
      )}

      <div className="flex flex-col gap-2">
        {wrong > 0 && (
          <Button fullWidth onClick={() => navigate(`${base}/session?mode=practice&incorrectOnly=1`)}>
            Practise the ones I got wrong
          </Button>
        )}
        <Button fullWidth variant="secondary" onClick={() => navigate(base)}>
          <span className="capitalize">{`Back to ${subjectName(subject)}`}</span>
        </Button>
      </div>

      <JoinTelegramButton hint="Compete with other students tonight." />

      <div className="flex flex-col gap-1.5">
        <h3 className="text-[15px] font-semibold text-zinc-900">Your answers</h3>
        <p className="text-sm text-zinc-600">Tap a question to see it again with the right answer.</p>
        {rows.map(({ question, result }, i) => {
          const key = question?.id ?? result!.questionId
          const itemNo = question?.itemNo ?? result!.itemNo
          const isOpen = open === key
          const canOpen = !!question
          return (
            <div key={key} className="overflow-hidden rounded-xl border border-zinc-200 bg-white">
              <button
                onClick={() => canOpen && setOpen(isOpen ? null : key)}
                aria-expanded={canOpen ? isOpen : undefined}
                className="flex min-h-12 w-full items-center gap-3 px-3 py-2 text-left"
              >
                <span
                  className={clsx(
                    "flex size-7 shrink-0 items-center justify-center rounded-full",
                    !result ? "bg-zinc-100 text-zinc-500" : result.isCorrect ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-600",
                  )}
                >
                  {!result ? <Minus className="size-4" aria-hidden /> : result.isCorrect ? <Check className="size-4" aria-hidden /> : <X className="size-4" aria-hidden />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[15px] text-zinc-900">
                    Question {itemNo || i + 1}
                    <span className="text-zinc-600">{!result ? " · not answered" : result.isCorrect ? " · right" : " · wrong"}</span>
                  </span>
                  {result && (result.unit || result.skill) && (
                    <span className="block truncate text-sm text-zinc-600">{result.unit ?? result.skill}</span>
                  )}
                </span>
                {canOpen && <ChevronDown className={clsx("size-5 shrink-0 text-zinc-400 transition-transform", isOpen && "rotate-180")} aria-hidden />}
              </button>
              {isOpen && question && (
                <div className="flex flex-col gap-3 border-t border-zinc-100 p-3">
                  {question.hasPicture && <p className="text-sm text-zinc-600">This question has a picture in the exam.</p>}
                  <div className="whitespace-pre-line text-[15px] leading-relaxed text-zinc-900">
                    <MathText text={question.stem} />
                  </div>
                  <OptionList
                    options={question.options}
                    selected={result?.chosenIndex ?? null}
                    correctIndices={result?.correctIndices}
                    revealAnswer={!!result}
                    onSelect={() => {}}
                    disabled
                  />
                  {!result && <p className="text-sm text-zinc-600">You did not answer this question.</p>}
                  {result?.answerNote && <PrintedIssueNote note={result.answerNote} />}
                  {result?.explanation && (
                    <p className="text-[15px] leading-relaxed text-zinc-700">
                      <MathText text={result.explanation} />
                    </p>
                  )}
                  {result && (
                    <div>
                      <ElaboratePanel questionId={question.id} />
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

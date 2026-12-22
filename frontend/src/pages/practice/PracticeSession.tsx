import { useCallback, useEffect, useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { ArrowRight, BookMarked, CheckCircle2, PartyPopper, XCircle } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { MathText } from "../../components/ui/MathText"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { AnswerError } from "../../components/question/AnswerError"
import { OptionList } from "../../components/question/OptionList"
import { WhyWrongNote } from "../../components/question/WhyWrongNote"
import { errorMessage, practice, type PracticeAnswer, type PracticeQuestion } from "../../lib/api"
import { useStudyGrade } from "../../lib/studyGrade"

const BATCH_SIZE = 5

export function PracticeSessionPage() {
  const { subject = "" } = useParams()
  const { grade, link } = useStudyGrade()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const units = params.get("units")?.split("|")

  const [questions, setQuestions] = useState<PracticeQuestion[] | null>(null)
  const [index, setIndex] = useState(0)
  const [selected, setSelected] = useState<number | null>(null)
  const [feedback, setFeedback] = useState<PracticeAnswer | null>(null)
  const [score, setScore] = useState({ correct: 0, total: 0 })
  const [finished, setFinished] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // a failed answer is shown under the options, where the student is looking, with a button that sends it again
  const [answerError, setAnswerError] = useState<{ message: string; choice: number } | null>(null)
  const [loading, setLoading] = useState(false)

  const loadBatch = useCallback(() => {
    setQuestions(null)
    setError(null)
    setAnswerError(null)
    setIndex(0)
    setSelected(null)
    setFeedback(null)
    practice
      .next(grade, subject, BATCH_SIZE, units)
      .then((r) => setQuestions(r.questions))
      .catch((e) => setError(errorMessage(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [grade, subject])

  useEffect(loadBatch, [loadBatch])

  async function chooseOption(i: number) {
    if (!questions) return
    setSelected(i)
    setAnswerError(null)
    setLoading(true)
    try {
      const res = await practice.answer(questions[index].id, i)
      setFeedback(res)
      setScore((s) => ({ correct: s.correct + (res.is_correct ? 1 : 0), total: s.total + 1 }))
    } catch (e) {
      setSelected(null) // the answer did not count, so the options open again
      setAnswerError({ message: errorMessage(e), choice: i })
    } finally {
      setLoading(false)
    }
  }

  function next() {
    if (!questions) return
    if (index + 1 < questions.length) {
      setIndex(index + 1)
      setSelected(null)
      setFeedback(null)
    } else {
      loadBatch()
    }
  }

  function practiseAgain() {
    setScore({ correct: 0, total: 0 })
    setFinished(false)
    loadBatch()
  }

  const topicsPath = link(`/practice/${encodeURIComponent(subject)}`)

  if (finished) {
    return (
      <Card className="flex flex-col items-center gap-3 p-6 text-center">
        <div className="flex size-12 items-center justify-center rounded-full bg-brand-100">
          <PartyPopper className="size-6 text-brand-700" aria-hidden />
        </div>
        <p className="text-2xl font-semibold text-zinc-900">
          {score.correct} / {score.total}
        </p>
        <p className="text-[15px] text-zinc-700">
          You got {score.correct} of {score.total} correct.
        </p>
        <div className="mt-2 flex w-full flex-col gap-2">
          <Button fullWidth onClick={practiseAgain}>
            Practise again
          </Button>
          <Button fullWidth variant="secondary" onClick={() => navigate(topicsPath)}>
            Back to topics
          </Button>
        </div>
      </Card>
    )
  }

  const current = questions?.[index]

  return (
    <div className="flex flex-col gap-4">
      {error && <ErrorBanner message={error} />}
      {!questions && !error && <FullPageSpinner />}

      {questions && questions.length === 0 && (
        <EmptyState
          icon={CheckCircle2}
          title="No questions here yet"
          description="Try another topic. More questions are added often."
          action={
            <Button variant="secondary" onClick={() => navigate(topicsPath)}>
              Choose another topic
            </Button>
          }
        />
      )}

      {current && (
        <>
          <div className="flex items-center justify-between text-sm text-zinc-600">
            <p className="font-medium">
              Question {index + 1} of {questions!.length}
            </p>
            {score.total > 0 && (
              <p className="font-medium">
                {score.correct} of {score.total} correct
              </p>
            )}
          </div>
          <Card className="p-5">
            <div className="text-[17px] leading-relaxed text-zinc-900">
              <MathText text={current.question} />
            </div>
          </Card>

          <OptionList
            options={current.options}
            selected={selected}
            correctIndices={feedback ? [feedback.correct_index] : undefined}
            onSelect={chooseOption}
            disabled={loading}
          />

          {answerError && (
            <AnswerError message={answerError.message} onRetry={() => chooseOption(answerError.choice)} retrying={loading} />
          )}

          {feedback && (
            <Card className="flex flex-col gap-3 p-4">
              <p
                className={
                  "flex items-center gap-2 text-base font-semibold " +
                  (feedback.is_correct ? "text-emerald-700" : "text-red-700")
                }
              >
                {feedback.is_correct ? (
                  <CheckCircle2 className="size-5" aria-hidden />
                ) : (
                  <XCircle className="size-5" aria-hidden />
                )}
                {feedback.is_correct ? "Correct" : "Wrong"}
              </p>
              <p className="text-[15px] leading-relaxed text-zinc-700">
                <MathText text={feedback.explanation} />
              </p>
              {!feedback.is_correct && selected !== null && (
                <WhyWrongNote
                  key={`${current.id}-${selected}`}
                  chosenIndex={selected}
                  initial={feedback.why_wrong}
                  load={() => practice.whyWrong(current.id, selected)}
                  autoLoad
                />
              )}
              {feedback.supporting_quote && (
                <div className="rounded-lg bg-zinc-50 p-3 text-[15px] leading-relaxed text-zinc-700">
                  <p className="mb-1 text-sm font-semibold text-zinc-800">From your textbook:</p>
                  <MathText text={feedback.supporting_quote} />
                </div>
              )}
              <p className="flex items-center gap-1.5 text-sm text-zinc-600">
                <BookMarked className="size-4 shrink-0" aria-hidden />
                {feedback.citation.textbook}
                {feedback.citation.unit ? ` - ${feedback.citation.unit}` : ""}
                {feedback.citation.page ? `, page ${feedback.citation.page}` : ""}
              </p>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => setFinished(true)}>
                  Finish
                </Button>
                <Button onClick={next} fullWidth>
                  {index + 1 < questions!.length ? "Next question" : `Next ${BATCH_SIZE} questions`}
                  <ArrowRight className="size-4" aria-hidden />
                </Button>
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  )
}

import { useCallback, useEffect, useRef, useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { CheckCircle2, XCircle } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { ConfirmDialog } from "../../components/ui/ConfirmDialog"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { AnswerError } from "../../components/question/AnswerError"
import { OptionList } from "../../components/question/OptionList"
import { WhyWrongNote } from "../../components/question/WhyWrongNote"
import { PrintedIssueNote } from "../../components/question/PrintedIssueNote"
import { ExamLayout } from "../../components/esslce/ExamLayout"
import { ElaboratePanel } from "../../components/esslce/ElaboratePanel"
import { AskChatPanel } from "../../components/esslce/AskChatPanel"
import { ReadingPassage } from "../../components/esslce/ReadingPassage"
import { MathText } from "../../components/ui/MathText"
import { errorMessage, esslce, type EsslceAnswer, type EsslceMode, type EsslceQuestion } from "../../lib/api"
import { examPath, subjectName, useExamKind } from "../../lib/examSections"
import type { ExamResultItem, ReviewQuestion } from "./EsslceSummary"

export function EsslceSessionPage() {
  const kind = useExamKind()
  const { subject = "" } = useParams()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const mode = (params.get("mode") as EsslceMode) || "practice"
  const paperId = params.get("paperId") ? Number(params.get("paperId")) : undefined
  const incorrectOnly = params.get("incorrectOnly") === "1"
  const reviewDue = params.get("review") === "1"
  const unit = params.get("unit") || undefined
  const skill = params.get("skill") || undefined
  const unitGrade = params.get("grade") ? Number(params.get("grade")) : undefined
  const immediateFeedback = mode === "practice"
  const minutes = params.get("minutes") ? Number(params.get("minutes")) : null

  const [questions, setQuestions] = useState<EsslceQuestion[] | null>(null)
  const [index, setIndex] = useState(0)
  const [selected, setSelected] = useState<number | null>(null) // immediate-feedback (practice) mode only
  const [feedback, setFeedback] = useState<EsslceAnswer | null>(null) // practice mode only
  const [answers, setAnswers] = useState<Record<number, number>>({}) // exam/diagnostic: question index -> chosen option
  const [flagged, setFlagged] = useState<Set<number>>(new Set())
  const [error, setError] = useState<string | null>(null)
  // a failed answer is shown under the options, where the student is looking, with a button that sends it again
  const [answerError, setAnswerError] = useState<{ message: string; choice: number } | null>(null)
  const [dialog, setDialog] = useState<"submit" | "exit" | null>(null)
  const [loading, setLoading] = useState(false)
  // keyed by question_id, not appended - revisiting and changing an answer updates in place instead of
  // leaving a stale duplicate the final summary would double-count.
  const results = useRef<Map<number, ExamResultItem>>(new Map())
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null)

  const load = useCallback(() => {
    setQuestions(null)
    setError(null)
    setAnswerError(null)
    setIndex(0)
    setSelected(null)
    setFeedback(null)
    setAnswers({})
    setFlagged(new Set())
    results.current = new Map()

    const request =
      mode === "diagnostic"
        ? esslce.diagnostic(kind, subject)
        : paperId
          ? esslce.next({ kind, subject, paper_id: paperId })
          : esslce.next({ kind,
              subject,
              incorrect_only: incorrectOnly,
              review_due: reviewDue,
              unit,
              skill,
              grade: unitGrade,
              count: 10,
            })

    request.then((r) => setQuestions(r.questions)).catch((e) => setError(errorMessage(e)))
  }, [kind, subject, mode, paperId, incorrectOnly, reviewDue, unit, skill, unitGrade])

  useEffect(load, [load])

  // the exam clock starts once the questions are on screen
  const examStarted = !immediateFeedback && !!questions && questions.length > 0
  useEffect(() => {
    if (!examStarted || !minutes) return
    setSecondsLeft(minutes * 60)
    const timer = window.setInterval(() => setSecondsLeft((s) => (s === null ? s : s - 1)), 1000)
    return () => window.clearInterval(timer)
  }, [examStarted, minutes])

  // closing or reloading the tab during an exam asks first: the answers would be lost
  useEffect(() => {
    if (!examStarted) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [examStarted])

  // The phone's back button during an exam asks first too. The app's router cannot block it, so one extra history
  // entry (marked examGuard) sits on top of the exam page: Back removes that entry instead of leaving the page,
  // this handler puts it back and opens the "Leave the exam?" question. Leaving on purpose (Exit, Submit, time up)
  // first removes the extra entry and then moves on, so the history is the same as without it.
  const leaving = useRef<(() => void) | null>(null)
  useEffect(() => {
    if (!examStarted) return
    if (!window.history.state?.examGuard) window.history.pushState({ ...window.history.state, examGuard: true }, "")
    const onPop = () => {
      const go = leaving.current
      if (go) {
        leaving.current = null
        go()
        return
      }
      window.history.pushState({ ...window.history.state, examGuard: true }, "")
      setDialog("exit")
    }
    window.addEventListener("popstate", onPop)
    return () => window.removeEventListener("popstate", onPop)
  }, [examStarted])

  function leaveThen(go: () => void) {
    if (window.history.state?.examGuard) {
      leaving.current = go
      window.history.back()
    } else {
      go()
    }
  }

  function finish(timeUp = false) {
    const ordered = questions
      ? questions.map((q) => results.current.get(q.id)).filter((r): r is ExamResultItem => !!r)
      : []
    // the questions themselves go to the results page too, for the review of each one; pictures stay behind,
    // since the browser keeps this in its history and they are large
    const review: ReviewQuestion[] = (questions ?? []).map((q) => ({
      id: q.id,
      itemNo: q.item_no,
      stem: q.stem,
      options: q.options,
      hasPicture: !!q.diagram_image_base64,
    }))
    leaveThen(() =>
      navigate(`${examPath(kind, subject)}/summary`, {
        state: { mode, subject, results: ordered, questions: review, total: questions?.length ?? ordered.length, timeUp },
        replace: true,
      }),
    )
  }

  async function chooseOption(i: number) {
    if (!questions) return
    const q = questions[index]
    const previous = answers[index]
    setLoading(true)
    setAnswerError(null)
    if (immediateFeedback) setSelected(i)
    else setAnswers((a) => ({ ...a, [index]: i }))
    try {
      const res = await esslce.answer(q.id, i, mode)
      results.current.set(q.id, {
        itemNo: q.item_no,
        questionId: q.id,
        chosenIndex: i,
        isCorrect: res.is_correct,
        correctIndices: res.correct_indices,
        answerNote: res.answer_note,
        explanation: res.explanation,
        unit: q.unit,
        skill: q.skill,
      })
      // exam/diagnostic: the student moves on with Next or the question grid, as in the national online exam
      if (immediateFeedback) setFeedback(res)
    } catch (e) {
      // the answer did not count: practice opens the options again, the exam shows the earlier choice again
      if (immediateFeedback) setSelected(null)
      else
        setAnswers((a) => {
          const next = { ...a }
          if (previous === undefined) delete next[index]
          else next[index] = previous
          return next
        })
      setAnswerError({ message: errorMessage(e), choice: i })
    } finally {
      setLoading(false)
    }
  }

  function advance() {
    // practice mode only - the "Next question" button shown after feedback
    if (!questions) return
    if (index + 1 < questions.length) {
      setIndex((n) => n + 1)
      setSelected(null)
      setFeedback(null)
      setAnswerError(null)
    } else {
      finish()
    }
  }

  function toggleFlag() {
    setFlagged((f) => {
      const next = new Set(f)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  const unanswered = questions ? questions.length - Object.keys(answers).length : 0

  useEffect(() => {
    if (secondsLeft !== null && secondsLeft <= 0) finish(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once, the moment the time is up
  }, [secondsLeft !== null && secondsLeft <= 0])

  const backTo = examPath(kind, subject)
  const current = questions?.[index]
  const filtered = !!(paperId || incorrectOnly || reviewDue || unit || skill || mode !== "practice")

  return (
    <div className="flex flex-col gap-4">
      {questions && questions.length > 0 && immediateFeedback && (
        <div className="flex items-center justify-between gap-3 text-sm text-zinc-600">
          <p className="min-w-0 truncate">
            {unit || skill ? (
              <>
                Topic: <span className="font-medium text-zinc-900">{unit ?? skill}</span>
              </>
            ) : (
              <span className="capitalize">{subjectName(subject)}</span>
            )}
          </p>
          <p className="shrink-0 font-medium">
            Question {index + 1} of {questions.length}
          </p>
        </div>
      )}

      {error && <ErrorBanner message={error} />}
      {!questions && !error && <FullPageSpinner />}
      {questions && questions.length === 0 && (
        <EmptyState
          icon={CheckCircle2}
          title="No questions for this choice yet"
          description={incorrectOnly || reviewDue ? "You have no wrong answers to practise here. Well done." : "Try another choice."}
          action={
            filtered ? (
              <Button variant="secondary" onClick={() => navigate(`${backTo}/session?mode=practice`)}>
                <span className="capitalize">{`Practise all ${subjectName(subject)} questions`}</span>
              </Button>
            ) : (
              <Button variant="secondary" onClick={() => navigate(backTo)}>
                Back
              </Button>
            )
          }
        />
      )}

      {questions && questions.length > 0 && current && immediateFeedback && (
        <>
          <Card className="flex flex-col gap-3 p-5">
            <QuestionBody question={current} />
          </Card>

          <OptionList
            options={current.options}
            selected={selected}
            correctIndices={feedback?.correct_indices}
            onSelect={chooseOption}
            disabled={loading}
          />

          {answerError && (
            <AnswerError message={answerError.message} onRetry={() => chooseOption(answerError.choice)} retrying={loading} />
          )}

          {immediateFeedback && feedback && (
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
              {feedback.answer_note && <PrintedIssueNote note={feedback.answer_note} />}
              {feedback.explanation && (
                <p className="text-[15px] leading-relaxed text-zinc-700">
                  <MathText text={feedback.explanation} />
                </p>
              )}
              {!feedback.is_correct && !feedback.answer_note && selected !== null && (
                <WhyWrongNote
                  key={`${current.id}-${selected}`}
                  chosenIndex={selected}
                  initial={feedback.why_wrong}
                  load={() => esslce.whyWrong(current.id, selected)}
                  autoLoad
                />
              )}
              <div className="flex flex-wrap gap-2">
                <ElaboratePanel questionId={current.id} />
                <AskChatPanel questionId={current.id} />
              </div>
              <Button onClick={advance} fullWidth>
                {index + 1 < questions.length ? "Next question" : "Finish"}
              </Button>
            </Card>
          )}
        </>
      )}

      {questions && questions.length > 0 && current && !immediateFeedback && (
        <ExamLayout
          title={`${subjectName(subject)} · ${current.paper_title}`}
          count={questions.length}
          currentIndex={index}
          answered={new Set(Object.keys(answers).map(Number))}
          flagged={flagged}
          secondsLeft={secondsLeft}
          onJump={(i) => setIndex(Math.max(0, Math.min(questions.length - 1, i)))}
          onToggleFlag={toggleFlag}
          onSubmit={() => setDialog("submit")}
          onExit={() => setDialog("exit")}
        >
          <div className="flex flex-col gap-3 rounded-2xl border border-zinc-200 bg-white p-5">
            <QuestionBody question={current} />
          </div>
          <OptionList
            options={current.options}
            selected={answers[index] ?? null}
            onSelect={chooseOption}
            disabled={loading}
            revealAnswer={false}
            lockOnAnswer={false}
          />
          {answerError && (
            <AnswerError message={answerError.message} onRetry={() => chooseOption(answerError.choice)} retrying={loading} />
          )}
        </ExamLayout>
      )}

      {dialog === "submit" && (
        <ConfirmDialog
          title="Submit the exam?"
          message={
            unanswered > 0
              ? `You have not answered ${unanswered} ${unanswered === 1 ? "question" : "questions"}. Unanswered questions count as wrong.`
              : "You will see your score."
          }
          stayLabel="Go back to the exam"
          goLabel="Submit"
          onStay={() => setDialog(null)}
          onGo={() => {
            setDialog(null)
            finish()
          }}
        />
      )}
      {dialog === "exit" && (
        <ConfirmDialog
          title="Leave the exam?"
          message="Your answers will be lost."
          stayLabel="Stay in the exam"
          goLabel="Leave"
          danger
          onStay={() => setDialog(null)}
          onGo={() => {
            setDialog(null)
            leaveThen(() => navigate(backTo, { replace: true }))
          }}
        />
      )}
    </div>
  )
}

/** The directions, passage, figure and text of one question; the same in practice and in the exam. */
function QuestionBody({ question }: { question: EsslceQuestion }) {
  return (
    <>
      {question.section && (
        <p className="rounded-lg bg-amber-50 p-3 text-sm leading-relaxed text-amber-900">
          <MathText text={question.section} />
        </p>
      )}
      {question.passage_text && (
        <ReadingPassage title={question.passage_title} text={question.passage_text} />
      )}
      {question.diagram_image_base64 && (
        <img
          src={`data:image/jpeg;base64,${question.diagram_image_base64}`}
          alt={`Question ${question.item_no}`}
          className="rounded-lg border border-zinc-100"
        />
      )}
      <p className="text-sm text-zinc-600">
        {question.paper_title}{question.booklet_code ? ` · Booklet ${question.booklet_code}` : ""}
      </p>
      {/* a div, not a p: a stem may hold a table; pre-line keeps a dialogue's turns on their own lines */}
      <div className="whitespace-pre-line text-[17px] leading-relaxed text-zinc-900">
        <span className="mr-1.5 text-zinc-500">{question.item_no}.</span>
        <MathText text={question.stem} />
      </div>
    </>
  )
}

import { useCallback, useEffect, useState, type ReactNode } from "react"
import clsx from "clsx"
import { CalendarDays, Flame, Trophy } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { EmptyState, FullPageSpinner, SectionHeading } from "../../components/ui/Primitives"
import { GetPremiumButton, JoinTelegramButton } from "../../components/promo/PromoButtons"
import { useAuth } from "../../lib/auth"
import {
  type ChallengeLeaderboard,
  type ConsistencyLeaderboardEntry,
  type WeeklyLeaderboardEntry,
  errorMessage,
  massChallenge,
} from "../../lib/api"
import { subjectName } from "../../lib/examSections"

const MEDALS = ["🥇", "🥈", "🥉"]
const STREAM_NAMES: Record<string, string> = {
  natural_science: "Natural stream",
  social_science: "Social stream",
}

function RankRow({
  rank,
  name,
  primary,
  secondary,
  isMe,
}: {
  rank: number
  name: string
  primary: string
  secondary: string
  isMe: boolean
}) {
  return (
    <div className={clsx("flex items-center justify-between gap-3 border-b border-zinc-100 px-4 py-3 last:border-0", isMe && "bg-brand-50")}>
      <div className="flex min-w-0 items-center gap-3">
        <span className="w-6 shrink-0 text-center text-sm font-medium text-zinc-600">{MEDALS[rank] ?? rank + 1}</span>
        <p className="min-w-0 truncate font-medium text-zinc-900">
          {name}
          {isMe && <span className="text-brand-700"> (you)</span>}
        </p>
      </div>
      <div className="shrink-0 text-right">
        <p className="font-semibold text-zinc-900">{primary}</p>
        <p className="text-sm text-zinc-600">{secondary}</p>
      </div>
    </div>
  )
}

type DayBoard = ChallengeLeaderboard & { stream: string }

/** One list that loads by itself: a failed request shows "Couldn't load" with a Try again button in its own place,
 * and the other lists stay on screen. */
function useSection<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const run = useCallback(() => {
    setError(null)
    setData(null)
    load()
      .then(setData)
      .catch((e) => setError(errorMessage(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- each section's loader never changes
  }, [])
  useEffect(run, [run])
  return { data, error, retry: run }
}

function SectionBody<T>({ section, children }: { section: { data: T | null; error: string | null; retry: () => void }; children: (data: T) => ReactNode }) {
  if (section.error) {
    return (
      <Card className="flex flex-col items-start gap-2 p-4">
        <p className="text-[15px] text-zinc-700">Couldn't load this list. {section.error}</p>
        <Button size="sm" variant="secondary" onClick={section.retry}>
          Try again
        </Button>
      </Card>
    )
  }
  if (section.data === null) return <FullPageSpinner />
  return <>{children(section.data)}</>
}

export function LeaderboardPage() {
  const { profile, fullProfile } = useAuth()
  const me = profile?.userId

  const latest = useSection<DayBoard[]>(() =>
    massChallenge
      .latest()
      .then((day) =>
        Promise.all(
          (day?.challenges ?? []).map((c) => massChallenge.leaderboard(c.id).then((board) => ({ ...board, stream: c.stream }))),
        ),
      ),
  )
  const weekly = useSection(() => massChallenge.weeklyLeaderboard().then((r) => r.entries))
  const consistency = useSection(() => massChallenge.consistencyLeaderboard().then((r) => r.entries))

  return (
    <div className="flex flex-col gap-6">
      <Card className="flex flex-col gap-3 p-4">
        <p className="text-[15px] leading-relaxed text-zinc-700">
          Every evening, students answer the same questions together in our Telegram practice group. The best scores
          show here.
          {!fullProfile?.private_group_url && " The group is for Premium students."}
        </p>
        <JoinTelegramButton />
        {!fullProfile?.private_group_url && <GetPremiumButton hint="Premium lets you join the evening practice group." />}
      </Card>

      <section className="flex flex-col gap-2.5">
        <SectionHeading>Last night's group practice</SectionHeading>
        <SectionBody section={latest}>
          {(boards) => {
            const played = boards.filter((board) => board.entries.length > 0)
            if (played.length === 0) {
              return <EmptyState icon={Trophy} title="No results yet" description="Join tonight's practice in the Telegram group to show up here." />
            }
            return played.map((board) => (
              <div key={board.challenge_id} className="flex flex-col gap-2">
                <p className="text-sm text-zinc-600">
                  {STREAM_NAMES[board.stream] ? `${STREAM_NAMES[board.stream]} · ` : ""}
                  <span className="capitalize">{subjectName(board.subject)}</span> · {board.unit}
                </p>
                <Card className="overflow-hidden">
                  {board.entries.map((entry, i) => (
                    <RankRow
                      key={entry.user_id}
                      rank={i}
                      name={entry.display_name}
                      primary={`${entry.correct}/${board.total_questions}`}
                      secondary={`${entry.answered} answered`}
                      isMe={entry.user_id === me}
                    />
                  ))}
                </Card>
              </div>
            ))
          }}
        </SectionBody>
      </section>

      <section className="flex flex-col gap-2.5">
        <SectionHeading>This week</SectionHeading>
        <SectionBody<WeeklyLeaderboardEntry[]> section={weekly}>
          {(entries) =>
            entries.length === 0 ? (
              <EmptyState icon={CalendarDays} title="No answers this week yet" description="Right answers in the group practice of the last 7 days count here." />
            ) : (
              <Card className="overflow-hidden">
                {entries.map((entry, i) => (
                  <RankRow
                    key={entry.user_id}
                    rank={i}
                    name={entry.display_name}
                    primary={`${entry.correct} correct`}
                    secondary={`${entry.answered} answered · ${entry.days_participated} days`}
                    isMe={entry.user_id === me}
                  />
                ))}
              </Card>
            )
          }
        </SectionBody>
      </section>

      <section className="flex flex-col gap-2.5">
        <SectionHeading>Most days taking part</SectionHeading>
        <SectionBody<ConsistencyLeaderboardEntry[]> section={consistency}>
          {(entries) =>
            entries.length === 0 ? (
              <EmptyState icon={Flame} title="Nobody has taken part yet" description="Every day you answer the group practice counts here, live or by catching up later." />
            ) : (
              <Card className="overflow-hidden">
                {entries.map((entry, i) => (
                  <RankRow
                    key={entry.user_id}
                    rank={i}
                    name={entry.display_name}
                    primary={`${entry.days_participated} days`}
                    secondary={`${entry.questions_answered} questions`}
                    isMe={entry.user_id === me}
                  />
                ))}
              </Card>
            )
          }
        </SectionBody>
      </section>
    </div>
  )
}

import { useState } from "react"
import { MessageCircle, Send } from "lucide-react"
import { Button } from "../ui/Button"
import { Card } from "../ui/Card"
import { MathText } from "../ui/MathText"
import { SubscribeCta } from "../payments/SubscribeCta"
import { Spinner } from "../ui/Primitives"
import { errorMessage, esslce, isPaywallError } from "../../lib/api"
import { useDelayedStatus } from "../../lib/useDelayedStatus"

interface Message {
  role: "user" | "assistant"
  content: string
}

export function AskChatPanel({ questionId }: { questionId: number }) {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState("")
  const [sending, setSending] = useState(false)
  const [error, setError] = useState("")
  const [paywallMessage, setPaywallMessage] = useState("")
  const thinkingLabel = useDelayedStatus(sending, "Thinking...", "Still working on it...")

  async function send() {
    const text = draft.trim()
    if (!text) return
    setDraft("")
    setError("")
    setPaywallMessage("")
    const nextMessages = [...messages, { role: "user" as const, content: text }]
    setMessages(nextMessages)
    setSending(true)
    try {
      const history = nextMessages.slice(-12)
      const res = await esslce.ask(questionId, text, history)
      setMessages((m) => [...m, { role: "assistant", content: res.reply }])
    } catch (e) {
      if (isPaywallError(e)) setPaywallMessage(errorMessage(e))
      else setError(errorMessage(e))
    } finally {
      setSending(false)
    }
  }

  if (!open) {
    return (
      <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>
        <MessageCircle className="size-4" aria-hidden /> Ask a question about this
      </Button>
    )
  }

  return (
    <Card className="flex flex-col gap-3 p-4">
      <p className="flex items-center gap-1.5 text-[15px] font-semibold text-zinc-900">
        <MessageCircle className="size-4 text-brand-600" aria-hidden /> Ask a question about this
      </p>

      {messages.length === 0 && (
        <p className="text-sm text-zinc-600">Ask anything about this question. For example: why is option B wrong? Can you give an example?</p>
      )}

      <div className="flex flex-col gap-2">
        {messages.map((m, i) => (
          <div
            key={i}
            className={
              "max-w-[85%] rounded-xl px-3 py-2 text-[15px] leading-relaxed " +
              (m.role === "user" ? "self-end bg-brand-600 text-white" : "self-start bg-zinc-100 text-zinc-800")
            }
          >
            <MathText text={m.content} />
          </div>
        ))}
        {sending && (
          <div className="self-start flex items-center gap-2 rounded-xl bg-zinc-100 px-3 py-2 text-sm text-zinc-600">
            <Spinner className="size-4" /> {thinkingLabel}
          </div>
        )}
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}
      {paywallMessage && <SubscribeCta message={paywallMessage} />}

      <form
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
        className="flex items-end gap-2"
      >
        <textarea
          rows={1}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault()
              send()
            }
          }}
          placeholder="Type your question..."
          className="max-h-24 min-h-12 flex-1 resize-none rounded-lg border border-zinc-300 px-3 py-2.5 text-base focus:border-brand-500 focus:outline-2 focus:outline-brand-500/30"
        />
        <Button type="submit" size="md" disabled={sending || !draft.trim()} aria-label="Send">
          <Send className="size-4" aria-hidden />
        </Button>
      </form>
    </Card>
  )
}

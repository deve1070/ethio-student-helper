import { Fragment, useMemo } from "react"
import katex from "katex"

// The same four LaTeX delimiter forms exams/latex_render.py's own _BLOCK regex recognizes for its
// (weaker, PNG-based) rendering - \[...\] and \(...\) listed first so a doubled $$ is consumed as one
// block, not matched as two separate single-$ spans. Bare $...$ excludes newlines, same reasoning as the
// backend: it's the most ambiguous delimiter, so it shouldn't be allowed to span a paragraph break.
//
// A bare \begin{aligned}...\end{aligned} (or \begin{align}...\end{align}) with NO \[ \]/$$ $$ wrapper is
// matched first and separately: every exams/store.py prompt now explicitly tells the model never to emit
// one of these unwrapped (confirmed live - a student-facing explanation came back as a whole raw
// \begin{aligned} block with no delimiters at all, which this regex's other four alternatives can't match,
// so the ENTIRE reply fell through as literal text instead of rendering). This is a safety net for
// whatever the prompt instruction doesn't catch, not a replacement for it - the \2 backreference requires
// \end{} to name the SAME environment \begin{} opened.
//
// The first alternative is an escaped character in the ordinary text, such as the "\_\_\_\_" of a printed blank: LaTeX
// needs the backslash, a reader must not see it. Inside a formula the formula alternative starts first, so KaTeX still
// gets its own "\%" and "\_". A stray backslash straight before "\(" is dropped too.
const MATH = /\\([_%&#$]|(?=\\[([]))|\\begin\{(aligned|align)\}([\s\S]*?)\\end\{\2\}|\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)|\$\$([\s\S]*?)\$\$|\$([^$\n]*?)\$/g
// **bold**, or *italic* when the star opens a word and closes one, so "2 * 3 * 4" stays as it is.
const EMPHASIS = /\*\*(.+?)\*\*|(^|[\s("“])\*([^*\s](?:[^*\n]*[^*\s])?)\*(?![\w*])/g

function renderMath(latex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(latex, { throwOnError: false, displayMode })
  } catch {
    // A construct KaTeX genuinely can't parse - show the raw LaTeX rather than break the page, the same
    // graceful-degradation spirit as the backend's own PNG fallback (render_latex_png returns None on
    // anything unrenderable, caller shows plain text instead of a broken image).
    return latex
  }
}

function plainSegments(raw: string, keyPrefix: string): React.ReactNode[] {
  // some explanations write emphasis as LaTeX outside any formula: "matches option \\textbf{B}"
  const text = raw.replace(/\\textbf\{([^{}]*)\}/g, "**$1**").replace(/\\textit\{([^{}]*)\}/g, "*$1*")
  const parts: React.ReactNode[] = []
  let last = 0
  let i = 0
  EMPHASIS.lastIndex = 0
  let m: RegExpExecArray | null
  while ((m = EMPHASIS.exec(text))) {
    const before = text.slice(last, m.index) + (m[2] ?? "")
    if (before) parts.push(<Fragment key={`${keyPrefix}-${i++}`}>{before}</Fragment>)
    parts.push(
      m[1] !== undefined ? (
        <strong key={`${keyPrefix}-${i++}`} className="font-semibold text-inherit">
          {m[1]}
        </strong>
      ) : (
        <em key={`${keyPrefix}-${i++}`}>{m[3]}</em>
      ),
    )
    last = m.index + m[0].length
  }
  if (last < text.length) parts.push(<Fragment key={`${keyPrefix}-${i++}`}>{text.slice(last)}</Fragment>)
  return parts
}

/** Renders text that may contain LaTeX math as real KaTeX HTML, plus **bold** and
 * *italic* for everything else - replaces the backend's PNG-image math rendering on the
 * web app (Telegram still gets the PNG, it has no way to run JS; see
 * docs/dev_plans/better_study_notes.md). Used wherever a response carries LaTeX-bearing text: study
 * notes, elaborate, ask-about-this-question, exam answer explanations.
 *
 * A formula standing on its own line (\[...\]/$$...$$) renders in its own indigo "formula card",
 * visually distinct from inline math woven into a sentence (\(...\)/$...$, rendered bare) - the
 * content-type coloring is one consistent rule here, not something each caller decides for itself
 * (see docs/dev_plans/notes_colors_and_pdf.md). */
// A table printed with a question is stored one row per line ("| 1 | 0.5 | 10 |", or "Tuition fees | 120 | 60" in
// older records): two or more such lines in a row render as a table, each cell through MathText.
function isRow(line: string): boolean {
  const t = line.trim()
  return t.startsWith("|") || t.split(" | ").length >= 3
}

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim())
}

type Block = { table: false; text: string } | { table: true; rows: string[][] }

export function splitTables(text: string): Block[] {
  const blocks: Block[] = []
  let run: string[] = []
  const addText = (line: string) => {
    const prev = blocks[blocks.length - 1]
    if (prev && !prev.table) prev.text += "\n" + line
    else blocks.push({ table: false, text: line })
  }
  const flush = () => {
    if (run.length >= 2) blocks.push({ table: true, rows: run.map(cells) })
    else run.forEach(addText)
    run = []
  }
  for (const line of text.split("\n")) {
    if (isRow(line)) run.push(line)
    else {
      flush()
      addText(line)
    }
  }
  flush()
  return blocks
}

export function MathText({ text, className }: { text: string; className?: string }) {
  const blocks = useMemo(() => splitTables(text), [text])
  if (blocks.length === 1 && !blocks[0].table) return <InlineMath text={text} className={className} />
  return (
    <span className={className}>
      {blocks.map((b, k) =>
        b.table ? (
          <span key={k} className="my-2 block overflow-x-auto">
            <table className="min-w-full border-collapse text-sm">
              <tbody>
                {b.rows.map((row, r) => (
                  <tr key={r} className={r === 0 ? "bg-zinc-50 font-medium" : undefined}>
                    {row.map((cell, c) => (
                      <td key={c} className="border border-zinc-200 px-2 py-1 text-left align-top">
                        <InlineMath text={cell} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </span>
        ) : (
          <InlineMath key={k} text={b.text} />
        ),
      )}
    </span>
  )
}

function InlineMath({ text, className }: { text: string; className?: string }) {
  const nodes = useMemo(() => {
    const parts: React.ReactNode[] = []
    let last = 0
    let i = 0
    let plain = "" // ordinary text since the last formula, kept whole so a **bold** phrase with a blank in it stays one
    MATH.lastIndex = 0
    let m: RegExpExecArray | null
    while ((m = MATH.exec(text))) {
      plain += text.slice(last, m.index)
      last = m.index + m[0].length
      if (m[1] !== undefined) {
        plain += m[1]
        continue
      }
      const [, , envName, envContent, block1, inline1, block2, inline2] = m
      const latex =
        envContent !== undefined ? `\\begin{${envName}}${envContent}\\end{${envName}}` : block1 ?? inline1 ?? block2 ?? inline2 ?? ""
      const displayMode = envContent !== undefined || block1 !== undefined || block2 !== undefined
      // a formula card is already on its own line; the line breaks around it would add empty lines
      if (displayMode) plain = plain.replace(/\n[ \t]*$/, "")
      if (plain) parts.push(...plainSegments(plain, `t${i++}`))
      plain = ""
      if (displayMode) last += /^[ \t]*\n?/.exec(text.slice(last))![0].length
      const html = { __html: renderMath(latex, displayMode) }
      parts.push(
        displayMode ? (
          // A formula on its own line (as opposed to inline math woven into a sentence) gets its own
          // visually distinct "formula card" - the content-type coloring the user asked for: every
          // stated formula/theorem looks the same way everywhere MathText is used, not just in notes.
          // innerHTML is katex.renderToString's own output, not user HTML
          <div key={`m${i++}`} className="my-2 overflow-x-auto rounded-lg bg-indigo-50 px-3 py-2 text-center" dangerouslySetInnerHTML={html} />
        ) : (
          // innerHTML is katex.renderToString's own output, not user HTML
          <span key={`m${i++}`} dangerouslySetInnerHTML={html} />
        ),
      )
      MATH.lastIndex = last
    }
    plain += text.slice(last)
    if (plain) parts.push(...plainSegments(plain, `t${i++}`))
    return parts
  }, [text])

  return <span className={className}>{nodes}</span>
}

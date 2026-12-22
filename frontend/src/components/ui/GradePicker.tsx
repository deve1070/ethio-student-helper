import { useState } from "react"
import clsx from "clsx"
import { GRADES } from "../../lib/studyGrade"

/** "Showing Grade 12 · Change". Closed by default, since most students only ever use their own grade; opening it
 * shows one button per grade. */
export function GradePicker({ grade, onChange }: { grade: number; onChange: (g: number) => void }) {
  const [open, setOpen] = useState(false)
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex h-11 items-center gap-2 self-start rounded-lg px-1 text-[15px] text-zinc-700"
      >
        Showing <span className="font-semibold text-zinc-900">Grade {grade}</span>
        <span className="font-medium text-brand-700 underline underline-offset-2">Change</span>
      </button>
    )
  }
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium text-zinc-700">Choose a grade</p>
      <div className="grid grid-cols-4 gap-2">
        {GRADES.map((g) => (
          <button
            key={g}
            type="button"
            onClick={() => {
              onChange(g)
              setOpen(false)
            }}
            className={clsx(
              "h-11 rounded-lg border text-sm font-medium transition-colors",
              grade === g ? "border-brand-600 bg-brand-50 text-brand-700" : "border-zinc-300 text-zinc-700 hover:bg-zinc-50",
            )}
          >
            Grade {g}
          </button>
        ))}
      </div>
    </div>
  )
}

import clsx from "clsx"
import { SOURCES, SOURCE_LABELS, type Source } from "../../lib/sources"

/** Textbook / National / Model / Pilot, at the top of My mistakes and Progress. */
export function SourceSwitch({ value, onChange }: { value: Source; onChange: (s: Source) => void }) {
  return (
    <div className="flex gap-1 rounded-xl bg-zinc-100 p-1" role="tablist">
      {SOURCES.map((s) => (
        <button
          key={s}
          role="tab"
          aria-selected={value === s}
          onClick={() => onChange(s)}
          className={clsx(
            "h-11 min-w-0 flex-1 rounded-lg text-sm font-medium transition-colors",
            value === s ? "bg-white text-brand-700 shadow-sm" : "text-zinc-600 hover:text-zinc-900",
          )}
        >
          {SOURCE_LABELS[s]}
        </button>
      ))}
    </div>
  )
}

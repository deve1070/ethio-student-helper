import { useEffect, useState } from "react"
import { payments, type EntitlementResponse } from "./api"

// Whether the student has Premium and how many free uses are left. Several parts of one page ask (the Premium
// button, the paywall, the plan page), so one answer is shared for a minute instead of fetched by each of them.
const FRESH_MS = 60_000
let pending: Promise<EntitlementResponse> | null = null
let fetchedAt = 0

/** undefined while loading, null when it could not be loaded. */
export function useEntitlement(): EntitlementResponse | null | undefined {
  const [data, setData] = useState<EntitlementResponse | null | undefined>(undefined)
  useEffect(() => {
    let live = true
    if (!pending || Date.now() - fetchedAt > FRESH_MS) {
      fetchedAt = Date.now()
      pending = payments.entitlement().catch((e) => {
        pending = null
        throw e
      })
    }
    pending.then((d) => live && setData(d)).catch(() => live && setData(null))
    return () => {
      live = false
    }
  }, [])
  return data
}

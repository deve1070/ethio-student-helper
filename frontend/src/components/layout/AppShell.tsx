import { Suspense, useEffect, useState } from "react"
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom"
import clsx from "clsx"
import { FullPageSpinner } from "../ui/Primitives"
import { BarChart3, BookOpenCheck, BookText, CalendarDays, ChevronLeft, ClipboardList, Crown, FlaskConical, GraduationCap, Home, MessageCircle, RotateCcw, Trophy, User, type LucideIcon } from "lucide-react"
import { useOnline } from "../../lib/useOnline"
import { EXAM_SECTIONS } from "../../lib/examSections"

// Five tabs fit a phone with readable labels. The group practice ranks are reached from Progress, Premium from
// Profile. The phone's Exams tab opens the national exam subjects with the other exam sections under them; the
// desktop sidebar lists the three sections themselves.
type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean }

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Home", icon: Home, end: true },
  { to: "/practice", label: "Textbook", icon: BookOpenCheck },
  { to: "/exams", label: "Exams", icon: GraduationCap },
  { to: "/progress", label: "Progress", icon: BarChart3 },
  { to: "/profile", label: "Profile", icon: User },
]

const SIDEBAR_ITEMS: NavItem[] = NAV_ITEMS.flatMap((item) =>
  item.to === "/exams"
    ? [
        { to: "/exams/national", label: EXAM_SECTIONS.national.label, icon: GraduationCap },
        { to: "/exams/model", label: EXAM_SECTIONS.model.label, icon: ClipboardList },
        { to: "/exams/pilot", label: EXAM_SECTIONS.pilot.label, icon: FlaskConical },
      ]
    : [item],
)

// On a desktop screen the sidebar has room for the pages a phone reaches from Home, Progress or Profile.
const MORE_ITEMS: NavItem[] = [
  { to: "/explain", label: "Ask a question", icon: MessageCircle },
  { to: "/study-plan", label: "Study plan", icon: CalendarDays },
  { to: "/mistakes", label: "My mistakes", icon: RotateCcw },
  { to: "/notes", label: "Study notes", icon: BookText },
  { to: "/leaderboard", label: "Group practice ranks", icon: Trophy },
  { to: "/subscription", label: "Premium", icon: Crown },
]

const TITLES: Record<string, string> = {
  "/": "Home",
  "/practice": "Textbook questions",
  "/exams": "Exams",
  "/exams/national": EXAM_SECTIONS.national.label,
  "/exams/model": EXAM_SECTIONS.model.label,
  "/exams/pilot": EXAM_SECTIONS.pilot.label,
  "/leaderboard": "Group practice ranks",
  "/progress": "Progress",
  "/mistakes": "My mistakes",
  "/notes": "Study notes",
  "/subscription": "Premium",
  "/subscribe": "Get Premium",
  "/profile": "Profile",
  "/delete-account": "Delete account",
  "/explain": "Ask a question",
  "/study-plan": "Study plan",
}

function currentTitle(pathname: string): string {
  if (TITLES[pathname]) return TITLES[pathname]
  const section = pathname.split("/").slice(0, 3).join("/")  // /exams/<kind>/... keeps its section's title
  if (TITLES[section]) return TITLES[section]
  const root = "/" + pathname.split("/")[1]
  return TITLES[root] ?? "Ethiopian Student Helper"
}

// The pages the tab bar opens have no Back button; every other page goes back to the page it is opened from.
const TAB_ROOTS = new Set(NAV_ITEMS.map((item) => item.to))
const PARENTS: Record<string, string> = {
  "/subscription": "/profile",
  "/subscribe": "/subscription",
  "/delete-account": "/profile",
  "/leaderboard": "/progress",
}

/** The page the header's Back button opens, or null on a tab's own page. Usually the address with its last part
 * removed (/practice/biology/session -> /practice/biology); the exam cover page goes back to the paper list. */
function parentPath(pathname: string): string | null {
  const path = pathname.replace(/\/+$/, "") || "/"
  if (TAB_ROOTS.has(path)) return null
  if (PARENTS[path]) return PARENTS[path]
  const parts = path.split("/")
  if (parts[1] === "exams" && parts[4] === "start") return parts.slice(0, 4).join("/") + "/papers"
  return parts.slice(0, -1).join("/") || "/"
}

// True while the on-screen keyboard is up. The visual viewport shrinks by the keyboard's height while
// the layout viewport does not, so a gap of more than 150px between them means a keyboard, not a
// browser toolbar collapsing. Hiding the tab bar then keeps it from sitting on top of the keyboard.
function useKeyboardOpen(): boolean {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const vv = window.visualViewport
    if (!vv) return
    const update = () => setOpen(window.innerHeight - vv.height > 150)
    vv.addEventListener("resize", update)
    return () => vv.removeEventListener("resize", update)
  }, [])
  return open
}

export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const online = useOnline()
  const parent = parentPath(location.pathname)
  // a grade picked on a textbook page (lib/studyGrade.ts) stays picked on the way back
  const grade = new URLSearchParams(location.search).get("grade")
  const backTo = parent && (grade ? `${parent}?grade=${grade}` : parent)
  const keyboardOpen = useKeyboardOpen()

  // a new page starts at its top, not wherever the previous one was scrolled to
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.pathname])

  return (
    <div className="min-h-dvh bg-[#f7f8f7] lg:flex">
      {/* Desktop (1024px and wider): a sidebar replaces the bottom tab bar and the page column widens. */}
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col gap-1 overflow-y-auto border-r border-zinc-200/70 bg-white px-3 py-5 lg:flex">
        <div className="mb-4 flex items-center gap-2 px-3">
          <img src="/icon-192.png" alt="" className="size-8 rounded-lg" />
          <span className="text-[15px] font-semibold text-zinc-900">Ethiopian Student Helper</span>
        </div>
        {[...SIDEBAR_ITEMS, ...MORE_ITEMS].map(({ to, label, icon: Icon, end }, i) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              clsx(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                i === SIDEBAR_ITEMS.length && "mt-4",
                isActive ? "bg-brand-50 text-brand-700" : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900",
              )
            }
          >
            <Icon className="size-[18px]" aria-hidden />
            {label}
          </NavLink>
        ))}
      </aside>
    <div className="mx-auto flex min-h-dvh w-full max-w-xl flex-col lg:max-w-3xl">
      <header
        className="sticky top-0 z-20 shrink-0 border-b border-zinc-200/70 bg-white/90 backdrop-blur"
        style={{ paddingTop: "env(safe-area-inset-top, 0px)" }}
      >
        <div className="flex h-14 items-center gap-1 px-4 lg:px-8">
          {backTo && (
            <button
              onClick={() => navigate(backTo)}
              className="-ml-2 flex h-11 min-w-11 shrink-0 items-center gap-0.5 rounded-lg pr-2.5 pl-1 text-[15px] font-medium text-brand-700 hover:bg-brand-50"
            >
              <ChevronLeft className="size-5" aria-hidden /> Back
            </button>
          )}
          <h1 className="truncate text-[17px] font-semibold text-zinc-900">{currentTitle(location.pathname)}</h1>
        </div>
      </header>

      {!online && (
        <p className="bg-amber-50 px-4 py-2 text-center text-sm text-amber-900">
          No internet. You can still read notes and plans you opened before. Practice needs internet.
        </p>
      )}

      {/* The bottom padding reserves the tab bar's height plus the phone's home-indicator area, so the
          last item on a page is never hidden underneath the bar. */}
      <main className="flex-1 px-4 pt-5 pb-[calc(5.5rem+env(safe-area-inset-bottom,0px))] lg:px-8 lg:pb-10">
        <Suspense fallback={<FullPageSpinner />}>
          <Outlet />
        </Suspense>
      </main>

      <nav
        className={clsx(
          "fixed inset-x-0 bottom-0 z-20 mx-auto max-w-xl border-t lg:hidden border-zinc-200/70 bg-white/95 backdrop-blur transition-transform duration-200",
          keyboardOpen && "translate-y-full",
        )}
        style={{ paddingBottom: "env(safe-area-inset-bottom, 0px)" }}
      >
        <div className="flex h-16 items-stretch">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                clsx(
                  "flex min-w-0 flex-1 flex-col items-center justify-center gap-1 text-xs transition-colors",
                  isActive ? "font-semibold text-brand-700" : "font-medium text-zinc-600 hover:text-zinc-900",
                )
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={clsx(
                      "flex h-7 w-12 items-center justify-center rounded-full transition-colors",
                      isActive && "bg-brand-50",
                    )}
                  >
                    <Icon className="size-5" strokeWidth={isActive ? 2.25 : 2} aria-hidden />
                  </span>
                  <span className="max-w-full truncate px-1">{label}</span>
                </>
              )}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
    </div>
  )
}

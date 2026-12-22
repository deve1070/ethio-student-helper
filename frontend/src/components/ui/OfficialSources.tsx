import { ExternalLink } from "lucide-react"
import { Card } from "./Card"

// The "not a government app" notice with links to the official exam sources. Google Play requires apps that show
// government information (the national exam papers) to link to the original source and say they are independent.
const OFFICIAL_SOURCES = [
  { name: "Educational Assessment and Examinations Service (EAES)", url: "https://eaes.et" },
  { name: "Ministry of Education", url: "https://moe.gov.et" },
]

export function OfficialSources() {
  return (
    <Card className="p-4">
      <h3 className="font-semibold text-zinc-900">Not a government app</h3>
      <p className="mt-1 text-[15px] text-zinc-600">
        Ethiopian Student Helper is an independent study app. It does not represent the government, the Ministry of
        Education or the EAES. The national exam papers come from the EAES. For official exam news, timetables and
        results, use the official websites:
      </p>
      <ul className="mt-1">
        {OFFICIAL_SOURCES.map(({ name, url }) => (
          <li key={url}>
            <a href={url} target="_blank" rel="noopener noreferrer"
               className="flex min-h-11 items-center gap-2 text-[15px] font-medium text-brand-700 hover:underline">
              <ExternalLink className="size-4 shrink-0" aria-hidden />
              {name}: {url.replace("https://", "")}
            </a>
          </li>
        ))}
      </ul>
    </Card>
  )
}

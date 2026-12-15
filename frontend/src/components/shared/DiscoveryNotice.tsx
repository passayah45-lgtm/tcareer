import Link from "next/link";
import { messages } from "@/lib/api/friendly-error";

export function DiscoveryNotice({restricted, message, retry, back, label}: {
  restricted?: boolean; message: string; retry?: string; back: "/" | "/verify" | "/courses" | "/tracks"; label: string;
}) {
  const previewOrigin = process.env.TCAREER_PREVIEW_APP_ORIGIN;
  return <section className="mx-auto max-w-xl space-y-4 py-12 text-center">
    <p role="status">{restricted ? messages[403] : message}</p>
    <div className="flex flex-wrap justify-center gap-4">
      {!restricted && retry && <a className="btn-base btn-primary" href={retry}>Try again</a>}
      <Link className="btn-base border" href={previewOrigin ? previewOrigin + back : back}>{label}</Link>
    </div>
  </section>;
}

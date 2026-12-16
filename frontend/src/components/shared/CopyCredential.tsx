"use client";

import { useState } from "react";
import { Copy } from "lucide-react";

export function CopyCredential({number}: {number: string}) {
  const [status, setStatus] = useState("");
  return <div className="flex items-center gap-2 flex-wrap">
    <code className="select-all break-all">{number}</code>
    <button type="button" title="Copy identifier" aria-label="Copy identifier" className="btn-base btn-secondary"
      onClick={async () => {
        try { await navigator.clipboard.writeText(number); setStatus("Identifier copied."); }
        catch { setStatus("Select the identifier to copy it manually."); }
      }}><Copy aria-hidden size={16}/></button>
    <span className="text-sm" role="status">{status}</span>
  </div>;
}

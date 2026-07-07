import { useState } from "react";

interface AuditLinkBadgeProps {
  auditId: string;
}

export function AuditLinkBadge({ auditId }: AuditLinkBadgeProps) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(auditId);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <button type="button" onClick={copy} title="Copy audit_id" className="badge">
      {auditId} {copied ? "✓" : "⧉"}
    </button>
  );
}

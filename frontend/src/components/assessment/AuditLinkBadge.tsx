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
    <button
      type="button"
      onClick={copy}
      title="Copy audit_id"
      style={{
        fontFamily: "monospace",
        fontSize: 12,
        background: "#e5e7eb",
        border: "none",
        borderRadius: 4,
        padding: "2px 8px",
        cursor: "pointer",
      }}
    >
      audit_id: {auditId} {copied ? "✓" : "⧉"}
    </button>
  );
}

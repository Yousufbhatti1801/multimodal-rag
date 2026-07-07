import type { Recommendation } from "../../api/types";

const STYLES: Record<Recommendation, { bg: string; fg: string }> = {
  approve: { bg: "#dcfce7", fg: "#166534" },
  // Neutral, informational tone — review is not a warning/error state.
  review: { bg: "#e5e7eb", fg: "#374151" },
  reject: { bg: "#fee2e2", fg: "#991b1b" },
};

interface StatusPillProps {
  status: Recommendation;
  children: React.ReactNode;
}

export function StatusPill({ status, children }: StatusPillProps) {
  const style = STYLES[status];
  return (
    <span
      style={{
        display: "inline-block",
        background: style.bg,
        color: style.fg,
        borderRadius: 6,
        padding: "4px 10px",
        fontWeight: 600,
      }}
    >
      {children}
    </span>
  );
}

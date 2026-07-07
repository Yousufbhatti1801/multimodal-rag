import type { Recommendation } from "../../api/types";

const PILL_CLASS: Record<Recommendation, string> = {
  approve: "pill-approve",
  // Neutral, informational tone — review is not a warning/error state.
  review: "pill-review",
  reject: "pill-reject",
};

interface StatusPillProps {
  status: Recommendation;
  children: React.ReactNode;
}

export function StatusPill({ status, children }: StatusPillProps) {
  return (
    <span className={`pill ${PILL_CLASS[status]}`}>
      <span className="pill-dot" />
      {children}
    </span>
  );
}

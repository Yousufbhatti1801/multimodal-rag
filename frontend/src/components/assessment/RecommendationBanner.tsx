import { StatusPill } from "../shared/StatusPill";
import type { Recommendation } from "../../api/types";

interface RecommendationBannerProps {
  recommendation: Recommendation;
  confidence: number;
  policyVersion: string;
}

const TONE_CLASS: Record<Recommendation, string> = {
  approve: "tone-approve",
  review: "tone-review",
  reject: "tone-reject",
};

export function RecommendationBanner({
  recommendation,
  confidence,
  policyVersion,
}: RecommendationBannerProps) {
  return (
    <div className={`recommendation-banner ${TONE_CLASS[recommendation]}`}>
      <StatusPill status={recommendation}>Recommended: {recommendation}</StatusPill>
      <div className="recommendation-meta">
        <span>confidence: {(confidence * 100).toFixed(0)}%</span>
        <span>policy {policyVersion}</span>
      </div>
    </div>
  );
}

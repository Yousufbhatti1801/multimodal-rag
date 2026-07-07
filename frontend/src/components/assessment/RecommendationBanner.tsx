import { StatusPill } from "../shared/StatusPill";
import type { Recommendation } from "../../api/types";

interface RecommendationBannerProps {
  recommendation: Recommendation;
  confidence: number;
  policyVersion: string;
}

export function RecommendationBanner({
  recommendation,
  confidence,
  policyVersion,
}: RecommendationBannerProps) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
      <StatusPill status={recommendation}>Recommended: {recommendation}</StatusPill>
      <span>confidence: {(confidence * 100).toFixed(0)}%</span>
      <span style={{ color: "#6b7280" }}>policy {policyVersion}</span>
    </div>
  );
}

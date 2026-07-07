import { useState } from "react";
import { searchPrecedents } from "../../api/client";
import { ApiError } from "../../api/errors";
import { ErrorBanner } from "../shared/ErrorBanner";
import { PrecedentHitsList } from "./PrecedentHitsList";
import type { PrecedentHit } from "../../api/types";

interface PrecedentSearchFormProps {
  initialClaimId?: string;
  initialFormText?: string;
}

export function PrecedentSearchForm({
  initialClaimId = "",
  initialFormText = "",
}: PrecedentSearchFormProps) {
  const [claimId, setClaimId] = useState(initialClaimId);
  const [formText, setFormText] = useState(initialFormText);
  const [imagePaths, setImagePaths] = useState("");
  const [k, setK] = useState("3");
  const [hits, setHits] = useState<PrecedentHit[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);

  const canSearch = claimId.trim() !== "" && formText.trim() !== "" && !searching;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSearch) return;
    setSearching(true);
    setError(null);
    try {
      const res = await searchPrecedents({
        claim_id: claimId,
        form_text: formText,
        image_paths: imagePaths
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        k: Number(k) || undefined,
      });
      setHits(res.hits);
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : String(e));
    } finally {
      setSearching(false);
    }
  }

  return (
    <div>
      <form onSubmit={handleSubmit} style={{ display: "grid", gap: 8, maxWidth: 500 }}>
        <label>
          Claim ID
          <input value={claimId} onChange={(e) => setClaimId(e.target.value)} required />
        </label>
        <label>
          Form text
          <textarea value={formText} onChange={(e) => setFormText(e.target.value)} required />
        </label>
        <label>
          Image paths (comma-separated, optional)
          <input value={imagePaths} onChange={(e) => setImagePaths(e.target.value)} />
        </label>
        <label>
          k
          <input type="number" value={k} onChange={(e) => setK(e.target.value)} />
        </label>
        <ErrorBanner detail={error} />
        <button type="submit" disabled={!canSearch}>
          {searching ? "Searching…" : "Search"}
        </button>
      </form>
      {hits && <PrecedentHitsList hits={hits} />}
    </div>
  );
}

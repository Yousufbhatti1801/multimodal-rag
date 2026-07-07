interface ReasonsListProps {
  reasons: string[];
}

export function ReasonsList({ reasons }: ReasonsListProps) {
  if (reasons.length === 0) {
    return (
      <div role="alert" className="banner-error">
        No reasons returned — this should not happen for any recommendation.
      </div>
    );
  }
  return (
    <ol className="reasons-list">
      {reasons.map((reason, i) => (
        <li key={i}>{reason}</li>
      ))}
    </ol>
  );
}

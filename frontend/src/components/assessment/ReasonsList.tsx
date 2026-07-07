interface ReasonsListProps {
  reasons: string[];
}

export function ReasonsList({ reasons }: ReasonsListProps) {
  if (reasons.length === 0) {
    return (
      <div role="alert" style={{ color: "#991b1b" }}>
        No reasons returned — this should not happen for any recommendation.
      </div>
    );
  }
  return (
    <div>
      <h3>Reasons</h3>
      <ol>
        {reasons.map((reason, i) => (
          <li key={i}>{reason}</li>
        ))}
      </ol>
    </div>
  );
}

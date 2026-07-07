interface ErrorBannerProps {
  detail: string | null;
}

export function ErrorBanner({ detail }: ErrorBannerProps) {
  if (!detail) return null;
  return (
    <div
      role="alert"
      style={{
        background: "#fee2e2",
        color: "#991b1b",
        border: "1px solid #fca5a5",
        borderRadius: 6,
        padding: "8px 12px",
        margin: "8px 0",
      }}
    >
      {detail}
    </div>
  );
}

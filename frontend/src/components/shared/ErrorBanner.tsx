interface ErrorBannerProps {
  detail: string | null;
}

export function ErrorBanner({ detail }: ErrorBannerProps) {
  if (!detail) return null;
  return (
    <div role="alert" className="banner-error">
      {detail}
    </div>
  );
}

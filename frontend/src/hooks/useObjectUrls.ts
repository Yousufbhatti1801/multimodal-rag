import { useEffect, useRef } from "react";

/**
 * Lazily creates and caches an object URL per File, revoking all created
 * URLs on unmount. Call `urlFor(file)` from render; identical File
 * instances reuse the same URL for the lifetime of this hook instance.
 */
export function useObjectUrls() {
  const cache = useRef(new Map<File, string>());

  useEffect(() => {
    const map = cache.current;
    return () => {
      for (const url of map.values()) {
        URL.revokeObjectURL(url);
      }
      map.clear();
    };
  }, []);

  function urlFor(file: File): string {
    const existing = cache.current.get(file);
    if (existing) return existing;
    const url = URL.createObjectURL(file);
    cache.current.set(file, url);
    return url;
  }

  return { urlFor };
}

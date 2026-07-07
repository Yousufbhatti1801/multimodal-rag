import type { ReactNode } from "react";

interface UndeterminedProps<T> {
  value: T | null;
  children: (value: T) => ReactNode;
}

/** Renders the literal word "undetermined" for null; otherwise delegates to children. */
export function Undetermined<T>({ value, children }: UndeterminedProps<T>) {
  if (value === null) {
    return <span style={{ color: "#6b7280", fontStyle: "italic" }}>undetermined</span>;
  }
  return <>{children(value)}</>;
}

import type { Json } from "../types";

export function JsonBlock({ value, label }: { value: Json | unknown; label: string }) {
  return (
    <pre className="json" aria-label={label} tabIndex={0}>
      <code>{JSON.stringify(value, null, 2)}</code>
    </pre>
  );
}

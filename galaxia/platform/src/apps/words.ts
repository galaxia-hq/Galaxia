// Words as the Python server said them: an AppError's kind as the protocol says it (calls.py's `kind_of`), and a
// template filled in as Python's str.format fills its named fields.
import type { AppError } from "../protocols/dispatch.ts";

/** An AppError's kind as the protocol says it (calls.py's `kind_of`). */
export function kindOfError(err: AppError): string {
  if (err.kind) return err.kind;
  const kinds: Record<number, string> = {
    400: "invalid",
    401: "refused",
    403: "refused",
    404: "not_found",
    409: "refused",
    410: "gone",
    413: "invalid",
    502: "gone",
    503: "gone",
  };
  return kinds[err.status] ?? "error";
}

/** Python's str.format with named fields alone ({app}, {folder}; {{ and }} its braces). */
export function format(template: string, fields: Record<string, string>): string {
  return template.replace(/\{\{|\}\}|\{(\w*)\}/g, (all, key: string | undefined) =>
    all === "{{" ? "{" : all === "}}" ? "}" : key !== undefined && key in fields ? fields[key] : all,
  );
}

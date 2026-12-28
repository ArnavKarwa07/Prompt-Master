/**
 * Truncates long filenames in the middle so distinguishing prefixes,
 * version suffixes, and file extensions remain visible.
 */
export function middleTruncateFilename(name: string, maxLen: number = 32): string {
  if (!name || name.length <= maxLen) return name;
  const dotIdx = name.lastIndexOf(".");
  if (dotIdx > 0 && dotIdx > name.length - 10) {
    const ext = name.slice(dotIdx);
    const base = name.slice(0, dotIdx);
    const budget = Math.max(8, maxLen - ext.length - 1);
    const head = Math.ceil(budget * 0.65);
    const tail = Math.max(2, budget - head);
    if (base.length <= head + tail + 1) return name;
    return `${base.slice(0, head)}…${base.slice(-tail)}${ext}`;
  }
  const head = Math.ceil((maxLen - 1) * 0.6);
  const tail = Math.max(4, maxLen - 1 - head);
  return `${name.slice(0, head)}…${name.slice(-tail)}`;
}

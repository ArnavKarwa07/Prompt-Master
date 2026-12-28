/**
 * Deterministic LCS-based line diff utility.
 * Falls back to a linear index comparison for very large inputs (> 400 lines)
 * so rendering never freezes the browser main thread.
 */

export interface DiffLine {
  type: "same" | "added" | "removed";
  text: string;
  oldLine?: number;
  newLine?: number;
}

const MAX_LCS_LINES = 400;

function splitLines(input: string): string[] {
  if (input === "") return [];
  return input.replace(/\r\n/g, "\n").split("\n");
}

function indexFallbackDiff(a: string[], b: string[]): DiffLine[] {
  const result: DiffLine[] = [];
  const maxLen = Math.max(a.length, b.length);
  for (let i = 0; i < maxLen; i += 1) {
    const hasA = i < a.length;
    const hasB = i < b.length;
    if (hasA && hasB && a[i] === b[i]) {
      result.push({
        type: "same",
        text: a[i],
        oldLine: i + 1,
        newLine: i + 1,
      });
    } else {
      if (hasA) {
        result.push({
          type: "removed",
          text: a[i],
          oldLine: i + 1,
        });
      }
      if (hasB) {
        result.push({
          type: "added",
          text: b[i],
          newLine: i + 1,
        });
      }
    }
  }
  return result;
}

export function computeLineDiff(original: string, revised: string): DiffLine[] {
  const a = splitLines(original);
  const b = splitLines(revised);

  if (a.length === 0 && b.length === 0) return [];
  if (a.length === b.length && a.every((line, i) => line === b[i])) {
    return a.map((text, i) => ({
      type: "same",
      text,
      oldLine: i + 1,
      newLine: i + 1,
    }));
  }

  if (a.length > MAX_LCS_LINES || b.length > MAX_LCS_LINES) {
    return indexFallbackDiff(a, b);
  }

  const m = a.length;
  const n = b.length;
  const width = n + 1;
  // Flat Int32Array keeps memory compact and GC-free for up to 401x401 tables.
  const dp = new Int32Array((m + 1) * width);

  for (let i = m - 1; i >= 0; i -= 1) {
    const rowOffset = i * width;
    const nextRowOffset = (i + 1) * width;
    for (let j = n - 1; j >= 0; j -= 1) {
      if (a[i] === b[j]) {
        dp[rowOffset + j] = dp[nextRowOffset + j + 1] + 1;
      } else {
        const down = dp[nextRowOffset + j];
        const right = dp[rowOffset + j + 1];
        dp[rowOffset + j] = down >= right ? down : right;
      }
    }
  }

  const result: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      result.push({
        type: "same",
        text: a[i],
        oldLine: i + 1,
        newLine: j + 1,
      });
      i += 1;
      j += 1;
    } else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) {
      result.push({
        type: "removed",
        text: a[i],
        oldLine: i + 1,
      });
      i += 1;
    } else {
      result.push({
        type: "added",
        text: b[j],
        newLine: j + 1,
      });
      j += 1;
    }
  }

  while (i < m) {
    result.push({
      type: "removed",
      text: a[i],
      oldLine: i + 1,
    });
    i += 1;
  }

  while (j < n) {
    result.push({
      type: "added",
      text: b[j],
      newLine: j + 1,
    });
    j += 1;
  }

  return result;
}

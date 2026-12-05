// Helpers for the request box and for displaying replies.

/** The backend's limit on one message (user_prompt_builder.MAX_REQUEST_CHARS). */
export const MAX_REQUEST_CHARS = 2000

/**
 * Rough token count for display: about 4 characters per token for English text.
 * Only an estimate (the real count depends on the model's tokenizer), which is all the
 * request box needs to give a sense of length.
 */
export function estimateTokens(text: string): number {
  const trimmed = text.trim()
  return trimmed ? Math.max(1, Math.round(trimmed.length / 4)) : 0
}

/**
 * Schedule refinements start with a "**What changed:** ..." line (the system prompt asks
 * for it). Split it off so it can be shown as a highlighted summary above the plan.
 */
export function splitWhatChanged(markdown: string): { changes: string | null; body: string } {
  const match = /^\s*\*\*What changed:?\*\*:?\s*([\s\S]*?)(?:\n\s*\n|$)/i.exec(markdown)
  if (!match) return { changes: null, body: markdown }
  return { changes: match[1].trim(), body: markdown.slice(match[0].length).trimStart() }
}

/**
 * remark-math only treats $$...$$ as a displayed (own-line) equation when the $$ are on
 * their own lines. Models usually write it on one line ("$$W = W_0 + \Delta W$$"),
 * which would render inline, so a line that is only $$...$$ is rewritten into the
 * multi-line form. Code blocks are left alone.
 */
export function normalizeDisplayMath(markdown: string): string {
  let inCode = false
  return markdown
    .split('\n')
    .map((line) => {
      if (/^\s*(```|~~~)/.test(line)) inCode = !inCode
      if (inCode) return line
      const m = /^(\s*)\$\$(.+?)\$\$\s*$/.exec(line)
      return m ? `${m[1]}$$\n${m[1]}${m[2].trim()}\n${m[1]}$$` : line
    })
    .join('\n')
}

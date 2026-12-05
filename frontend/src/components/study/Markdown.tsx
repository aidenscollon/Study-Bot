import 'katex/dist/katex.min.css'
import { useMemo } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { linkCitations, normalizeDisplayMath } from '../../lib/reply'

/**
 * Renders a reply: Markdown with GitHub tables (schedules) and LaTeX math via KaTeX
 * ($...$ inline, $$...$$ display; the tutor prompt asks for that syntax). One-line
 * $$...$$ equations are normalized to display form first (see normalizeDisplayMath).
 *
 * Raw HTML in replies is NOT rendered (react-markdown's default), so a model reply
 * can't inject markup or scripts into the page.
 */
/** Clickable [Source N] markers: which numbers exist, and what to do when one is clicked. */
export interface Citations {
  valid: number[]
  onCite: (n: number) => void
}

function buildComponents(citations?: Citations): Components {
  return {
    // Wide tables scroll sideways inside their own box instead of widening the page.
    table: ({ node: _node, ...props }) => (
      <div className="md-table-wrap">
        <table {...props} />
      </div>
    ),
    a: ({ node: _node, href, children, ...props }) => {
      const cite = href?.match(/^#cite-(\d+)$/)
      if (cite) {
        // A citation: a button, not a link (the app keeps its pages in the URL hash).
        const n = Number(cite[1])
        const ok = citations?.valid.includes(n) ?? false
        return (
          <button
            type="button"
            className={`cite${ok ? '' : ' cite-invalid'}`}
            onClick={() => ok && citations?.onCite(n)}
            title={ok ? `Show source ${n}` : `Source ${n} does not exist`}
            aria-label={ok ? `Source ${n}` : `Source ${n} (no such source)`}
          >
            {n}
          </button>
        )
      }
      // Links from the model open in a new tab and can't reach back into this page.
      return (
        <a {...props} href={href} target="_blank" rel="noopener noreferrer">
          {children}
        </a>
      )
    },
  }
}

export function Markdown({ children, citations }: { children: string; citations?: Citations }) {
  const components = useMemo(() => buildComponents(citations), [citations])
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: true }]]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: 'ignore' }]]}
        components={components}
      >
        {linkCitations(normalizeDisplayMath(children))}
      </ReactMarkdown>
    </div>
  )
}

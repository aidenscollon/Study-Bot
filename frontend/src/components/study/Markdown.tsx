import 'katex/dist/katex.min.css'
import ReactMarkdown, { type Components } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { normalizeDisplayMath } from '../../lib/reply'

/**
 * Renders a reply: Markdown with GitHub tables (schedules) and LaTeX math via KaTeX
 * ($...$ inline, $$...$$ display; the tutor prompt asks for that syntax). One-line
 * $$...$$ equations are normalized to display form first (see normalizeDisplayMath).
 *
 * Raw HTML in replies is NOT rendered (react-markdown's default), so a model reply
 * can't inject markup or scripts into the page.
 */
const components: Components = {
  // Wide tables scroll sideways inside their own box instead of widening the page.
  table: ({ node: _node, ...props }) => (
    <div className="md-table-wrap">
      <table {...props} />
    </div>
  ),
  // Links from the model open in a new tab and can't reach back into this page.
  a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
}

export function Markdown({ children }: { children: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: true }]]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: 'ignore' }]]}
        components={components}
      >
        {normalizeDisplayMath(children)}
      </ReactMarkdown>
    </div>
  )
}

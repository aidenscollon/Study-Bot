import type { ReactNode } from 'react'

/** One legend entry: a small swatch matching the calendar block, and a label. */
export function LegendItem({ swatch, children }: { swatch: 'class' | 'session' | 'window'; children: ReactNode }) {
  return (
    <span className="legend-item">
      <span className={`legend-swatch legend-${swatch}`} /> {children}
    </span>
  )
}

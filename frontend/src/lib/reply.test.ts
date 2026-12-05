import { describe, expect, it } from 'vitest'
import { estimateTokens, normalizeDisplayMath, splitWhatChanged } from './reply'

describe('estimateTokens', () => {
  it('is about one token per four characters, and zero for blank text', () => {
    expect(estimateTokens('')).toBe(0)
    expect(estimateTokens('   ')).toBe(0)
    expect(estimateTokens('hi')).toBe(1)
    expect(estimateTokens('x'.repeat(400))).toBe(100)
  })
})

describe('splitWhatChanged', () => {
  it('splits off the What changed line of a refinement', () => {
    const { changes, body } = splitWhatChanged('**What changed:** Moved Monday to 19:00.\n\n## Assessment\nOk.')
    expect(changes).toBe('Moved Monday to 19:00.')
    expect(body).toBe('## Assessment\nOk.')
  })

  it('leaves other replies alone', () => {
    expect(splitWhatChanged('## Assessment\nOk.')).toEqual({ changes: null, body: '## Assessment\nOk.' })
  })
})

describe('normalizeDisplayMath', () => {
  it('turns a one-line $$...$$ into a display block', () => {
    expect(normalizeDisplayMath('Text\n$$W = W_0 + \\Delta W$$\nmore')).toBe('Text\n$$\nW = W_0 + \\Delta W\n$$\nmore')
  })

  it('leaves inline math, multi-line blocks and code blocks alone', () => {
    const text = 'Cost is $O(n^2)$.\n$$\nx\n$$\n```\n$$not math$$\n```'
    expect(normalizeDisplayMath(text)).toBe(text)
  })
})

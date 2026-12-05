import { describe, expect, it } from 'vitest'
import { estimateTokens, linkCitations, normalizeDisplayMath, snippetText, splitWhatChanged } from './reply'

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

describe('linkCitations', () => {
  it('turns each cited number into a citation link', () => {
    expect(linkCitations('Frozen [Source 1].')).toBe('Frozen [1](#cite-1).')
    expect(linkCitations('See [Source 2, Source 3] and [Sources 1 and 4].')).toBe(
      'See [2](#cite-2)[3](#cite-3) and [1](#cite-1)[4](#cite-4).',
    )
  })

  it('leaves real links and code blocks alone', () => {
    const text = '[Source 1](https://example.com)\n```\n[Source 2]\n```'
    expect(linkCitations(text)).toBe(text)
  })
})

describe('snippetText', () => {
  it('removes Markdown headings and table syntax', () => {
    expect(snippetText('# Understanding Low Rank ## Core idea: rank In linear algebra')).toBe(
      'Understanding Low Rank Core idea: rank In linear algebra')
    expect(snippetText('matrices: | Matrix | Dimensions (r = 8) | Parameters | | --- | --- | --- |')).toBe(
      'matrices: · Matrix · Dimensions (r = 8) · Parameters')
    // the backend cuts excerpts at 200 characters, sometimes inside a table rule
    expect(snippetText('Matrix | Parameters | | --- | --…')).toBe('Matrix · Parameters…')
  })
})

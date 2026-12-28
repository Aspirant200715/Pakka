import { describe, expect, it } from 'vitest'
import { initialChoice } from './BillCheck'

const p = (bill: string, quote: string | null, confidence: number) => ({
  bill_line_id: bill,
  quote_line_id: quote,
  method: 'prism' as const,
  confidence,
  needs_review: confidence < 0.9,
})

describe('initialChoice', () => {
  it('never pre-selects one quoted item for two bill lines', () => {
    expect(initialChoice([p('b1', 'l1', 1), p('b2', 'l2', 1), p('b3', 'l2', 0.68)])).toEqual({ b1: 'l1', b2: 'l2', b3: 'none' })
  })
  it('lets the more confident line keep the item regardless of order', () => {
    expect(initialChoice([p('b1', 'l1', 0.6), p('b2', 'l1', 0.95)])).toEqual({ b1: 'none', b2: 'l1' })
  })
  it('keeps unmatched lines as not in the quote', () => {
    expect(initialChoice([p('b1', null, 0)])).toEqual({ b1: 'none' })
  })
})

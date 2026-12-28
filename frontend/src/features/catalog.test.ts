import { describe, expect, it } from 'vitest'
import { parseRupees } from './DraftEditor'
import { suggest } from './catalog'

describe('suggest', () => {
  it('two letters are enough', () => {
    expect(suggest('ke')[0].label).toBe('Keyboard replacement')
  })
  it('matches a word inside the label', () => {
    expect(suggest('repl').map((s) => s.label)).toContain('Screen replacement')
  })
  it('matches Indian-language names', () => {
    expect(suggest('कीबो')[0].label).toBe('Keyboard replacement')
    expect(suggest('ব্যাট')[0].label).toBe('Battery replacement')
    expect(suggest('ಸರ್ವೀ')[0].label).toBe('Service charge')
  })
  it('falls back to fuzzy only for 3+ letters', () => {
    expect(suggest('kbrd').map((s) => s.label)).toContain('Keyboard replacement')
    expect(suggest('')).toEqual([])
  })
  it('caps the list', () => {
    expect(suggest('e').length).toBeLessThanOrEqual(6)
  })
})

describe('parseRupees', () => {
  it.each([
    ['1500', 150000],
    ['1,500', 150000],
    ['₹ 1,50,000.5', 15000050],
    ['0', 0],
  ])('%s -> %d paise', (input, paise) => {
    expect(parseRupees(input)).toBe(paise)
  })
  it.each(['', '-5', '1.234', 'abc', '1e3', '12345678901'])('rejects %s', (input) => {
    expect(parseRupees(input)).toBeNull()
  })
})

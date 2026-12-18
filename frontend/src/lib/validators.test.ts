import { describe, expect, it } from 'vitest'
import { validateAlias, validateUrl } from './validators'

describe('validateUrl', () => {
  it('accepts public http(s) URLs and treats empty input as neutral', () => {
    expect(validateUrl('https://github.com/fastapi/fastapi')).toBeNull()
    expect(validateUrl('http://8.8.8.8/')).toBeNull()
    expect(validateUrl('   ')).toBeNull()
  })

  it.each([
    'github.com',
    'ftp://example.com',
    'javascript:alert(1)',
    'http://localhost:3000',
    'http://127.0.0.1',
    'http://192.168.0.10',
    'http://172.20.1.1',
    'http://169.254.169.254',
    'http://[::1]/',
    'http://user:pw@example.com',
    'http://intranet',
  ])('rejects %s', (url) => {
    expect(validateUrl(url)).toEqual(expect.any(String))
  })
})

describe('validateAlias', () => {
  it('accepts well-formed aliases', () => {
    expect(validateAlias('my-link_01')).toBeNull()
    expect(validateAlias('')).toBeNull()
  })

  it.each(['api', 'DOCS', 'redoc', 'health', 'r', 'auth'])('blocks reserved word %s', (alias) => {
    expect(validateAlias(alias)).toMatch(/예약어/)
  })

  it.each(['ab', '-abc', 'has space', 'x'.repeat(33), '한글'])('rejects malformed %s', (alias) => {
    expect(validateAlias(alias)).toEqual(expect.any(String))
  })
})

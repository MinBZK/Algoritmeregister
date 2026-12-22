import { describe, expect, it } from 'vitest'

import { getOpenSourceLabel } from '../../../app/utils/open-source-label'
import { unescapeI18nParam } from '../../../app/utils/unescape-i18n-param'

describe('getOpenSourceLabel', () => {
  it('reads only the literal "true" as Ja', () => {
    expect(getOpenSourceLabel('true')).toBe('Ja')
    expect(getOpenSourceLabel('false')).toBe('Nee')
    expect(getOpenSourceLabel('')).toBe('Nee')
  })
})

describe('unescapeI18nParam', () => {
  it("undoes vue-i18n's parameter escaping", () => {
    expect(unescapeI18nParam('Veiligheidsregio&apos;s')).toBe(
      "Veiligheidsregio's"
    )
    expect(
      unescapeI18nParam('&lt;a href=&quot;&#x2F;x?y&#x3D;1&quot;&gt;')
    ).toBe('<a href="/x?y=1">')
  })

  it('unescapes &amp; last, so an escaped entity stays an entity', () => {
    expect(unescapeI18nParam('R&amp;D')).toBe('R&D')
    expect(unescapeI18nParam('&amp;apos;')).toBe('&apos;')
  })
})

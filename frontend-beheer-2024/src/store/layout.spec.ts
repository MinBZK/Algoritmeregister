import { describe, it, expect, beforeEach } from 'vitest'

import { useLayoutStore } from './layout'

describe('useLayoutStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('starts with both drawers closed', () => {
    const layout = useLayoutStore()
    expect(layout.showTemplateDrawer).toBe(false)
    expect(layout.showVersionDrawer).toBe(false)
  })

  it('allows opening the template drawer', () => {
    const layout = useLayoutStore()
    layout.showTemplateDrawer = true
    expect(layout.showTemplateDrawer).toBe(true)
    // Opening one drawer does not affect the other
    expect(layout.showVersionDrawer).toBe(false)
  })

  it('allows opening the version drawer independently', () => {
    const layout = useLayoutStore()
    layout.showVersionDrawer = true
    expect(layout.showVersionDrawer).toBe(true)
    expect(layout.showTemplateDrawer).toBe(false)
  })
})

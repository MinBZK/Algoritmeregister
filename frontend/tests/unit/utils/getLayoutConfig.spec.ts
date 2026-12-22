import { describe, it, expect } from 'vitest'

import getLayoutConfig from '../../../app/utils/getLayoutConfig'

describe('getLayoutConfig', () => {
  it.each(['v0_1', 'v0_4', 'v1_0'])(
    'returns a config object for known version %s',
    (version) => {
      const config = getLayoutConfig(version)
      expect(config).toBeTypeOf('object')
      expect(config).toBeTruthy()
    }
  )

  it('returns undefined for an unknown version', () => {
    expect(getLayoutConfig('v9_9')).toBeUndefined()
  })
})

import { describe, it, expect } from 'vitest'

import getStandardConfig from '../../../app/utils/getStandardConfig'

describe('getStandardConfig', () => {
  it.each(['v0_1', 'v0_4', 'v1_0'])(
    'returns a config object for known version %s',
    (version) => {
      const config = getStandardConfig(version)
      expect(config).toBeTypeOf('object')
      expect(config).toBeTruthy()
    }
  )

  it('returns undefined for an unknown version', () => {
    expect(getStandardConfig('v9_9')).toBeUndefined()
  })
})

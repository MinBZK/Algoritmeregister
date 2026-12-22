import { describe, it, expect } from 'vitest'

import { Role } from '@/types/role'
import { parseRoles } from './role'

describe('Role', () => {
  it('matches the role names issued by Keycloak and the backend', () => {
    expect({ ...Role }).toEqual({
      Disabled: 'disabled',
      AllGroups: 'all_groups',
      Administrator: 'admin',
      OrgDetail: 'orgdetail',
      ICTU: 'ictu',
      ROLE_1: 'role_1',
      ROLE_2: 'role_2',
      ContentEditor: 'content_editor',
    })
  })
})

describe('parseRoles', () => {
  it('hides the disabled and all_groups flags', () => {
    expect(parseRoles(['disabled', 'all_groups'])).toEqual([])
  })

  it('translates known roles to their Dutch labels', () => {
    expect(parseRoles(['admin', 'ictu', 'orgdetail'])).toEqual([
      'Beheerder',
      'ICTU',
      'Organisatiedetail',
    ])
  })

  it('passes unlabelled roles through unchanged and keeps order', () => {
    expect(parseRoles(['role_2', 'disabled', 'admin', 'role_1'])).toEqual([
      'role_2',
      'Beheerder',
      'role_1',
    ])
  })

  it('returns an empty list for a user without roles', () => {
    expect(parseRoles([])).toEqual([])
  })
})

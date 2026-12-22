import { Role } from '@/types/role'

const hiddenRoles: string[] = [Role.Disabled, Role.AllGroups]

const roleLabels: Record<string, string> = {
  [Role.Administrator]: 'Beheerder',
  [Role.ICTU]: 'ICTU',
  [Role.OrgDetail]: 'Organisatiedetail',
}

export const parseRoles = (roles: string[]): string[] =>
  roles
    .filter((role) => !hiddenRoles.includes(role))
    .map((role) => roleLabels[role] ?? role)

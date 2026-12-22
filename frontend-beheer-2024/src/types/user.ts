import type { components } from '.'
import { FastApiResponse } from '.'

export type User = components['schemas']['User']

export type UserUpdate = components['schemas']['KeycloakUserUpdate']
export type UserNew = components['schemas']['KeycloakUserNew']

export interface GetUserResponse extends FastApiResponse {
  data: User
}

export interface GetUsersResponse extends FastApiResponse {
  data: {
    users: User[]
    count: number
  }
}

export interface CreateUserResponse extends FastApiResponse {
  data: User
}

export interface UpdateUserResponse extends FastApiResponse {
  data: User
}

export interface DeleteUserResponse extends FastApiResponse {
  data: null
}

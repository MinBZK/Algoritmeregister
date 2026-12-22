import {
  CreateUserResponse,
  UpdateUserResponse,
  GetUsersResponse,
  GetUserResponse,
  DeleteUserResponse,
  User,
  UserNew,
  UserUpdate,
} from '@/types/user'
import { AxiosRequestConfig } from 'axios'
import { backendRequest } from '.'

export interface GetUserQuery {
  role?: string
  org?: string
  limit?: number
  skip?: number
  q?: string
}

export async function getMe(): Promise<GetUserResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: '/user/me',
  }
  return backendRequest(request)
}

export async function getUsers(
  query?: GetUserQuery
): Promise<GetUsersResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: '/user',
    params: query,
  }
  return backendRequest(request)
}

export const USERS_PAGE_SIZE = 50

export async function getAllUsers(
  query?: Omit<GetUserQuery, 'limit' | 'skip'>
): Promise<User[]> {
  const users: User[] = []
  for (let skip = 0; ; skip += USERS_PAGE_SIZE) {
    const { data } = await getUsers({ ...query, limit: USERS_PAGE_SIZE, skip })
    users.push(...data.users)
    if (data.users.length < USERS_PAGE_SIZE || users.length >= data.count) {
      return users
    }
  }
}

export async function createUser(user: UserNew): Promise<CreateUserResponse> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: '/user',
    data: user,
  }
  return backendRequest(request)
}

export async function getUser(user_id: string): Promise<GetUserResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `/user/${user_id}`,
  }
  return backendRequest(request)
}

export async function updateUser(
  user_id: string,
  user: UserUpdate
): Promise<UpdateUserResponse> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `/user/${user_id}`,
    data: user,
  }
  return backendRequest(request)
}

export async function deleteUser(user_id: string): Promise<DeleteUserResponse> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `/user/${user_id}`,
  }
  return backendRequest(request)
}

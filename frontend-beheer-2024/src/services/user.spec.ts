import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  getMe,
  getUsers,
  getAllUsers,
  USERS_PAGE_SIZE,
  getUser,
  createUser,
  updateUser,
  deleteUser,
} from './user'

vi.mock('axios')

describe('user service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('getMe → GET /user/me', async () => {
    await getMe()
    expect(axios).toHaveBeenCalledWith({ method: 'GET', url: '/user/me' })
  })

  it('getUsers → GET /user with optional query', async () => {
    await getUsers({ role: 'admin', limit: 10 })
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/user',
      params: { role: 'admin', limit: 10 },
    })
  })

  it('getAllUsers returns every user of an organisation with more than 10', async () => {
    const twelve = Array.from({ length: 12 }, (_, i) => ({ username: `u${i}` }))
    vi.mocked(axios).mockResolvedValueOnce({
      data: { users: twelve, count: 12 },
    } as never)

    const users = await getAllUsers({ org: 'org-a' })

    expect(users).toHaveLength(12)
    expect(axios).toHaveBeenCalledTimes(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/user',
      params: { org: 'org-a', limit: USERS_PAGE_SIZE, skip: 0 },
    })
  })

  it('getAllUsers keeps paging until the last page', async () => {
    const page = (n: number, from: number) =>
      Array.from({ length: n }, (_, i) => ({ username: `u${from + i}` }))
    vi.mocked(axios)
      .mockResolvedValueOnce({
        data: { users: page(50, 0), count: 63 },
      } as never)
      .mockResolvedValueOnce({
        data: { users: page(13, 50), count: 63 },
      } as never)

    const users = await getAllUsers({ role: 'all_groups' })

    expect(users).toHaveLength(63)
    expect(axios).toHaveBeenCalledTimes(2)
    expect(axios).toHaveBeenLastCalledWith({
      method: 'GET',
      url: '/user',
      params: { role: 'all_groups', limit: USERS_PAGE_SIZE, skip: 50 },
    })
  })

  it('getUser → GET /user/{id}', async () => {
    await getUser('u-1')
    expect(axios).toHaveBeenCalledWith({ method: 'GET', url: '/user/u-1' })
  })

  it('createUser → POST /user with body', async () => {
    const body = { username: 'alice', roles: ['admin'] }
    await createUser(body as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: '/user',
      data: body,
    })
  })

  it('updateUser → PUT /user/{id} with body', async () => {
    const body = { first_name: 'A' }
    await updateUser('u-1', body as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/user/u-1',
      data: body,
    })
  })

  it('deleteUser → DELETE /user/{id}', async () => {
    await deleteUser('u-1')
    expect(axios).toHaveBeenCalledWith({ method: 'DELETE', url: '/user/u-1' })
  })
})

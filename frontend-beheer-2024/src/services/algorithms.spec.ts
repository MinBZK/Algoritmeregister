import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'

vi.mock('axios')
// Pin MDS_VERSION to a known value so URL assertions are deterministic.
vi.mock('@/config/publication-standard', () => ({
  default: { preferredVersion: '1.0' },
}))

// Import after the mocks so MDS_VERSION resolves to 'v1_0'.
import {
  getAlgorithmList,
  getAlgorithm,
  createAlgorithm,
  updateAlgorithm,
  publishAlgorithm,
  releaseAlgorithm,
  retractAlgorithm,
  generatePreview,
  removeAlgorithm,
  getAlgorithmOwner,
  getAlgorithmVersions,
  getArchive,
  archiveAlgorithmVersion,
  unarchiveAlgorithmVersion,
  getAvailableActions,
  updateAlgorithmState,
  getTotalCount,
  getColumns,
  getCount,
  getCountWithFilledColumns,
} from './algorithms'

const org = { org_id: 'gm0001' } as never

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(axios).mockResolvedValue({ data: {} } as never)
})

describe('algorithm CRUD', () => {
  it('getAlgorithmList → GET v1_0/organizations/{org}/algorithms', async () => {
    await getAlgorithmList(org)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'v1_0/organizations/gm0001/algorithms',
    })
  })

  it('getAlgorithm → GET v1_0/organizations/{org}/algorithms/{lars}', async () => {
    await getAlgorithm(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'v1_0/organizations/gm0001/algorithms/l-1',
    })
  })

  it('createAlgorithm strips create_dt/created_by/lars/alg_version_id and uses data.standard_version for the URL', async () => {
    const data = {
      standard_version: '0.4',
      name: 'X',
      create_dt: new Date(),
      created_by: 'alice',
      lars: 'should-be-stripped',
      alg_version_id: 'should-be-stripped',
    }
    await createAlgorithm(org, data as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'v0_4/organizations/gm0001/algorithms',
      data: { standard_version: '0.4', name: 'X' },
    })
  })

  it('updateAlgorithm strips create_dt and lars but does not mutate the input', async () => {
    const input = {
      standard_version: '1.0',
      lars: 'in-input',
      create_dt: new Date('2024-01-01'),
      name: 'Y',
    }
    await updateAlgorithm(org, 'l-1', input as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'v1_0/organizations/gm0001/algorithms/l-1',
      data: { standard_version: '1.0', name: 'Y' },
    })
    // input keeps its original keys (copy, not mutate)
    expect(input.lars).toBe('in-input')
    expect(input.create_dt).toBeInstanceOf(Date)
  })

  it('publishAlgorithm → PUT .../{lars}/publish', async () => {
    await publishAlgorithm(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/publish',
    })
  })

  it('releaseAlgorithm → PUT .../{lars}/release', async () => {
    await releaseAlgorithm(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/release',
    })
  })

  it('retractAlgorithm → DELETE .../published-algorithms/{lars}/retract', async () => {
    await retractAlgorithm(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'v1_0/organizations/gm0001/published-algorithms/l-1/retract',
    })
  })

  it('generatePreview → GET .../{lars}/preview', async () => {
    await generatePreview(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/preview',
    })
  })

  it('removeAlgorithm → DELETE .../{lars}/remove', async () => {
    await removeAlgorithm(org, 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/remove',
    })
  })

  it('getAlgorithmOwner → GET /algoritme/find/{lars}', async () => {
    await getAlgorithmOwner('l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/algoritme/find/l-1',
    })
  })
})

describe('algorithm versions and archive', () => {
  it('getAlgorithmVersions defaults include_archived=true', async () => {
    await getAlgorithmVersions('gm0001', 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisations/gm0001/algorithms/l-1/versions?include_archived=true',
    })
  })

  it('getAlgorithmVersions respects include_archived=false', async () => {
    await getAlgorithmVersions('gm0001', 'l-1', false)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisations/gm0001/algorithms/l-1/versions?include_archived=false',
    })
  })

  it('getArchive → GET /organisations/{org}/algorithms/archived-versions', async () => {
    await getArchive('gm0001')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisations/gm0001/algorithms/archived-versions',
    })
  })

  it('archiveAlgorithmVersion → PUT .../{lars}/archive_version with version body', async () => {
    await archiveAlgorithmVersion('gm0001', 'l-1', 'v-2')
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/archive_version',
      data: { algorithm_version_id: 'v-2' },
    })
  })

  it('unarchiveAlgorithmVersion → PUT .../{lars}/unarchive_version with version body', async () => {
    await unarchiveAlgorithmVersion('gm0001', 'l-1', 'v-2')
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'v1_0/organizations/gm0001/algorithms/l-1/unarchive_version',
      data: { algorithm_version_id: 'v-2' },
    })
  })
})

describe('algorithm state and actions', () => {
  it('getAvailableActions omits params when no version provided', async () => {
    await getAvailableActions('gm0001', 'l-1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisations/gm0001/algorithms/l-1/available-actions',
      params: undefined,
    })
  })

  it('getAvailableActions sends algorithm_version_id when provided', async () => {
    await getAvailableActions('gm0001', 'l-1', 'v-2')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisations/gm0001/algorithms/l-1/available-actions',
      params: { algorithm_version_id: 'v-2' },
    })
  })

  it('updateAlgorithmState → PUT .../{lars}/state/{action.key}', async () => {
    await updateAlgorithmState('gm0001', 'l-1', {
      key: 'release_to_2',
    } as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/organisations/gm0001/algorithms/l-1/state/release_to_2',
      params: undefined,
    })
  })

  it('updateAlgorithmState forwards algorithm_version_id when provided', async () => {
    await updateAlgorithmState(
      'gm0001',
      'l-1',
      { key: 'release_to_2' } as never,
      'v-2'
    )
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/organisations/gm0001/algorithms/l-1/state/release_to_2',
      params: { algorithm_version_id: 'v-2' },
    })
  })
})

describe('algorithm aggregates', () => {
  it('getTotalCount → GET /algoritme/total-count', async () => {
    await getTotalCount()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/algoritme/total-count',
    })
  })

  it('getColumns → GET /columns/', async () => {
    await getColumns()
    expect(axios).toHaveBeenCalledWith({ method: 'GET', url: '/columns/' })
  })

  it('getCount → GET /db-count/{column}', async () => {
    await getCount('name')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/db-count/name',
    })
  })

  it('getCountWithFilledColumns → GET /completeness/ with columns param', async () => {
    await getCountWithFilledColumns(['a', 'b'])
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/completeness/',
      params: { columns: ['a', 'b'] },
    })
  })
})

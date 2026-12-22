import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  getAssets,
  getAssetConstraints,
  uploadAsset,
  updateAsset,
  deleteAsset,
  replaceAssetFile,
} from './ak-assets'

vi.mock('axios')

function file(name: string, type: string): File {
  return new File([new Blob(['x'], { type })], name, { type })
}

describe('ak-assets service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('getAssets → GET cms/assets without params by default', async () => {
    await getAssets()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/assets',
      params: undefined,
    })
  })

  it('getAssets → GET cms/assets with needs_attention when requested', async () => {
    await getAssets(true)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/assets',
      params: { needs_attention: true },
    })
  })

  it('getAssetConstraints → GET cms/assets/constraints', async () => {
    await getAssetConstraints()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/assets/constraints',
    })
  })

  it('uploadAsset → POST cms/assets with the file, alt text and flag as multipart', async () => {
    await uploadAsset(file('x.png', 'image/png'), 'Een beschrijving', false)

    expect(axios).toHaveBeenCalledTimes(1)
    const call = vi.mocked(axios).mock.calls[0][0]
    expect(call.method).toBe('POST')
    expect(call.url).toBe('cms/assets')

    const body = call.data as FormData
    expect((body.get('file') as File).name).toBe('x.png')
    expect(body.get('alt_text')).toBe('Een beschrijving')
    expect(body.get('is_decorative')).toBe('false')
  })

  it('uploadAsset → omits alt_text entirely when empty (decorative image)', async () => {
    await uploadAsset(file('x.png', 'image/png'), '', true)

    const call = vi.mocked(axios).mock.calls[0][0]
    const body = call.data as FormData
    expect(body.has('alt_text')).toBe(false)
    expect(body.get('is_decorative')).toBe('true')
  })

  it('replaceAssetFile → PUT cms/assets/{id}/file with file, title and confirmation', async () => {
    await replaceAssetFile(7, file('v2.pdf', 'application/pdf'), {
      title: 'Handreiking',
      a11yConfirmed: true,
    })

    const call = vi.mocked(axios).mock.calls[0][0]
    expect(call.method).toBe('PUT')
    expect(call.url).toBe('cms/assets/7/file')
    const body = call.data as FormData
    expect((body.get('file') as File).name).toBe('v2.pdf')
    expect(body.get('title')).toBe('Handreiking')
    expect(body.get('a11y_confirmed')).toBe('true')
  })

  it('replaceAssetFile → leaves the title out when empty, so the old one stays', async () => {
    await replaceAssetFile(7, file('v2.pdf', 'application/pdf'), {
      title: '',
      a11yConfirmed: true,
    })

    const body = vi.mocked(axios).mock.calls[0][0].data as FormData
    expect(body.has('title')).toBe(false)
  })

  it('updateAsset → PUT cms/assets/{id} with body', async () => {
    const asset = { alt_text: 'Nieuw' }
    await updateAsset(1, asset as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'cms/assets/1',
      data: asset,
    })
  })

  it('deleteAsset → DELETE cms/assets/{id}', async () => {
    await deleteAsset(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'cms/assets/1',
    })
  })
})

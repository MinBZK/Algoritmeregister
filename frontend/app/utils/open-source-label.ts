// The open_source filter's key/value is the raw "true"/"false" the backend
export type OpenSourceOption = 'Ja' | 'Nee'

export function getOpenSourceLabel(value: string): OpenSourceOption {
  return value === 'true' ? 'Ja' : 'Nee'
}

/**
 * Canonical paths for algorithm and organisation pages, so a link can point
 * straight at the URL `app/middleware/redirect.global.ts` would otherwise 302 to.
 *
 * The path must match what that middleware builds BYTE FOR BYTE; one character
 * of difference and it redirects anyway. Hence the middleware imports `slugify`
 * and `organisatiePath` from here rather than keeping its own copies, and the
 * pages build their rel=canonical from the same functions.
 *
 * `hierarchy_path` has three states and the difference matters:
 *   "a/b"  -> resolved, the organisation has ancestors
 *   ""     -> resolved, the organisation has no parent
 *   absent -> this endpoint did not resolve it; fall back to the short form.
 * Treating absent as "" builds a URL that renders 200 without redirecting and
 * carries no canonical, i.e. a second indexable URL for the same algorithm.
 */

export const slugify = (stringValue: string) => {
  let value = stringValue.toLowerCase()
  value = value.replaceAll(/[^a-zA-Z0-9 ]/g, '')
  // Some names have two spaces; this keeps that from becoming '--'.
  value = value.replaceAll('  ', '-')
  value = value.replaceAll(' ', '-')

  let end = value.length
  while (end > 0 && value[end - 1] === '-') end--
  return value.slice(0, end)
}

export const algoritmePath = (algoritme: {
  lars: string
  org_id: string
  name: string
  hierarchy_path?: string
}) => {
  const prefix = algoritme.hierarchy_path ? `${algoritme.hierarchy_path}/` : ''
  return `/algoritme/${prefix}${algoritme.org_id}/${algoritme.lars}/${slugify(
    algoritme.name
  )}`
}

/**
 * Organisations canonicalise differently from algorithms: with ancestors the
 * slug is slugify(name), without them it is the organisation's own `code`. The
 * two are not interchangeable -- gm1900's code is "gemeente-súdwest-fryslân"
 * (accents kept) where slugify(name) gives "gemeente-sdwest-frysln" -- so `code`
 * cannot be derived and has to come from the payload.
 */
export const organisatiePath = (org: {
  org_id: string
  code?: string
  name?: string
  hierarchy_path?: string
}) =>
  org.hierarchy_path
    ? `/organisatie/${org.hierarchy_path}/${org.org_id}/${slugify(org.name ?? '')}`
    : `/organisatie/${org.org_id}/${org.code ?? slugify(org.name ?? '')}`

/**
 * Canonical organisation link, or the short redirecting form when the payload
 * cannot build one. Same three-state `hierarchy_path` contract as algorithms.
 */
export const organisatieLink = (org: {
  org_id?: unknown
  code?: unknown
  organization?: unknown
  hierarchy_path?: unknown
}) => {
  const orgId = asString(org.org_id)
  const hierarchy = org.hierarchy_path
  if (!orgId || typeof hierarchy !== 'string') return `/organisatie/${orgId}`
  const name = asString(org.organization)
  const code = asString(org.code)
  if (hierarchy && !name) return `/organisatie/${orgId}`
  if (!hierarchy && !code) return `/organisatie/${orgId}`
  return organisatiePath({
    org_id: orgId,
    code,
    name,
    hierarchy_path: hierarchy,
  })
}

/**
 * Takes `unknown` rather than strings because `Algoritme` carries an index
 * signature and `AlgoritmeVersionTemplate` has no `lars`, so neither satisfies a
 * strict signature. Anything unusable falls back to the short redirecting form.
 */
const asString = (value: unknown) => (typeof value === 'string' ? value : '')

export const algoritmeLink = (algoritme: {
  lars?: unknown
  org_id?: unknown
  name?: unknown
  hierarchy_path?: unknown
}) => {
  const lars = asString(algoritme.lars)
  const orgId = asString(algoritme.org_id)
  const name = asString(algoritme.name)
  const resolved = typeof algoritme.hierarchy_path === 'string'
  if (!lars || !orgId || !name || !resolved) return `/algoritme/${lars}`
  return algoritmePath({
    lars,
    org_id: orgId,
    name,
    hierarchy_path: algoritme.hierarchy_path as string,
  })
}

// Two families of organisation identifier used in public URLs: TOOI-style
// prefixed codes, and the plain numeric ones (self-assigned ids).
//
// Deliberately NOT /g. A global regex kept in a module constant is stateful
// through `lastIndex`, so calling `.test()` on it repeatedly alternates
// true/false for the same input -- which previously sent every other request
// down the wrong redirect branch in redirect.global.ts.
const PREFIXED_ORG_ID =
  /^(?:gm\d{4}|mnre\d{4}|oorg\d{5}|pv\d{2}|so\d{4}|ws\d{4}|zb\d{6})$/
const NUMERIC_ORG_ID = /^\d{6,12}$/

export const isOrgId = (value: string): boolean =>
  PREFIXED_ORG_ID.test(value) || NUMERIC_ORG_ID.test(value)

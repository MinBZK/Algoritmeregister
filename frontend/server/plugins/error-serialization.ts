export default defineNitroPlugin((nitroApp) => {
  // Hook into error handling to ensure errors are serializable
  nitroApp.hooks.hook('render:html', (_, { event }) => {
    // Sanitize error objects in the event context
    if (event?.context?._errors) {
      const errors = event.context._errors
      for (const key in errors) {
        const error = errors[key]
        // Deep sanitize the entire error object
        errors[key] = sanitizeError(error)
      }
    }
  })
})

function isPlainObject(obj: any): boolean {
  if (typeof obj !== 'object' || obj === null) return false
  // Check if it's a plain object (not an Error instance, Response, etc.)
  const proto = Object.getPrototypeOf(obj)
  return proto === null || proto === Object.prototype
}

export function sanitizeError(
  error: any,
  seen: WeakSet<object> = new WeakSet()
): any {
  if (!error) return error

  // Cycle guard: a self-referential error (`error.self = error`, or any back-edge)
  // would otherwise recurse through extractSafeProperties until the stack blows.
  // Mark every object currently being serialized and short-circuit a repeat.
  if (typeof error === 'object') {
    if (seen.has(error)) return '[Circular]'
    seen.add(error)
  }

  // If it's already a plain object, deep clone it to ensure nested objects are also plain
  if (isPlainObject(error)) {
    try {
      // Use JSON parse/stringify for deep cloning and ensuring plain objects
      return JSON.parse(JSON.stringify(error))
    } catch {
      // If JSON serialization fails, manually extract safe properties
      return extractSafeProperties(error, seen)
    }
  }

  // For non-plain objects (Error instances, Response objects, etc.)
  return extractSafeProperties(error, seen)
}

type SafeFieldSpec = {
  key: 'statusCode' | 'statusMessage' | 'message' | 'fatal' | 'unhandled'
  // Source keys to try on the original object, in priority order.
  from: string[]
  default: unknown
  transform?: (value: unknown) => unknown
}

// One entry per safe-copied scalar field, in the same priority order the original
// if/else-if chain checked them in.
const SAFE_FIELD_SPECS: SafeFieldSpec[] = [
  { key: 'statusCode', from: ['statusCode', 'status'], default: 500 },
  {
    key: 'statusMessage',
    from: ['statusMessage', 'message'],
    default: 'Internal Server Error',
  },
  { key: 'message', from: ['message'], default: 'An error occurred' },
  { key: 'fatal', from: ['fatal'], default: false, transform: Boolean },
  { key: 'unhandled', from: ['unhandled'], default: false, transform: Boolean },
]

function pickSafeField(obj: any, spec: SafeFieldSpec): unknown {
  for (const sourceKey of spec.from) {
    if (sourceKey in obj) {
      return spec.transform ? spec.transform(obj[sourceKey]) : obj[sourceKey]
    }
  }
  return spec.default
}

// Whether/how to copy one arbitrary (non-safe-field) property: primitives and `null`
// copy as-is, nested objects are sanitized recursively, everything else (functions,
// symbols, `undefined`, or a nested object whose sanitization throws) is dropped.
function sanitizedPrimitiveValue(
  value: unknown,
  seen: WeakSet<object>
): { include: true; value: unknown } | { include: false } {
  const type = typeof value
  if (type === 'string' || type === 'number' || type === 'boolean') {
    return { include: true, value }
  }
  if (value === null) {
    return { include: true, value: null }
  }
  if (type === 'object') {
    try {
      return { include: true, value: sanitizeError(value, seen) }
    } catch {
      return { include: false }
    }
  }
  return { include: false }
}

function extractOtherPrimitiveProperties(
  obj: any,
  safe: any,
  seen: WeakSet<object>
): void {
  try {
    for (const key in obj) {
      if (key in safe) continue
      const result = sanitizedPrimitiveValue(obj[key], seen)
      if (result.include) {
        safe[key] = result.value
      }
    }
  } catch {
    // If iteration fails, just use what we have
  }
}

export function extractSafeProperties(
  obj: any,
  seen: WeakSet<object> = new WeakSet()
): any {
  const safe: any = {}

  for (const spec of SAFE_FIELD_SPECS) {
    safe[spec.key] = pickSafeField(obj, spec)
  }

  if ('data' in obj && obj.data) {
    // Recursively sanitize the data property
    safe.data = sanitizeError(obj.data, seen)
  }

  extractOtherPrimitiveProperties(obj, safe, seen)

  return safe
}

// Vitest loads itself twice on Windows when the working directory starts with a lowercase
// drive letter (c:\, as VS Code terminals often do), and every spec then fails on `describe`
// with "reading 'config'". https://github.com/vitest-dev/vitest/issues/5251
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

process.chdir(process.cwd().replace(/^[a-z]:/, (drive) => drive.toUpperCase()))
await import(
  pathToFileURL(join(process.cwd(), 'node_modules/vitest/vitest.mjs')).href
)

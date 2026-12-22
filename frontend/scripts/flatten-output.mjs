// Replace symlinks in .output/server/node_modules with real copies.
//
// When the dependency tree contains multiple versions of the same package
// (e.g. hookable 5.x for nitropack vs 6.x for nuxt), Nitro emits a versioned
// `.nitro/<pkg>@<version>` store and symlinks package dirs into it. Those
// symlinks do not survive the GitLab artifact -> image build transport, which
// crashes the pod at startup with ERR_MODULE_NOT_FOUND. Materialising the
// links keeps module resolution identical while making .output copy-safe.
import { cpSync, existsSync, readdirSync, realpathSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(
  new URL('../.output/server/node_modules', import.meta.url)
)

if (!existsSync(root)) {
  process.exit(0)
}

function* symlinks(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name)
    if (entry.isSymbolicLink()) yield path
    else if (entry.isDirectory()) yield* symlinks(path)
  }
}

let flattened = 0
for (const link of [...symlinks(root)]) {
  const target = realpathSync(link)
  rmSync(link)
  cpSync(target, link, { recursive: true, dereference: true })
  flattened++
}

rmSync(join(root, '.nitro'), { recursive: true, force: true })

const leftover = [...symlinks(root)]
if (leftover.length > 0) {
  console.error(
    `flatten-output: ${leftover.length} symlink(s) remain:`,
    leftover
  )
  process.exit(1)
}
console.log(
  `flatten-output: materialised ${flattened} symlink(s), removed .nitro store`
)

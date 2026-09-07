import { readdir, readFile, stat, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { optimize } from 'svgo'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const rootDir = path.resolve(__dirname, '..')
const svgRoot = path.join(rootDir, 'public', 'picture')

const bytesToKb = (bytes) => `${(bytes / 1024).toFixed(1)} KB`

const walk = async (dir, collected = []) => {
  const entries = await readdir(dir, { withFileTypes: true })
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      await walk(fullPath, collected)
      continue
    }
    if (entry.isFile() && entry.name.toLowerCase().endsWith('.svg')) {
      collected.push(fullPath)
    }
  }
  return collected
}

const run = async () => {
  const files = await walk(svgRoot)
  const results = []

  for (const file of files) {
    const before = (await stat(file)).size
    const input = await readFile(file, 'utf8')
    const optimized = optimize(input, {
      multipass: true,
      path: file,
      js2svg: {
        pretty: false,
      },
      plugins: [
        {
          name: 'preset-default',
          params: {
            overrides: {
              cleanupIds: false,
            },
          },
        },
      ],
    })

    if (optimized.error) {
      throw new Error(`Failed to optimize ${file}: ${optimized.error}`)
    }

    const output = optimized.data
    if (output !== input) {
      await writeFile(file, output, 'utf8')
    }

    const after = Buffer.byteLength(output, 'utf8')
    results.push({
      file: path.relative(rootDir, file),
      before,
      after,
      saved: before - after,
    })
  }

  results.sort((a, b) => b.saved - a.saved)
  console.table(
    results.slice(0, 30).map((item) => ({
      file: item.file,
      before: bytesToKb(item.before),
      after: bytesToKb(item.after),
      saved: bytesToKb(item.saved),
    })),
  )

  const totalBefore = results.reduce((sum, item) => sum + item.before, 0)
  const totalAfter = results.reduce((sum, item) => sum + item.after, 0)
  console.log(
    `Optimized ${results.length} SVGs: ${bytesToKb(totalBefore)} -> ${bytesToKb(totalAfter)} saved ${bytesToKb(totalBefore - totalAfter)}`,
  )
}

run().catch((error) => {
  console.error(error)
  process.exitCode = 1
})

import { readdir, mkdir, stat } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import sharp from 'sharp'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const rootDir = path.resolve(__dirname, '..')

const bytesToKb = (bytes) => `${(bytes / 1024).toFixed(1)} KB`

const ensureDir = async (dir) => {
  await mkdir(dir, { recursive: true })
}

const fileSize = async (file) => {
  const info = await stat(file)
  return info.size
}

const optimizeWebp = async ({ input, output, width, quality }) => {
  await ensureDir(path.dirname(output))

  const before = await fileSize(input)
  await sharp(input)
    .rotate()
    .resize({ width, withoutEnlargement: true })
    .webp({ quality })
    .toFile(output)
  const after = await fileSize(output)

  return {
    input: path.relative(rootDir, input),
    output: path.relative(rootDir, output),
    before,
    after,
    saved: before - after,
  }
}

const optimizeFavicon = async ({ input, output, size }) => {
  await ensureDir(path.dirname(output))

  const before = await fileSize(input)
  await sharp(input)
    .rotate()
    .resize(size, size, {
      fit: 'contain',
      background: { r: 0, g: 0, b: 0, alpha: 0 },
      withoutEnlargement: false,
    })
    .png({ compressionLevel: 9, adaptiveFiltering: true })
    .toFile(output)
  const after = await fileSize(output)

  return {
    input: path.relative(rootDir, input),
    output: path.relative(rootDir, output),
    before,
    after,
    saved: before - after,
  }
}

const run = async () => {
  const pictureDir = path.join(rootDir, 'public', 'picture')
  const optimizedDir = path.join(pictureDir, 'optimized')
  const helpDir = path.join(pictureDir, 'help')
  const optimizedHelpDir = path.join(helpDir, 'optimized')
  const iconsDir = path.join(rootDir, 'public', 'icons')

  const tasks = [
    optimizeWebp({
      input: path.join(pictureDir, 'HomepageIntroduction_3.jpg'),
      output: path.join(optimizedDir, 'HomepageIntroduction_3.webp'),
      width: 1920,
      quality: 72,
    }),
    ...['SIGS', 'HIGS', 'MIGS', 'VIGS', 'OTHERS'].map((name) =>
      optimizeWebp({
        input: path.join(pictureDir, `Introduction_${name}.png`),
        output: path.join(optimizedDir, `Introduction_${name}.webp`),
        width: 800,
        quality: 72,
      }),
    ),
  ]

  const helpImages = (await readdir(helpDir, { withFileTypes: true }))
    .filter((entry) => entry.isFile() && entry.name.toLowerCase().endsWith('.webp'))
    .map((entry) => entry.name)

  for (const fileName of helpImages) {
    tasks.push(
      optimizeWebp({
        input: path.join(helpDir, fileName),
        output: path.join(optimizedHelpDir, fileName),
        width: 1200,
        quality: 70,
      }),
    )
  }

  const faviconInput = path.join(iconsDir, 'favicon.png')
  tasks.push(
    optimizeFavicon({
      input: faviconInput,
      output: path.join(iconsDir, 'favicon-32x32.png'),
      size: 32,
    }),
    optimizeFavicon({
      input: faviconInput,
      output: path.join(iconsDir, 'favicon-64x64.png'),
      size: 64,
    }),
  )

  const results = await Promise.all(tasks)
  const totalBefore = results.reduce((sum, item) => sum + item.before, 0)
  const totalAfter = results.reduce((sum, item) => sum + item.after, 0)

  console.table(
    results.map((item) => ({
      output: item.output,
      before: bytesToKb(item.before),
      after: bytesToKb(item.after),
      saved: bytesToKb(item.saved),
    })),
  )
  console.log(
    `Optimized ${results.length} images: ${bytesToKb(totalBefore)} -> ${bytesToKb(totalAfter)} saved ${bytesToKb(totalBefore - totalAfter)}`,
  )
}

run().catch((error) => {
  console.error(error)
  process.exitCode = 1
})

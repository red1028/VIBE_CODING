// Write HWPX with the pinned local kordoc engine. No network, no npx, no OCR downloads.
// argv: <engine dist/index.js> <request.json> <output.hwpx>
// request.json: {"markdown": "...", "options": {...markdownToHwpx options...}}
import { pathToFileURL } from 'node:url';
import { readFile, writeFile } from 'node:fs/promises';
const [engine, requestPath, outputPath] = process.argv.slice(2);
try {
  const { markdownToHwpx, validateHwpx } = await import(pathToFileURL(engine).href);
  const request = JSON.parse(await readFile(requestPath, 'utf-8'));
  const warnings = [];
  const options = { ...(request.options || {}) };
  if (options.templatePath) {            // agency form (기관 서식 견본)
    options.template = await readFile(options.templatePath);
    delete options.templatePath;
  }
  const buffer = await markdownToHwpx(request.markdown, { ...options, warnings });
  const bytes = new Uint8Array(buffer);
  const check = await validateHwpx(bytes);
  await writeFile(outputPath, bytes);
  process.stdout.write(JSON.stringify({ success: true, valid: check.ok, issues: check.issues, warnings }));
} catch (error) {
  process.stdout.write(JSON.stringify({ success: false, code: 'WRITER_ERROR', message: String(error && error.message || error).slice(0, 300) }));
  process.exitCode = 1;
}

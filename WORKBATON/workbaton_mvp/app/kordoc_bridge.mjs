// Invoked only with a pinned, local engine. Never calls npx, a server, or OCR downloads.
import { pathToFileURL } from 'node:url';
import { readFile } from 'node:fs/promises';
const [engine, source] = process.argv.slice(2);
try {
  const { parse } = await import(pathToFileURL(engine).href);
  const result = await parse(await readFile(source), {
    ocr: false, images: false, layoutTables: 'keep', tableFormat: 'gfm',
    keepTrailingEmptyCols: true, includeFieldPlaceholders: true
  });
  process.stdout.write(JSON.stringify({success: result.success, blocks: result.blocks,
    metadata: result.metadata, warnings: result.warnings, code: result.code}));
} catch {
  process.stdout.write(JSON.stringify({success: false, code: 'PARSER_ERROR'}));
  process.exitCode = 1;
}

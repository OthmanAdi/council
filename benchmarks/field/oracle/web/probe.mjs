/** Render the one input with the actual Marked implementation in this working copy. */
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
const { marked } = await import(pathToFileURL(join(process.cwd(), 'src/marked.ts')));
process.stdout.write(JSON.stringify(marked.parse(process.argv[2])));

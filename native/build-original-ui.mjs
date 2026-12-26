import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const native = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(native);
const output = path.join(native, 'frontend/dist');

fs.rmSync(output, { recursive: true, force: true });
fs.mkdirSync(output, { recursive: true });

for (const name of ['index.html', 'styles.css', 'logos.js', 'app.js', 'ui-font.woff2', 'doomsday-background.webp', 'THIRD-PARTY-LICENSES.txt', 'INTER-LICENSE.txt']) {
  const source = path.join(root, 'app_ui', name);
  if (fs.existsSync(source)) fs.copyFileSync(source, path.join(output, name));
}
console.log('Synced revamped ZeroScript Studio UI into native/frontend/dist.');

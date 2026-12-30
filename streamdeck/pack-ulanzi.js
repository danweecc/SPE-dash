// Zips the built Ulanzi Studio plugin, folder included, ready to unzip into Studio's Plugins folder.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { zipSync } from 'fflate';

const DIR = 'com.ulanzi.spedash.ulanziPlugin';
const files = {};
for (const f of readdirSync(DIR, { recursive: true, withFileTypes: true })) {
  if (!f.isFile()) continue;
  const path = `${f.parentPath}/${f.name}`.replaceAll('\\', '/');
  files[path] = readFileSync(path);
}
mkdirSync('dist', { recursive: true });
writeFileSync(`dist/${DIR}.zip`, zipSync(files));
console.log(`dist/${DIR}.zip`, Object.keys(files));

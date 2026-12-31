// Zips the built Ulanzi Studio plugin, folder included, ready to unzip into Studio's Plugins folder.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { zipSync } from 'fflate';

const DIR = 'com.ulanzi.spedash.ulanziPlugin';
// The download's name; the folder inside keeps the plugin's ID.
const OUT = 'dist/SPE-Dash-Ulanzi.zip';
const files = {};
for (const f of readdirSync(`ulanzi/${DIR}`, { recursive: true, withFileTypes: true })) {
  if (!f.isFile()) continue;
  const path = `${f.parentPath}/${f.name}`.replaceAll('\\', '/');
  files[path.replace(/^ulanzi\//, '')] = readFileSync(path);
}
mkdirSync('dist', { recursive: true });
writeFileSync(OUT, zipSync(files));
console.log(OUT, Object.keys(files));

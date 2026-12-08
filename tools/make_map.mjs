// Builds data/map.json for the pilgrim map: land shapes of South Asia (Natural Earth, public domain,
// via the world-atlas package) with no political borders, plus the projected position of every
// sacred place in data/explore.json. Run by tools/build.py when Node and tools/node_modules exist:
//   cd tools && npm install && cd .. && python3 tools/build.py
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {feature} from 'topojson-client';
import {geoConicConformal, geoPath} from 'd3-geo';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const land = JSON.parse(fs.readFileSync(path.join(ROOT, 'tools/node_modules/world-atlas/land-50m.json'), 'utf8'));
const explore = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/explore.json'), 'utf8'));

const W = 1000;
const BOX = {w: 64.5, e: 98.5, s: 5.5, n: 37.5};   // the subcontinent, Tibet's Kailash to Kanyakumari
const ring = [];
for (let x = BOX.w; x <= BOX.e; x += 0.5) ring.push([x, BOX.s]);
for (let y = BOX.s; y <= BOX.n; y += 0.5) ring.push([BOX.e, y]);
for (let x = BOX.e; x >= BOX.w; x -= 0.5) ring.push([x, BOX.n]);
for (let y = BOX.n; y >= BOX.s; y -= 0.5) ring.push([BOX.w, y]);
const frame = {type: 'MultiPoint', coordinates: ring};

const proj = geoConicConformal().parallels([12, 28]).rotate([-81.5, 0]);
proj.fitWidth(W, frame);
const H = Math.ceil(geoPath(proj).bounds(frame)[1][1]);
proj.clipExtent([[0, 0], [W, H]]);

const d = geoPath(proj).digits(1)(feature(land, land.objects.land));
const pins = {}, off = [];
for (const p of explore.places) {
  const xy = proj([p.lon, p.lat]);
  if (!xy || xy[0] < 4 || xy[0] > W - 4 || xy[1] < 4 || xy[1] > H - 4) off.push(p.id);
  else pins[p.id] = [+xy[0].toFixed(1), +xy[1].toFixed(1)];
}
fs.writeFileSync(path.join(ROOT, 'data/map.json'),
  JSON.stringify({w: W, h: H, land: d, pins, off, credit: 'Land shapes: Natural Earth (public domain)'}));
console.log(`map: ${W}x${H}, land path ${(d.length / 1024).toFixed(0)} KB, ${Object.keys(pins).length} pins, ${off.length} beyond the map (${off.join(', ')})`);

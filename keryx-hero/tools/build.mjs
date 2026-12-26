#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (rel) => fs.readFile(path.join(root, rel), 'utf8');

const markup = (await read('hero-markup.html')).trim();
const css = await read('keryx-hero.css');
const js = await read('keryx-hero-25d.js');
const template = await read('demo.template.html');

const assetFiles = {
  sceneBackdrop: 'assets/keryx-night-pond.webp',
  sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
  petalSprite: 'assets/petal-sheet.webp',
  kerkIcon: 'assets/kerk-icon.webp',
  kerkHero: 'assets/kerk-route-a/hero.jpg',
  turnSheet: 'assets/kerk-route-a/turn-sheet.jpg',
  diveSheet: 'assets/kerk-route-a/dive-sheet.jpg',
  idleSheet: 'assets/kerk-route-a/idle-sheet.jpg',
  notesSheet: 'assets/kerk-route-a/notes.jpg',
  rippleDing: 'assets/kerk-route-a/ripple-ding.jpg',
  codeFishSheet: 'assets/kerk-route-a/code-fish.jpg',
  waterRipplesSheet: 'assets/kerk-route-a/water-ripples.jpg'
};

const mime = {
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2'
};

async function dataUri(rel) {
  const bytes = await fs.readFile(path.join(root, rel));
  const ext = path.extname(rel).toLowerCase();
  return `data:${mime[ext] || 'application/octet-stream'};base64,${bytes.toString('base64')}`;
}

const DEMO_LINKS = { enter: 'http://127.0.0.1:8000/workspace/#generate', docs: 'http://127.0.0.1:8000/api/docs' };
const COVER_LINKS = { enter: '/workspace/#generate', docs: '/api/docs' };

const queryHelper = `(function () {
  var q = new URLSearchParams(location.search);
  var cfg = window.KERYX_HERO_CONFIG || (window.KERYX_HERO_CONFIG = {});
  if (q.get('motion') === 'static') cfg.reducedMotion = 'static';
  if (q.get('autoplay') === '0') cfg.autoplay = false;
  if (q.get('sound') === '1') cfg.sound = true;
  if (q.get('beak') === 'yellow') cfg.beakColor = 'yellow';
  if (q.get('beak') === 'black') cfg.beakColor = 'black';
  if (q.get('fallback') === '1') cfg.assets = {};
})();`;

const demoScript = `(function () {
  /* Demo-only guard for hash placeholders. Real Keryx covers use path URLs. */
  document.addEventListener('click', function (event) {
    var link = event.target && event.target.closest ? event.target.closest('.keryx-hero a[href^="#"]') : null;
    if (!link) return;
    var href = link.getAttribute('href');
    if (!href || href.length < 2) return;
    if (!document.querySelector(href)) event.preventDefault();
  });
})();`;

async function buildSingle(outFile, links) {
  const assets = {};
  for (const [key, rel] of Object.entries(assetFiles)) assets[key] = await dataUri(rel);
  const cssInlined = css.replace(/url\("assets\/kerk-icon\.webp"\)/g, `url("${await dataUri('assets/kerk-icon.webp')}")`);
  const config = `window.KERYX_HERO_CONFIG = ${JSON.stringify({ assets, links })};\n${queryHelper}`;
  const styles = `<style id="keryx-hero-component-css">\n${cssInlined}</style>`;
  const scripts = `<script id="keryx-hero-25d-js">\n${js}</script>\n<script>\n${demoScript}\n</script>`;
  const html = template
    .replace('<!-- KERYX_HERO_MARKUP -->', markup)
    .replace('<!-- KERYX_HERO_STYLES -->', styles)
    .replace('<!-- KERYX_HERO_CONFIG -->', `<script>\n${config}\n</script>`)
    .replace('<!-- KERYX_HERO_SCRIPTS -->', scripts);
  const target = path.isAbsolute(outFile) ? outFile : path.join(root, outFile);
  await fs.writeFile(target, html);
  console.log(`wrote ${path.relative(root, target) || target} (${(Buffer.byteLength(html) / 1024).toFixed(0)} KB)`);
}

async function buildSplit() {
  const paths = {
    sceneBackdrop: 'assets/keryx-night-pond.webp',
    sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
    petalSprite: 'assets/petal-sheet.webp',
    kerkIcon: 'assets/kerk-icon.webp',
    kerkHero: 'assets/kerk-route-a/hero.jpg',
    turnSheet: 'assets/kerk-route-a/turn-sheet.jpg',
    diveSheet: 'assets/kerk-route-a/dive-sheet.jpg',
    idleSheet: 'assets/kerk-route-a/idle-sheet.jpg',
    notesSheet: 'assets/kerk-route-a/notes.jpg',
    rippleDing: 'assets/kerk-route-a/ripple-ding.jpg',
    codeFishSheet: 'assets/kerk-route-a/code-fish.jpg',
    waterRipplesSheet: 'assets/kerk-route-a/water-ripples.jpg'
  };
  const config = `window.KERYX_HERO_CONFIG = ${JSON.stringify({ assets: paths, links: DEMO_LINKS })};\n${queryHelper}`;
  const styles = '<link rel="stylesheet" href="./keryx-hero.css">';
  const scripts = '<script src="./keryx-hero-25d.js"></script>\n<script>\n' + demoScript + '\n</script>';
  const html = template
    .replace('<!-- KERYX_HERO_MARKUP -->', markup)
    .replace('<!-- KERYX_HERO_STYLES -->', styles)
    .replace('<!-- KERYX_HERO_CONFIG -->', `<script>\n${config}\n</script>`)
    .replace('<!-- KERYX_HERO_SCRIPTS -->', scripts);
  await fs.writeFile(path.join(root, 'index.html'), html);
  console.log(`wrote index.html (${(Buffer.byteLength(html) / 1024).toFixed(0)} KB)`);
}

await buildSingle('keryx-hero-demo.html', DEMO_LINKS);
await buildSplit();
if (process.env.KERYX_25D_APP !== '0') {
  await buildSingle(path.resolve(root, '..', 'app', 'static', 'cover.html'), COVER_LINKS);
}

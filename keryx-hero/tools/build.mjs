#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (rel) => fs.readFile(path.join(root, rel), 'utf8');
const OUT_SINGLE = 'keryx-hero-demo.html';
const OUT_SPLIT = 'index.html';

const markup = (await read('hero-markup.html')).trim();
const css = await read('keryx-hero.css');
const js = await read('keryx-hero.js');
const js3d = await read('keryx-hero-3d.js');
const template = await read('demo.template.html');
const DEMO_LINKS = { enter: 'http://127.0.0.1:8000/workspace/#generate', docs: 'http://127.0.0.1:8000/api/docs' };
const COVER_LINKS = { enter: '/workspace/#generate', docs: '/api/docs' };

const assetFiles = {
  sceneBackdrop: 'assets/keryx-night-pond.webp',
  sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
  bambooBg: 'assets/bamboo-night.jpg',
  peachForeground: 'assets/peach-branch.webp',
  kerkFallback: 'assets/kerk-fallback.webp',
  pondBase: 'assets/pond-base.webp',
  rippleSprite: 'assets/ripple-flat.webp',
  waterRipples: 'assets/water-ripples.webp',
  petalSprite: 'assets/petal-sheet.webp',
  kingfisherSpriteSheet: 'assets/kingfisher-sheet.webp',
  codeFish: 'assets/code-fish.webp',
  kMark: 'assets/k-mark.svg'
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

const queryHelper = `(function () {
  var q = new URLSearchParams(location.search);
  var cfg = window.KERYX_HERO_CONFIG || (window.KERYX_HERO_CONFIG = {});
  if (q.get('fallback') === '1') {
    cfg.assets = {
      sceneBackdrop: '',
      sceneWaterMask: '',
      bambooBg: '',
      peachForeground: '',
      kerkFallback: '',
      pondBase: '',
      waterMask: '',
      rippleSprite: '',
      waterRipples: '',
      petalSprite: '',
      kingfisherSpriteSheet: '',
      codeFish: '',
      kMark: ''
    };
  }
  if (q.has('autoplay')) cfg.autoplay = q.get('autoplay') !== '0';
  if (q.has('loop')) cfg.loop = q.get('loop') !== '0';
  if (q.has('idle')) cfg.idleDelay = Number(q.get('idle'));
  if (q.get('motion') === 'static') cfg.reducedMotion = 'static';
  if (q.get('render') === '2d') cfg.use3D = false;
})();`;

const demoScript = `(function () {
  /* DEMO ONLY: stop placeholder CTA links from jumping when no target exists.
     In production, replace the href values in the markup with real URLs. */
  document.addEventListener('click', function (event) {
    var link = event.target && event.target.closest ? event.target.closest('.keryx-hero a[href^="#"]') : null;
    if (!link) return;
    var href = link.getAttribute('href');
    if (!href || href.length < 2) return;
    try {
      if (!document.querySelector(href)) event.preventDefault();
    } catch (e) {
      event.preventDefault();
    }
  });

  /* DEMO ONLY: ?tap=1 fires one interactive water tap after the hero is ready. */
  window.addEventListener('load', function () {
    var q = new URLSearchParams(location.search);
    if (!q.has('tap')) return;
    var el = document.querySelector('[data-keryx-hero]');
    var tries = 0;
    var timer = setInterval(function () {
      tries += 1;
      var hero = window.KeryxHero && KeryxHero.getInstance(el);
      if (hero && hero.ready) {
        clearInterval(timer);
        window.setTimeout(function () { hero.triggerWaterTap(); }, 550);
      } else if (tries > 200) {
        clearInterval(timer);
      }
    }, 50);
  });
})();`;

async function buildSingle(outFile = OUT_SINGLE, links = DEMO_LINKS) {
  const cssInlined = await (async () => {
    let out = css;
    const fontRe = /url\("\.\/assets\/fonts\/([^"]+)"\)/g;
    const matches = [...out.matchAll(fontRe)];
    for (const match of matches) {
      const uri = await dataUri(`assets/fonts/${match[1]}`);
      out = out.replace(match[0], `url("${uri}")`);
    }
    out = out.replace(/url\("assets\/kerk-icon\.webp"\)/g, `url("${await dataUri('assets/kerk-icon.webp')}")`);
    return out;
  })();

  const assets = {};
  for (const [key, rel] of Object.entries(assetFiles)) {
    assets[key] = { src: await dataUri(rel) };
  }

  const config = `window.KERYX_HERO_CONFIG = ${JSON.stringify({ assets, links })};\n${queryHelper}`;
  const styles = `<style id="keryx-hero-component-css">\n${cssInlined}</style>`;
  const scripts = `<script id="keryx-hero-3d-js">\n${js3d}</script>\n<script id="keryx-hero-component-js">\n${js}</script>\n<script>\n${demoScript}\n</script>`;

  let html = template
    .replace('<!-- KERYX_HERO_MARKUP -->', markup)
    .replace('<!-- KERYX_HERO_STYLES -->', styles)
    .replace('<!-- KERYX_HERO_CONFIG -->', `<script>\n${config}\n</script>`)
    .replace('<!-- KERYX_HERO_SCRIPTS -->', scripts);

  const target = path.isAbsolute(outFile) ? outFile : path.join(root, outFile);
  await fs.writeFile(target, html);
  console.log(`wrote ${path.relative(root, target) || target} (${(Buffer.byteLength(html) / 1024).toFixed(0)} KB)`);
}

async function buildSplit() {
  const config = `window.KERYX_HERO_CONFIG = ${JSON.stringify({ assets: {}, links: DEMO_LINKS })};\n${queryHelper}`;
  const styles = '<link rel="stylesheet" href="./keryx-hero.css">';
  const scripts = '<script src="./keryx-hero-3d.js"></script>\n<script src="./keryx-hero.js"></script>\n<script>\n' + demoScript + '\n</script>';

  let html = template
    .replace('<!-- KERYX_HERO_MARKUP -->', markup)
    .replace('<!-- KERYX_HERO_STYLES -->', styles)
    .replace('<!-- KERYX_HERO_CONFIG -->', `<script>\n${config}\n</script>`)
    .replace('<!-- KERYX_HERO_SCRIPTS -->', scripts);

  await fs.writeFile(path.join(root, OUT_SPLIT), html);
  console.log(`wrote ${OUT_SPLIT} (${(Buffer.byteLength(html) / 1024).toFixed(0)} KB)`);
}

await buildSingle();
await buildSplit();
await buildSingle(path.resolve(root, '..', 'app', 'static', 'cover.html'), COVER_LINKS);

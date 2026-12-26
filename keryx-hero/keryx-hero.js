/* ==========================================================================
   Keryx Hero — scoped hero opening animation
   Zero dependencies. Native Canvas 2D + DOM UI.
   All visual asset slots are configurable via window.KERYX_HERO_CONFIG.assets
   or through KeryxHero.mount(element, { assets: { ... } }).

   Asset replacement points are marked "ASSET:".
   ========================================================================== */
(function (global) {
  'use strict';

  var doc = global.document;
  if (!doc) return;

  var TAU = Math.PI * 2;
  var SCRIPT_URL = doc.currentScript && doc.currentScript.src ? doc.currentScript.src : '';
  var SCRIPT_BASE = '';
  try {
    if (SCRIPT_URL) SCRIPT_BASE = new URL('./', SCRIPT_URL).href;
  } catch (e) {
    SCRIPT_BASE = '';
  }

  var MOBILE_MQ = '(max-width: 760px), (orientation: portrait)';
  var REDUCE_MQ = '(prefers-reduced-motion: reduce)';

  /* Timeline is expressed as fractions of one full cycle. Keep these aligned
     with the storyboard: open -> converge -> dive -> touch -> catch -> hover
     -> UI freeze -> ambient hold. */
  var PH = {
    fadeIn: 0.075,
    convergeStart: 0.09,
    convergeEnd: 0.25,
    diveStart: 0.18,
    touch: 0.33,
    catch: 0.40,
    hover: 0.47,
    reveal: 0.53,
    staticAt: 0.82,
    fadeOutStart: 0.945
  };

  /* ASSET: edit these paths (or override with window.KERYX_HERO_CONFIG.assets)
     to swap the generated stand-in art for final branded assets.

     Sheet values accept:
       { src, frameWidth, frameHeight, frames, rows, cols, fps }

     A plain string is treated as a single image. For the kingfisher sheet the
     five poses are expected in this order:
       0 perched, 1 dive, 2 touch, 3 catch, 4 hover.
     Empty / failed paths fall back to procedural Canvas drawings. */
  var ASSETS = {
    sceneBackdrop: 'assets/keryx-night-pond.webp',
    sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
    bambooBg: 'assets/bamboo-night.jpg',
    peachForeground: 'assets/peach-branch.webp',
    pondBase: 'assets/pond-base.webp',
    waterMask: '',
    kerkFallback: {
      src: 'assets/kerk-fallback.webp',
      frameWidth: 1024,
      frameHeight: 1024,
      frames: 4,
      rows: 1,
      cols: 4,
      fps: 0
    },
    rippleSprite: {
      src: 'assets/ripple-flat.webp',
      frameWidth: 512,
      frameHeight: 320,
      frames: 4,
      rows: 1,
      cols: 4,
      fps: 6
    },
    waterRipples: {
      src: 'assets/water-ripples.webp',
      frameWidth: 600,
      frameHeight: 520,
      frames: 4,
      rows: 1,
      cols: 4,
      fps: 6
    },
    petalSprite: {
      src: 'assets/petal-sheet.webp',
      frameWidth: 64,
      frameHeight: 64,
      frames: 8,
      rows: 1,
      cols: 8
    },
    kingfisherSpriteSheet: {
      src: 'assets/kingfisher-sheet.webp',
      frameWidth: 340,
      frameHeight: 240,
      frames: 5,
      rows: 1,
      cols: 5,
      fps: 8
    },
    codeFish: 'assets/code-fish.webp',
    kMark: 'assets/k-mark.svg'
  };

  /* ---------------------------------------------------------------------
     Interactive water + Kerk motion parameters. All angles below are in
     degrees and are converted at runtime. These are intentionally kept in
     one place so the hero can be re-tuned without touching the state machine.
     --------------------------------------------------------------------- */
  var POND_BASE_WATER = {
    /* Inner water ellipse inside assets/pond-base.webp, as fractions of the
       cropped image. The stone rim is drawn outside this ellipse. */
    cx: 0.50,
    cy: 0.54,
    rx: 0.34,
    ry: 0.28
  };

  /* The water plane is a wide, shallow perspective ellipse. The desktop
     preset uses the requested geometry; the narrow preset is re-composed for
     portrait phones so the stone pond stays above the copy. */
  var WATER = {
    desktop: { cx: 0.52, cy: 0.72, rx: 0.34, ry: 0.115, tapX: 0.58, tapY: 0.68 },
    narrow:  { cx: 0.50, cy: 0.36, rx: 0.31, ry: 0.06,  tapX: 0.45, tapY: 0.34 }
  };

  /* Water fractions in the new full-scene 16:9 backdrop. These are mapped
     through the backdrop's cover transform so the clipped pool follows the
     artwork at every aspect ratio. */
  var SCENE_WATER = {
    desktop: { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27, tapX: 0.55, tapY: 0.68 },
    narrow:  { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27, tapX: 0.55, tapY: 0.55 }
  };

  var LOOK = {
    yaw: 18, pitch: 10, roll: 5,
    headYaw: 8, headPitch: 6, headRoll: 2,
    beakYaw: 0, beakPitch: 0,
    cameraYaw: 5, cameraPitch: 3,
    dragYaw: 30, dragPitch: 15
  };

  var SPRINGS = {
    pointer: { stiffness: 95, damping: 22 },
    position: { stiffness: 55, damping: 15 },
    body: { stiffness: 65, damping: 16 },
    head: { stiffness: 120, damping: 22 },
    beak: { stiffness: 150, damping: 24 },
    wing: { stiffness: 42, damping: 14 },
    tail: { stiffness: 22, damping: 9 },
    camera: { stiffness: 30, damping: 11 },
    orbit: { stiffness: 80, damping: 18 },
    fish: { stiffness: 75, damping: 16 }
  };

  var TIMING = {
    preDiveLead: 0.32,
    dive: 0.55,
    impactHold: 0.12,
    rise: 1.15,
    rippleLife: 1.6,
    rippleHoverLife: 0.85,
    rippleMax: 3,
    splashCount: 10,
    splashLife: 0.45,
    fishApproach: 0.55
  };

  /* Local model bounds in voxel units. Used only to translate the procedural
     Kerk's scale to the 2.5D fallback canvas; the WebGL module reports its
     own precise bounds as well. */
  var KERK_LOCAL = {
    width: 46.5,
    height: 30.4,
    head: { x: -9.8, y: 3.2, z: 0 },
    beak: { x: -7.8, y: 0.1, z: 0 },
    tip: { x: -14.4, y: -0.7, z: 0 }
  };

  var PALETTE_VARS = {
    bg: '--k-bg',
    bg2: '--k-bg-2',
    cyan: '--k-cyan',
    gold: '--k-gold',
    bamboo: '--k-bamboo',
    bambooLight: '--k-bamboo-light',
    peach: '--k-peach',
    peach2: '--k-peach-2',
    text: '--k-text',
    ivory: '--k-ivory',
    ink: '--k-ink'
  };

  var DEFAULT_PALETTE = {
    bg: '#06131A',
    bg2: '#0A1F1C',
    cyan: '#22D3EE',
    gold: '#F5B942',
    bamboo: '#123B36',
    bambooLight: '#1B5E52',
    peach: '#F4B6C2',
    peach2: '#FFD9E0',
    text: '#E6F7F8',
    ivory: '#F4EBD4',
    ink: '#02090D'
  };

  var DEFAULTS = {
    autoplay: true,
    loop: true,
    duration: 10800, /* legacy alpha-cycle duration; retained for compatibility */
    reducedMotion: 'auto',
    assetBase: SCRIPT_BASE,
    assets: ASSETS,
    links: null,               // { enter, docs } urls; null uses the hrefs in the markup
    palette: null,
    maxDpr: 2,
    mobileMaxDpr: 1.6,
    max3DDpr: 1.5,
    mobileMax3DDpr: 1.35,
    mobileFps: 30,
    mobileParticleFactor: 0.58,
    seed: 0x4B455258,
    idleDelay: 4200,
    pointerReturnDelay: 900,
    water: WATER,
    sceneWater: SCENE_WATER,
    look: LOOK,
    springs: SPRINGS,
    timing: TIMING,
    drag: false,
    pointerLook: true,
    autoDive: false,
    hintDelay: 30000,
    bloom: true,
    lowPower: 'auto',       // 'auto' | true (disable bloom, reduce code motes) | false
    idleLook: true,
    lookPeriod: 7.2,
    lookBodyYaw: 8,
    lookHeadYaw: 20,
    lookHeadPitch: 5,
    lookRoll: 2,
    lookWing: 0.045,
    song: true,
    songDelay: 2600,          // idle ms before the first music-note phrase
    songPeriod: 5600,         // ms between phrases
    songCount: 4,             // notes per phrase
    songLife: 2100,           // note lifetime ms
    use3D: true,
    threeUrls: [
      'https://unpkg.com/three@0.160.0/build/three.module.min.js',
      'https://cdnjs.cloudflare.com/ajax/libs/three.js/0.160.0/three.module.min.js'
    ]
  };

  /* Tiny 5x7 pixel alphabet used for water glyphs, sparks and the code card. */
  var PIXEL_FONT = {
    ' ': ['.....', '.....', '.....', '.....', '.....', '.....', '.....'],
    '<': ['...#.', '..#..', '.#...', '#....', '.#...', '..#..', '...#.'],
    '>': ['#....', '.#...', '..#..', '...#.', '..#..', '.#...', '#....'],
    '{': ['..##.', '.#...', '.#...', '##...', '.#...', '.#...', '..##.'],
    '}': ['.##..', '...#.', '...#.', '...##', '...#.', '...#.', '.##..'],
    '[': ['###..', '#....', '#....', '#....', '#....', '#....', '###..'],
    ']': ['..###', '....#', '....#', '....#', '....#', '....#', '..###'],
    '/': ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'],
    '=': ['.....', '.....', '#####', '.....', '#####', '.....', '.....'],
    ';': ['.....', '..#..', '..#..', '.....', '..#..', '.##..', '..#..'],
    '_': ['.....', '.....', '.....', '.....', '.....', '.....', '#####'],
    'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'],
    'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.']
  };

  var IMAGE_CACHE = new Map();

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function clamp01(v) {
    return clamp(v, 0, 1);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function smoothstep(a, b, x) {
    if (a === b) return x < a ? 0 : 1;
    var t = clamp01((x - a) / (b - a));
    return t * t * (3 - 2 * t);
  }

  function easeOutCubic(t) {
    t = clamp01(t);
    return 1 - Math.pow(1 - t, 3);
  }

  function easeInCubic(t) {
    t = clamp01(t);
    return t * t * t;
  }

  function easeInOutCubic(t) {
    t = clamp01(t);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function bezier(p0, c1, c2, p1, t) {
    var u = 1 - t;
    var uu = u * u;
    var tt = t * t;
    return {
      x: uu * u * p0.x + 3 * uu * t * c1.x + 3 * u * tt * c2.x + tt * t * p1.x,
      y: uu * u * p0.y + 3 * uu * t * c1.y + 3 * u * tt * c2.y + tt * t * p1.y
    };
  }

  function bezierTangent(p0, c1, c2, p1, t) {
    var u = 1 - t;
    return {
      x: 3 * u * u * (c1.x - p0.x) + 6 * u * t * (c2.x - c1.x) + 3 * t * t * (p1.x - c2.x),
      y: 3 * u * u * (c1.y - p0.y) + 6 * u * t * (c2.y - c1.y) + 3 * t * t * (p1.y - c2.y)
    };
  }

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function hash01(n) {
    var x = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
    return x - Math.floor(x);
  }

  function parseHex(color) {
    if (typeof color !== 'string') return null;
    var m = color.trim().match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (!m) return null;
    var h = m[1];
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  function rgba(color, alpha) {
    var c = parseHex(color);
    if (!c) return color;
    return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + clamp01(alpha) + ')';
  }

  function isObject(v) {
    return v !== null && typeof v === 'object' && !Array.isArray(v);
  }

  function deepMerge(base, extra) {
    if (!isObject(base)) return extra;
    if (!isObject(extra)) return extra;
    var out = {};
    Object.keys(base).forEach(function (key) { out[key] = base[key]; });
    Object.keys(extra).forEach(function (key) {
      var value = extra[key];
      if (isObject(value) && isObject(out[key])) {
        out[key] = deepMerge(out[key], value);
      } else {
        out[key] = value;
      }
    });
    return out;
  }

  function mergeConfig(base, extra) {
    return deepMerge(base, extra || {});
  }

  function resolveSrc(value, base) {
    var src = isObject(value) ? value.src : value;
    if (typeof src !== 'string' || !src.trim()) return '';
    src = src.trim();
    if (/^(data:|blob:|https?:|\/\/)/i.test(src)) return src;
    if (src.charAt(0) === '/') return src;
    if (!base) return src;
    try {
      return new URL(src, base).href;
    } catch (e) {
      return src;
    }
  }

  function loadImage(src, timeoutMs) {
    if (!src) return Promise.resolve(null);
    if (IMAGE_CACHE.has(src)) return IMAGE_CACHE.get(src);

    var promise = new Promise(function (resolve) {
      var img = new Image();
      var settled = false;
      var timer = 0;

      function finish(result) {
        if (settled) return;
        settled = true;
        if (timer) {
          global.clearTimeout(timer);
          timer = 0;
        }
        resolve(result);
      }

      img.decoding = 'async';
      img.onload = function () {
        finish(img);
      };
      img.onerror = function () {
        finish(null);
      };
      timer = global.setTimeout(function () {
        finish(null);
      }, timeoutMs || 2200);
      img.src = src;
    });

    IMAGE_CACHE.set(src, promise);
    return promise;
  }

  function parseSheet(img, descriptor) {
    if (!img || !img.naturalWidth || !img.naturalHeight) return null;
    var isDesc = isObject(descriptor);
    var fw = isDesc && Number(descriptor.frameWidth) > 0 ? Number(descriptor.frameWidth) : img.naturalWidth;
    var fh = isDesc && Number(descriptor.frameHeight) > 0 ? Number(descriptor.frameHeight) : img.naturalHeight;
    if (fw <= 0 || fh <= 0) return null;

    var cols = isDesc && Number(descriptor.cols) > 0 ? Math.floor(Number(descriptor.cols)) : 0;
    var rows = isDesc && Number(descriptor.rows) > 0 ? Math.floor(Number(descriptor.rows)) : 0;
    var frames = isDesc && Number(descriptor.frames) > 0 ? Math.floor(Number(descriptor.frames)) : 0;

    if (!cols) cols = Math.max(1, Math.floor(img.naturalWidth / fw));
    if (!rows) rows = Math.max(1, Math.floor(img.naturalHeight / fh));
    if (!frames) frames = Math.max(1, cols * rows);
    frames = Math.min(frames, cols * rows);

    return {
      img: img,
      src: img.src,
      frameWidth: fw,
      frameHeight: fh,
      cols: cols,
      rows: rows,
      frames: frames
    };
  }

  function createCanvas(width, height) {
    var c = doc.createElement('canvas');
    c.width = Math.max(1, Math.round(width));
    c.height = Math.max(1, Math.round(height));
    return c;
  }

  function pointInEllipse(x, y, cx, cy, rx, ry) {
    var dx = (x - cx) / rx;
    var dy = (y - cy) / ry;
    return dx * dx + dy * dy <= 1;
  }

  function makePool(count, factory) {
    var list = [];
    for (var i = 0; i < count; i += 1) {
      var item = factory(i);
      item.active = false;
      list.push(item);
    }
    return list;
  }

  function acquire(pool, factory) {
    for (var i = 0; i < pool.length; i += 1) {
      if (!pool[i].active) {
        pool[i].active = true;
        return pool[i];
      }
    }
    /* Pool is intentionally bounded. Overwriting the oldest keeps the scene
       alive when the pointer sends a burst of requests. */
    var victim = pool[pool.length - 1] || factory(pool.length);
    if (!pool.length) pool.push(victim);
    victim.active = true;
    return victim;
  }

  var VERSION = '2.0.0';
  var instances = new WeakMap();

  function KeryxHero(element, options) {
    this.el = element;
    this.config = mergeConfig(DEFAULTS, options || {});
    this.duration = Math.max(4, Number(this.config.duration) / 1000 || 10.8);
    this.canvas = element.querySelector('.keryx-hero__canvas');
    this.ctx = null;
    this.content = element.querySelector('.keryx-hero__content');
    this.actions = element.querySelector('.keryx-hero__actions');
    this.ctaLinks = Array.prototype.slice.call(element.querySelectorAll('[data-keryx-cta]'));
    this._applyCtaLinks();
    this.pauseButton = element.querySelector('[data-keryx-pause]');
    this.replayButton = element.querySelector('[data-keryx-replay]');
    this.pauseLabel = element.querySelector('[data-keryx-pause-label]');
    this.birdCanvas = element.querySelector('.keryx-hero__bird-canvas');
    this.fxCanvas = element.querySelector('.keryx-hero__fx-canvas');
    this.fxCtx = null;

    this.mobileMq = global.matchMedia ? global.matchMedia(MOBILE_MQ) : null;
    this.reducedMq = global.matchMedia ? global.matchMedia(REDUCE_MQ) : null;
    this.narrow = this.mobileMq ? this.mobileMq.matches : false;
    this.reduced = (this.reducedMq ? this.reducedMq.matches : false) || this.config.reducedMotion === 'static';

    this.width = 0;
    this.height = 0;
    this.dpr = 1;
    this.layout = null;

    this.time = 0;
    this.playing = false;
    this.previewOnly = false;
    this.finished = false;
    this.userPaused = false;
    this.ready = false;
    this.begun = false;
    this.revealed = element.getAttribute('data-keryx-revealed') !== 'false';
    this.assetsLoaded = false;
    this.assetPromise = null;

    this.inView = true;
    this.pageVisible = !doc.hidden;
    this.raf = 0;
    this.lastTs = 0;
    this.lastRenderTs = 0;

    this.pointer = { x: 0, y: 0, targetX: 0, targetY: 0, vx: 0, vy: 0, lastRipple: 0 };
    this.ctaHover = false;

    this.art = {};
    this.loaded = {};
    this.loadedDescriptors = {};
    this.fallbackBg = null;
    this.fallbackPeach = null;
    this.fallbackFish = null;
    this.tokenSprite = null;

    this.petals = [];
    this.tokens = [];
    this.seekers = [];
    this.effects = [];
    this.motes = [];

    this.rand = mulberry32((Number(this.config.seed) >>> 0) || 0x4B455258);

    /* Interactive Kerk state. The legacy cinematic fields above are kept so
       existing integrations that inspect playing/reduced/ready keep working. */
    this.state = 'IDLE_HOVER';
    this.stateTime = 0;
    this.source = 'auto';
    this.preDiveSource = 'auto';
    this.idleTimer = 0;
    this.autoCycles = 0;
    this.autoEnabled = this.config.autoplay !== false;
    this.autoQueued = false;
    this.pauseReason = '';
    this.pointerInside = false;
    this.pointerOverUI = false;
    this.pointerDown = null;
    this.dragging = false;
    this.drag = { startX: 0, startY: 0, startYaw: 0, startPitch: 0, yaw: 0, pitch: 0 };
    this.currentTarget = { x: 0, y: 0, baseX: 0, baseY: 0 };
    this.dive = null;
    this.rise = null;

    this.motion = {
      position: { x: 0, y: 0, vx: 0, vy: 0 },
      body: { yaw: 0, pitch: 0, roll: 0, vYaw: 0, vPitch: 0, vRoll: 0 },
      head: { yaw: 0, pitch: 0, roll: 0, vYaw: 0, vPitch: 0, vRoll: 0 },
      beak: { yaw: 0, pitch: 0, roll: 0, vYaw: 0, vPitch: 0, vRoll: 0 },
      wing: { open: 0.55, vOpen: 0 },
      tail: { yaw: 0, pitch: 0, roll: 0, vYaw: 0, vPitch: 0, vRoll: 0 },
      camera: { yaw: 0, pitch: 0, vYaw: 0, vPitch: 0 },
      orbit: { yaw: 0, pitch: 0, vYaw: 0, vPitch: 0 }
    };
    this.pose = { x: 0, y: 0, scale: 6, yaw: 0, pitch: 0, roll: 0, wingOpen: 0.55 };

    this.ripples = [];
    this.splash = [];
    this.fish = { active: false, mode: 'hidden', x: 0, y: 0, vx: 0, vy: 0, age: 0, targetX: 0, targetY: 0, startX: 0, startY: 0, carry: 0 };
    this.fishTimer = 0;
    this.song = { notes: [], left: 0, nextNoteAt: 0, nextPhraseAt: 0 };
    this.songSpriteCache = null;
    this.pondFallback = null;
    this.reflectionSprite = null;
    this.waterCanvas = null;
    this.waterCtx = null;
    this.fxVisible = false;
    this.birdVisible = false;

    this.kerk3d = null;
    this.threeLoaded = false;
    this.threeLoading = false;
    this.threeFailed = false;
    this.use3D = false;
    this.birdScale = 6;

    this._onTick = this._tick.bind(this);
    this._onResize = this._resize.bind(this);
    this._onVisibility = this._onVisibilityChange.bind(this);
    this._onReducedChange = this._onReducedChange.bind(this);
    this._onMobileChange = this._onMobileChange.bind(this);
  }

  KeryxHero.prototype.init = function () {
    this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');
    this._applyPalette();
    this._bound = [];

    try {
      this.ctx = this.canvas ? this.canvas.getContext('2d', { alpha: false }) : null;
    } catch (e) {
      this.ctx = null;
    }
    try {
      this.fxCtx = this.fxCanvas ? this.fxCanvas.getContext('2d', { alpha: true }) : null;
    } catch (e) {
      this.fxCtx = null;
    }
    if (this.birdCanvas) this.birdCanvas.style.display = 'none';
    if (this.fxCanvas) this.fxCanvas.style.display = 'none';

    if (!this.ctx) {
      this.el.setAttribute('data-keryx-canvas', 'false');
      this._setRevealed(true);
      this._updateControls();
      return;
    }

    this._bindEvents();
    this._resize(true);
    this._updateControls();
    this._loadAssets();
  };

  KeryxHero.prototype._applyPalette = function () {
    var p = this.config.palette;
    if (isObject(p)) {
      Object.keys(p).forEach(function (key) {
        if (PALETTE_VARS[key]) {
          this.el.style.setProperty(PALETTE_VARS[key], String(p[key]));
        }
      }, this);
    }
    var cs = global.getComputedStyle(this.el);
    this.palette = {};
    Object.keys(PALETTE_VARS).forEach(function (key) {
      var value = cs.getPropertyValue(PALETTE_VARS[key]).trim();
      this.palette[key] = value || DEFAULT_PALETTE[key];
    }, this);
  };

  KeryxHero.prototype._applyCtaLinks = function () {
    var links = this.config && this.config.links;
    if (!links) return;
    for (var i = 0; i < this.ctaLinks.length; i += 1) {
      var link = this.ctaLinks[i];
      var key = link.getAttribute('data-keryx-cta');
      if (key && typeof links[key] === 'string' && links[key]) link.setAttribute('href', links[key]);
    }
    var markLinks = this.el.querySelectorAll('[data-keryx-link]');
    for (var j = 0; j < markLinks.length; j += 1) {
      var mark = markLinks[j];
      var markKey = mark.getAttribute('data-keryx-link');
      if (markKey && typeof links[markKey] === 'string' && links[markKey]) mark.setAttribute('href', links[markKey]);
    }
  };

  KeryxHero.prototype._bindEvents = function () {
    var self = this;

    function listen(target, type, handler, options) {
      target.addEventListener(type, handler, options);
      self._bound.push([target, type, handler, options]);
    }

    listen(global, 'resize', this._onResize, { passive: true });
    listen(doc, 'visibilitychange', this._onVisibility, { passive: true });

    if (typeof global.ResizeObserver === 'function') {
      this.resizeObserver = new global.ResizeObserver(this._onResize);
      this.resizeObserver.observe(this.el);
    }

    if (typeof global.IntersectionObserver === 'function') {
      this.intersectionObserver = new global.IntersectionObserver(function (entries) {
        var entry = entries[entries.length - 1];
        self.inView = !!entry.isIntersecting;
        if (!self.inView) {
          self._cancelLoop();
        } else {
          self._wake();
        }
      }, { threshold: 0.04 });
      this.intersectionObserver.observe(this.el);
    }

    if (this.mobileMq) {
      if (this.mobileMq.addEventListener) {
        this.mobileMq.addEventListener('change', this._onMobileChange);
      } else if (this.mobileMq.addListener) {
        this.mobileMq.addListener(this._onMobileChange);
      }
    }

    if (this.reducedMq) {
      if (this.reducedMq.addEventListener) {
        this.reducedMq.addEventListener('change', this._onReducedChange);
      } else if (this.reducedMq.addListener) {
        this.reducedMq.addListener(this._onReducedChange);
      }
    }

    if (this.pauseButton) {
      listen(this.pauseButton, 'click', function () {
        self._onPauseClick();
      });
    }

    if (this.replayButton) {
      listen(this.replayButton, 'click', function () {
        self._onReplayClick();
      });
    }

    this.ctaLinks.forEach(function (link) {
      listen(link, 'click', function () {
        if (self._canInteract() && self.layout) {
          self._triggerClickPulse(self.layout.pond.x, self.layout.pond.y, 'cta');
        }
      });
      listen(link, 'pointerenter', function () {
        self._setCtaHover(true);
      });
      listen(link, 'pointerleave', function () {
        self._setCtaHover(false);
      });
      listen(link, 'focus', function () {
        self._setCtaHover(true);
      });
      listen(link, 'blur', function () {
        self._setCtaHover(false);
      });
    });

    if (this.content) {
      listen(this.content, 'focusin', function () {
        if (!self.revealed && !self.reduced) {
          self._setRevealed(true);
        }
      });
    }

    listen(this.el, 'click', function (event) {
      if (!self._canInteract() || !self.layout) return;
      var target = event.target;
      if (target && target.closest && target.closest('a, button, input, select, textarea, [role="button"]')) {
        return;
      }
      var pt = self._pointFromEvent(event);
      if (pt && self._isWaterPoint(pt.x, pt.y)) {
        self._triggerClickPulse(pt.x, pt.y, 'water');
      }
    });

    listen(this.el, 'pointermove', function (event) {
      if (self.reduced) return;
      var pt = self._pointFromEvent(event);
      if (!pt || !self.width || !self.height) return;

      if (self._canInteract()) {
        var nx = clamp((pt.x / self.width) * 2 - 1, -1, 1);
        var ny = clamp((pt.y / self.height) * 2 - 1, -1, 1);
        self.pointer.targetX = nx;
        self.pointer.targetY = ny;

        if (self._isWaterPoint(pt.x, pt.y)) {
          var now = (global.performance && global.performance.now) ? global.performance.now() : Date.now();
          var interval = self.narrow ? 260 : 180;
          if (now - self.pointer.lastRipple > interval) {
            self.pointer.lastRipple = now;
            self._spawnPointerRipple(pt.x, pt.y);
          }
        }
      }
    }, { passive: true });

    listen(this.el, 'pointerleave', function () {
      self.pointer.targetX = 0;
      self.pointer.targetY = 0;
    }, { passive: true });

    listen(this.el, 'pointerup', function (event) {
      if (event.pointerType && event.pointerType !== 'mouse') {
        self.pointer.targetX = 0;
        self.pointer.targetY = 0;
      }
    }, { passive: true });

    listen(this.el, 'pointercancel', function () {
      self.pointer.targetX = 0;
      self.pointer.targetY = 0;
    }, { passive: true });
  };

  KeryxHero.prototype._loadAssets = function () {
    var self = this;
    var assets = this.config.assets || {};
    var base = this.config.assetBase || '';
    var keys = ['bambooBg', 'peachForeground', 'waterRipples', 'petalSprite', 'kingfisherSpriteSheet', 'codeFish', 'kMark'];

    var jobs = keys.map(function (key) {
      var descriptor = assets[key];
      self.loadedDescriptors[key] = descriptor;
      var src = resolveSrc(descriptor, base);
      if (!src) {
        self.loaded[key] = null;
        return Promise.resolve(null);
      }
      return loadImage(src, 2200).then(function (img) {
        self.loaded[key] = img || null;
        return img;
      }).catch(function () {
        self.loaded[key] = null;
        return null;
      });
    });

    this.assetPromise = Promise.all(jobs).then(function () {
      self.assetsLoaded = true;
      try {
        self._begin();
      } catch (error) {
        self._fail(error);
      }
    }).catch(function (error) {
      self.assetsLoaded = true;
      try {
        self._begin();
      } catch (err) {
        self._fail(err || error);
      }
    });
  };

  KeryxHero.prototype._prepareArt = function () {
    var art = {
      scene: this.loaded.sceneBackdrop || null,
      sceneWaterMask: this.loaded.sceneWaterMask || null,
      bamboo: this.loaded.bambooBg || null,
      peach: this.loaded.peachForeground || null,
      fish: this.loaded.codeFish || null,
      seal: this.loaded.kMark || null,
      ripple: parseSheet(this.loaded.waterRipples, this.loadedDescriptors.waterRipples),
      petal: parseSheet(this.loaded.petalSprite, this.loadedDescriptors.petalSprite),
      bird: parseSheet(this.loaded.kingfisherSpriteSheet, this.loadedDescriptors.kingfisherSpriteSheet),
      kerk: parseSheet(this.loaded.kerkFallback, this.loadedDescriptors.kerkFallback)
    };

    if (!art.ripple || art.ripple.frames < 4) art.ripple = null;
    if (!art.kerk || art.kerk.frames < 4) art.kerk = null;
    if (!art.bird || art.bird.frames < 5) art.bird = this._buildFallbackBird();
    if (!art.petal) art.petal = this._buildFallbackPetals();

    this.art = art;

    if (!art.bamboo) this.fallbackBg = this._buildFallbackBackground();
    if (!art.peach) this.fallbackPeach = this._buildFallbackPeach();
    if (!art.fish) this.fallbackFish = this._buildFallbackFish();

    this.tokenSprite = this._buildTokenSprite();
  };

  KeryxHero.prototype._begin = function () {
    if (this.begun) return;
    this.begun = true;

    if (!this.ctx) {
      this.el.setAttribute('data-keryx-canvas', 'false');
      this._setRevealed(true);
      return;
    }

    this._prepareArt();
    this._initAmbient();

    this.ready = true;
    this.el.setAttribute('data-keryx-revealed', this.revealed ? 'true' : 'false');

    if (this.reduced) {
      this.playing = false;
      this.previewOnly = false;
      this.finished = false;
      this.time = this.duration * PH.staticAt;
      this._setRevealed(true);
      this._updateControls();
      this._draw();
      return;
    }

    if (this.config.autoplay === false) {
      this.playing = false;
      this.previewOnly = true;
      this.finished = false;
      this.time = this.duration * PH.staticAt;
      this._setRevealed(true);
      this._updateControls();
      this._draw();
      return;
    }

    this.playing = true;
    this.time = 0;
    this._updateControls();
    this._draw();
    this._schedule();
  };

  KeryxHero.prototype._initAmbient = function () {
    var w = this.width;
    var h = this.height;
    var narrow = this.narrow;
    var factor = narrow ? this.config.mobileParticleFactor : 1;
    var petalCount = Math.max(4, Math.round((narrow ? 9 : 16) * factor));
    var seekerCount = Math.max(4, Math.round((narrow ? 8 : 14) * factor));
    var effectCount = Math.max(6, Math.round((narrow ? 10 : 18) * factor));
    var moteCount = Math.max(12, Math.round((narrow ? 24 : 52) * factor));

    var rand = this.rand;
    var i;
    var petalVariantCount = this.art && this.art.petal ? this.art.petal.frames : 8;

    this.petals = [];
    for (i = 0; i < petalCount; i += 1) {
      var depth = 0.3 + rand() * 0.7;
      this.petals.push({
        active: true,
        baseX: rand() * w,
        x: rand() * w,
        y: rand() * h,
        depth: depth,
        size: (narrow ? 40 : 54) + rand() * (narrow ? 14 : 20),
        variant: Math.floor(rand() * petalVariantCount) % petalVariantCount,
        rotation: rand() * TAU,
        spin: (rand() - 0.5) * 0.7,
        sway: 5 + rand() * (narrow ? 10 : 18),
        swayFreq: 0.35 + rand() * 0.45,
        phase: rand() * TAU,
        speed: (narrow ? 12 : 16) + depth * 22,
        drift: (rand() - 0.5) * 12,
        age: rand() * 6
      });
    }

    this.tokens = [];

    this.seekers = makePool(seekerCount, function () {
      return { active: false };
    });
    this.effects = makePool(effectCount, function () {
      return { active: false };
    });
    this.motes = makePool(moteCount, function () {
      return { active: false };
    });

    this.convergeAccum = 0;
    this.convergeCount = 0;
    if (this.song) {
      this.song.notes.length = 0;
      this.song.left = 0;
      this.song.nextNoteAt = 0;
      this.song.nextPhraseAt = 0;
    }
  };

  KeryxHero.prototype._reflowAmbient = function (oldW, oldH) {
    if (!oldW || !oldH) return;
    var sx = this.width / oldW;
    var sy = this.height / oldH;
    var i;

    for (i = 0; i < this.petals.length; i += 1) {
      this.petals[i].x *= sx;
      this.petals[i].y *= sy;
    }
    for (i = 0; i < this.seekers.length; i += 1) {
      var seeker = this.seekers[i];
      if (!seeker.active) continue;
      seeker.x0 *= sx;
      seeker.y0 *= sy;
      seeker.c1x *= sx;
      seeker.c1y *= sy;
      seeker.c2x *= sx;
      seeker.c2y *= sy;
      seeker.x1 *= sx;
      seeker.y1 *= sy;
    }
    for (i = 0; i < this.effects.length; i += 1) {
      var effect = this.effects[i];
      if (!effect.active) continue;
      effect.x *= sx;
      effect.y *= sy;
    }
    for (i = 0; i < this.motes.length; i += 1) {
      var mote = this.motes[i];
      if (!mote.active) continue;
      mote.x *= sx;
      mote.y *= sy;
    }
  };

  KeryxHero.prototype._resetTransient = function () {
    var i;
    for (i = 0; i < this.seekers.length; i += 1) this.seekers[i].active = false;
    for (i = 0; i < this.effects.length; i += 1) this.effects[i].active = false;
    for (i = 0; i < this.motes.length; i += 1) this.motes[i].active = false;
    this.convergeAccum = 0;
    this.convergeCount = 0;
  };

  KeryxHero.prototype._resize = function (force) {
    var rect = this.el.getBoundingClientRect();
    var newW = Math.max(1, Math.round(rect.width));
    var newH = Math.max(1, Math.round(rect.height));
    if (!force && newW === this.width && newH === this.height) return;

    var oldW = this.width;
    var oldH = this.height;
    var oldNarrow = this.narrow;
    var newNarrow = this.mobileMq ? this.mobileMq.matches : false;
    var oldReady = this.ready;

    this.width = newW;
    this.height = newH;
    this.narrow = newNarrow;
    this.dpr = Math.min(global.devicePixelRatio || 1, newNarrow ? this.config.mobileMaxDpr : this.config.maxDpr);

    if (this.canvas) {
      this.canvas.width = Math.max(1, Math.round(newW * this.dpr));
      this.canvas.height = Math.max(1, Math.round(newH * this.dpr));
    }

    this.layout = this._makeLayout();

    if (oldReady && oldW && oldH) {
      this._reflowAmbient(oldW, oldH);
      if (newNarrow !== oldNarrow) {
        this._resetTransient();
        this._initAmbient();
      }
    }

    if (this.ctx) {
      this.ctx.imageSmoothingEnabled = true;
    }

    if (this.ready && !this._shouldAdvance()) {
      this._draw();
    }
  };

  KeryxHero.prototype._makeLayout = function () {
    var w = this.width;
    var h = this.height;
    var narrow = this.narrow;
    var birdSize = narrow ? Math.min(w * 0.60, h * 0.30) : Math.min(h * 0.50, w * 0.33);
    var frameScale = {
      perch: 0.55,
      dive: 1.0,
      touch: 0.93,
      catch: 0.93,
      hover: 1.0
    };
    var pond = narrow ? { x: w * 0.50, y: h * 0.465 } : { x: w * 0.63, y: h * 0.69 };
    var touchUnit = birdSize * frameScale.touch / 240;
    var touch = {
      /* The touch pose has a baked ripple. Align that ripple with the pond. */
      x: pond.x + 51 * touchUnit,
      y: pond.y - 52.5 * touchUnit
    };
    var hover = narrow ? { x: w * 0.68, y: h * 0.255 } : { x: w * 0.75, y: h * 0.36 };
    var perch = narrow ? { x: w * 0.14, y: h * 0.105 } : { x: w * 0.13, y: h * 0.155 };
    var seal = narrow ? { x: w * 0.3, y: h * 0.4 } : { x: w * 0.56, y: h * 0.42 };

    return {
      narrow: narrow,
      pond: pond,
      touch: touch,
      hover: hover,
      perch: perch,
      seal: seal,
      birdSize: birdSize,
      frameScale: frameScale,
      sealSize: narrow ? Math.min(w * 0.23, h * 0.12) : Math.min(h * 0.18, w * 0.105),
      rippleW: narrow ? w * 0.80 : w * 0.30,
      fishW: narrow ? w * 0.36 : w * 0.16,
      cardW: narrow ? w * 0.22 : w * 0.085,
      water: {
        x: pond.x,
        y: pond.y,
        rx: narrow ? w * 0.62 : w * 0.34,
        ry: narrow ? h * 0.14 : h * 0.22
      },
      bgFocus: narrow ? { x: 0.5, y: 0.4 } : { x: 0.5, y: 0.5 },
      dive: (function () {
        var c1 = {
          x: lerp(perch.x, touch.x, 0.35),
          y: Math.min(perch.y, touch.y) - h * 0.04
        };
        var c2 = {
          x: lerp(perch.x, touch.x, 0.78),
          y: lerp(perch.y, touch.y, 0.55)
        };
        return { c1: c1, c2: c2 };
      }())
    };
  };

  KeryxHero.prototype._updateControls = function () {
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
    if (!this.pauseButton) return;
    var isPlaying = this.playing && !this.userPaused && !this.previewOnly && !this.finished && !this.reduced;
    var label = isPlaying ? 'Pause' : 'Play';
    this.el.setAttribute('data-keryx-playing', isPlaying ? 'true' : 'false');
    if (this.pauseLabel) this.pauseLabel.textContent = label;
    this.pauseButton.setAttribute('aria-label', label + ' animation');
  };

  KeryxHero.prototype._setRevealed = function (value) {
    this.revealed = !!value;
    this.el.setAttribute('data-keryx-revealed', this.revealed ? 'true' : 'false');
  };

  KeryxHero.prototype._setCtaHover = function (value) {
    if (this.reduced) value = false;
    if (this.ctaHover === value) return;
    this.ctaHover = value;
    if (this.ready) this._draw();
  };

  KeryxHero.prototype._shouldAdvance = function () {
    return !!(
      this.ready &&
      this.playing &&
      !this.userPaused &&
      !this.previewOnly &&
      !this.finished &&
      !this.reduced &&
      this.inView &&
      this.pageVisible
    );
  };

  KeryxHero.prototype._canInteract = function () {
    return !!(
      this.ready &&
      this.playing &&
      !this.userPaused &&
      !this.previewOnly &&
      !this.finished &&
      !this.reduced &&
      this.inView &&
      this.pageVisible
    );
  };

  KeryxHero.prototype._cancelLoop = function () {
    if (this.raf) {
      global.cancelAnimationFrame(this.raf);
      this.raf = 0;
    }
    this.lastTs = 0;
    this.lastRenderTs = 0;
  };

  KeryxHero.prototype._schedule = function () {
    if (this.raf || !this._shouldAdvance()) return;
    this.lastTs = 0;
    this.lastRenderTs = 0;
    this.raf = global.requestAnimationFrame(this._onTick);
  };

  KeryxHero.prototype._wake = function () {
    if (!this.ready) return;
    if (this._shouldAdvance()) {
      this._schedule();
    } else if (!this.playing || this.previewOnly || this.finished || this.reduced || this.userPaused) {
      this._draw();
    }
  };

  KeryxHero.prototype._tick = function (timestamp) {
    this.raf = 0;
    if (!this._shouldAdvance()) {
      this.lastTs = 0;
      return;
    }

    if (this.narrow && this.lastRenderTs) {
      var minDelta = 1000 / Math.max(12, this.config.mobileFps || 30) - 0.5;
      if (timestamp - this.lastRenderTs < minDelta) {
        this.raf = global.requestAnimationFrame(this._onTick);
        return;
      }
    }

    if (!this.lastTs) this.lastTs = timestamp;
    var dt = (timestamp - this.lastTs) / 1000;
    this.lastTs = timestamp;
    dt = clamp(dt, 0, 0.25);
    this.lastRenderTs = timestamp;

    var steps = Math.max(1, Math.min(8, Math.ceil(dt / 0.035)));
    var step = dt / steps;
    for (var s = 0; s < steps; s += 1) this._update(step);
    this._draw();

    if (this._shouldAdvance()) {
      this.raf = global.requestAnimationFrame(this._onTick);
    }
  };

  KeryxHero.prototype._onVisibilityChange = function () {
    this.pageVisible = !doc.hidden;
    if (!this.pageVisible) {
      this._cancelLoop();
    } else {
      this._wake();
    }
  };

  KeryxHero.prototype._onMobileChange = function () {
    if (this.mobileMq && this.mobileMq.matches !== this.narrow) {
      this._resize(true);
    } else {
      this._resize();
    }
  };

  KeryxHero.prototype._onReducedChange = function () {
    var matches = (this.reducedMq ? this.reducedMq.matches : false) || this.config.reducedMotion === 'static';
    if (matches === this.reduced) return;
    this.reduced = matches;
    this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');

    if (!this.ready) return;

    if (this.reduced) {
      this._cancelLoop();
      this.playing = false;
      this.previewOnly = false;
      this.finished = false;
      this.userPaused = false;
      this.time = this.duration * PH.staticAt;
      this._setRevealed(true);
      this._updateControls();
      this._draw();
    } else {
      this._restart(true);
    }
  };

  KeryxHero.prototype._onPauseClick = function () {
    if (!this.ready || this.reduced) return;

    if (this.previewOnly || this.finished) {
      this._restart(true);
      return;
    }

    this.userPaused = !this.userPaused;
    if (this.userPaused) {
      this._cancelLoop();
    } else {
      this._schedule();
    }
    this._updateControls();
    this._draw();
  };

  KeryxHero.prototype._onReplayClick = function () {
    if (!this.ready || this.reduced) return;
    this._restart(true);
  };

  KeryxHero.prototype._restart = function (reveal) {
    this._cancelLoop();
    this._resetTransient();

    this.time = 0;
    this.playing = true;
    this.previewOnly = false;
    this.finished = false;
    this.userPaused = false;

    if (reveal) this._setRevealed(false);
    this._updateControls();
    this._draw();
    this._schedule();
  };

  KeryxHero.prototype._finish = function () {
    this.time = this.duration;
    this.playing = false;
    this.finished = true;
    this.userPaused = false;
    this._setRevealed(true);
    this._updateControls();
    this._cancelLoop();
  };

  KeryxHero.prototype._seek = function (milliseconds, options) {
    if (!this.ready || this.reduced) return;
    options = options || {};
    var target = clamp(Number(milliseconds) / 1000 || 0, 0, this.duration);

    this._cancelLoop();
    this._resetTransient();

    /* Deterministic fast-forward for development, QA and reduced-scrub UI. */
    this.rand = mulberry32((Number(this.config.seed) >>> 0) || 0x4B455258);
    this._initAmbient();
    this.time = 0;
    this.playing = true;
    this.previewOnly = false;
    this.finished = false;
    this.userPaused = false;
    this.pointer.x = 0;
    this.pointer.y = 0;
    this.pointer.targetX = 0;
    this.pointer.targetY = 0;
    this._setRevealed(false);

    var step = 1 / 60;
    var steps = Math.ceil(target / step);
    var i;
    for (i = 0; i < steps; i += 1) {
      this._update(step);
    }
    this.time = target;

    if (options.pause !== false) {
      this.userPaused = true;
      this._cancelLoop();
    }
    this.lastTs = 0;
    this.lastRenderTs = 0;
    this._updateControls();
    this._draw();
    if (options.pause === false) this._schedule();
  };

  KeryxHero.prototype._phase = function () {
    return clamp01(this.time / this.duration);
  };

  KeryxHero.prototype._revealIfNeeded = function () {
    if (this.reduced) return;
    if (this.revealed) return;
    if (this._phase() >= PH.reveal) {
      this._setRevealed(true);
    }
  };

  KeryxHero.prototype._update = function (dt) {
    if (!this.ready) return;

    if (this._canInteract()) {
      var k = 1 - Math.exp(-dt * 6.5);
      this.pointer.x += (this.pointer.targetX - this.pointer.x) * k;
      this.pointer.y += (this.pointer.targetY - this.pointer.y) * k;
    }

    this.time += dt;
    if (this.time >= this.duration) {
      if (this.config.loop !== false) {
        this.time = this.time % this.duration;
        this._resetTransient();
      } else {
        this._finish();
      }
    }

    this._updateAmbient(dt);
    this._updateSeekers(dt);
    this._updateConvergence(dt);
    this._updateEffects(dt);
    this._updateMotes(dt);
    this._revealIfNeeded();
  };

  KeryxHero.prototype._updateAmbient = function (dt) {
    var w = this.width;
    var h = this.height;
    var i;
    var rand = this.rand;

    for (i = 0; i < this.petals.length; i += 1) {
      var petal = this.petals[i];
      petal.age += dt;
      petal.baseX += petal.drift * dt;
      petal.y += petal.speed * dt;
      petal.rotation += petal.spin * dt;
      petal.x = petal.baseX + Math.sin(petal.age * petal.swayFreq + petal.phase) * petal.sway;

      if (petal.baseX > w + 80) petal.baseX -= w + 160;
      if (petal.baseX < -80) petal.baseX += w + 160;
      if (petal.y > h + petal.size) {
        petal.y = -petal.size - rand() * h * 0.18;
        petal.baseX = rand() * w;
        petal.x = petal.baseX;
        petal.variant = Math.floor(rand() * (this.art.petal ? this.art.petal.frames : 8));
      }
    }

  };

  KeryxHero.prototype._updateSeekers = function (dt) {
    for (var i = 0; i < this.seekers.length; i += 1) {
      var s = this.seekers[i];
      if (!s.active) continue;
      s.age += dt;
      if (s.age >= s.life) {
        s.active = false;
        this._spawnMoteBurst(s.x1, s.y1, this.palette.peach2, 2, 18, 0.45);
      }
    }
  };

  KeryxHero.prototype._updateConvergence = function (dt) {
    var p = this._phase();
    var windowSeconds = (PH.convergeEnd - PH.convergeStart) * this.duration;
    var target = Math.round((this.narrow ? 8 : 14) * (this.narrow ? this.config.mobileParticleFactor : 1));
    var interval = windowSeconds / Math.max(1, target);

    if (p < PH.convergeStart) {
      this.convergeAccum = 0;
      this.convergeCount = 0;
      return;
    }
    if (p >= PH.convergeEnd) return;

    this.convergeAccum += dt;
    while (this.convergeAccum >= interval && this.convergeCount < target) {
      this.convergeAccum -= interval;
      this._spawnSeeker('petal');
      this.convergeCount += 1;
    }
  };

  KeryxHero.prototype._spawnSeeker = function (kind) {
    kind = 'petal';
    var seeker = acquire(this.seekers, function () { return {}; });
    if (!seeker) return;
    var rand = this.rand;
    var w = this.width;
    var h = this.height;
    var layout = this.layout;
    var side = rand();
    var x0;
    var y0;

    if (side < 0.54) {
      x0 = w * (0.08 + rand() * 0.84);
      y0 = -h * 0.06;
    } else if (side < 0.78) {
      x0 = -w * 0.07;
      y0 = h * (0.08 + rand() * 0.42);
    } else {
      x0 = w * 1.07;
      y0 = h * (0.05 + rand() * 0.42);
    }

    var targetX = layout.pond.x + (rand() - 0.5) * layout.rippleW * 0.26;
    var targetY = layout.pond.y + (rand() - 0.5) * layout.rippleW * 0.1;

    seeker.kind = kind;
    seeker.age = 0;
    seeker.life = 0.95 + rand() * 0.55;
    seeker.x0 = x0;
    seeker.y0 = y0;
    seeker.x1 = targetX;
    seeker.y1 = targetY;
    seeker.c1x = lerp(x0, targetX, 0.25) + (rand() - 0.5) * w * 0.16;
    seeker.c1y = lerp(y0, targetY, 0.22) + (rand() - 0.5) * h * 0.18;
    seeker.c2x = lerp(x0, targetX, 0.76) + (rand() - 0.5) * w * 0.1;
    seeker.c2y = lerp(y0, targetY, 0.62) + (rand() - 0.5) * h * 0.12;
    seeker.size = 38 + rand() * 28;
    seeker.variant = Math.floor(rand() * (this.art.petal ? this.art.petal.frames : 8));
    seeker.rotation = rand() * TAU;
    seeker.spin = (rand() - 0.5) * 3.2;
    seeker.alpha = 0.8 + rand() * 0.2;
  };

  KeryxHero.prototype._updateEffects = function (dt) {
    for (var i = 0; i < this.effects.length; i += 1) {
      var effect = this.effects[i];
      if (!effect.active) continue;
      effect.age += dt;
      if (effect.age >= effect.life) effect.active = false;
    }
  };

  KeryxHero.prototype._updateMotes = function (dt) {
    for (var i = 0; i < this.motes.length; i += 1) {
      var mote = this.motes[i];
      if (!mote.active) continue;
      mote.age += dt;
      if (mote.age >= mote.life) {
        mote.active = false;
        continue;
      }
      mote.vy += mote.gravity * dt;
      mote.vx *= 1 - mote.drag * dt;
      mote.x += mote.vx * dt;
      mote.y += mote.vy * dt;
    }
  };

  KeryxHero.prototype._spawnMoteBurst = function (x, y, color, count, speed, life) {
    var rand = this.rand;
    for (var i = 0; i < count; i += 1) {
      var mote = acquire(this.motes, function () { return {}; });
      if (!mote) continue;
      var angle = rand() * TAU;
      var velocity = speed * (0.35 + rand() * 0.9);
      mote.x = x + (rand() - 0.5) * 18;
      mote.y = y + (rand() - 0.5) * 12;
      mote.vx = Math.cos(angle) * velocity;
      mote.vy = Math.sin(angle) * velocity * 0.6 - speed * 0.2;
      mote.gravity = speed * 0.35;
      mote.drag = 1.2;
      mote.life = (life || 0.8) * (0.7 + rand() * 0.5);
      mote.age = 0;
      mote.size = 1.5 + rand() * 2.6;
      mote.color = color || this.palette.gold;
      mote.cross = rand() > 0.65;
      mote.rotation = rand() * TAU;
      mote.spin = (rand() - 0.5) * 3;
    }
  };

  KeryxHero.prototype._isWaterPoint = function (x, y) {
    if (!this.layout) return false;
    var water = this.layout.water;
    return pointInEllipse(x, y, water.x, water.y, water.rx, water.ry);
  };

  KeryxHero.prototype._pointFromEvent = function (event) {
    var rect = this.el.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top
    };
  };

  KeryxHero.prototype._spawnPointerRipple = function (x, y) {
    var w = this.width;
    var effect = acquire(this.effects, function () { return {}; });
    if (!effect) return;
    effect.kind = 'ring';
    effect.x = x;
    effect.y = y;
    effect.age = 0;
    effect.life = 0.62;
    effect.r0 = w * 0.009;
    effect.r1 = w * 0.065;
    effect.alpha = 0.3;
    effect.width = 1.4;
    effect.color = this.palette.cyan;
    effect.innerColor = this.palette.text;
    effect.rings = 2;
  };

  KeryxHero.prototype._triggerClickPulse = function (x, y, source) {
    if (!this._canInteract() || !this.layout) return;

    var ripple = acquire(this.effects, function () { return {}; });
    if (ripple) {
      ripple.kind = 'rippleAsset';
      ripple.x = x;
      ripple.y = y;
      ripple.age = 0;
      ripple.life = 1.7;
      ripple.startWidth = this.narrow ? this.width * 0.34 : this.width * 0.105;
      ripple.endWidth = this.narrow ? this.width * 0.8 : this.width * 0.27;
      ripple.alpha = 0.72;
      ripple.frame = source === 'cta' ? 2 : 0;
    }

    var ring = acquire(this.effects, function () { return {}; });
    if (ring) {
      ring.kind = 'ring';
      ring.x = x;
      ring.y = y;
      ring.age = 0;
      ring.life = 1.15;
      ring.r0 = this.width * 0.018;
      ring.r1 = this.width * 0.16;
      ring.alpha = 0.52;
      ring.width = 2;
      ring.color = this.palette.cyan;
      ring.innerColor = this.palette.gold;
      ring.rings = 3;
    }

    var pulse = acquire(this.effects, function () { return {}; });
    if (pulse) {
      pulse.kind = 'pulse';
      pulse.x = x;
      pulse.y = y;
      pulse.age = 0;
      pulse.life = 1.05;
      pulse.alpha = 0.72;
    }

    this._spawnMoteBurst(x, y, this.palette.gold, this.narrow ? 6 : 11, 62, 0.8);
    this._spawnMoteBurst(x, y, this.palette.cyan, this.narrow ? 3 : 6, 48, 0.65);
  };

  /* ------------------------------------------------------------------------
     Draw pipeline
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._draw = function () {
    if (!this.ctx || !this.ready) return;
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var p = this._phase();

    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = this.palette.bg;
    ctx.fillRect(0, 0, w, h);

    this._drawBackdrop(p);
    this._drawBambooSway(p);
    this._drawPeach(p);
    this._drawAmbientPetals(true);
    this._drawWaterGlyphs(p);
    this._drawSeekers();
    this._drawAmbientTokens();
    this._drawAmbientWater(p);
    this._drawMainWater(p);
    this._drawEffects();
    this._drawFish(p);
    this._drawKSeal(p);
    this._drawTrail(p);
    this._drawBird(p);
    this._drawTailGlints(p);
    this._drawAmbientPetals(false);
    this._drawCodeCard(p);
    this._drawCodeBurst(p);
    this._drawMotes();
    this._drawSceneFade(p);
  };

  KeryxHero.prototype._drawCover = function (img, focusX, focusY, zoom, ox, oy, alpha) {
    if (!img) return;
    var iw = img.naturalWidth || img.width;
    var ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var scale = Math.max(w / iw, h / ih) * zoom;
    var dw = iw * scale;
    var dh = ih * scale;
    var dx = (w - dw) * focusX + ox;
    var dy = (h - dh) * focusY + oy;
    ctx.save();
    ctx.globalAlpha = alpha == null ? 1 : alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(img, dx, dy, dw, dh);
    ctx.restore();
  };

  KeryxHero.prototype._drawBackdrop = function (p) {
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var t = this.time;
    var layout = this.layout;
    var px = this.pointer.x;
    var py = this.pointer.y;
    var image = this.art.bamboo || this.fallbackBg;

    if (image) {
      this._drawCover(
        image,
        layout.bgFocus.x,
        layout.bgFocus.y,
        1.045,
        px * 6 + Math.sin(t * 0.32) * 2.5,
        py * 4 + Math.cos(t * 0.27) * 2,
        1
      );
    } else {
      var grad = ctx.createLinearGradient(0, 0, 0, h);
      grad.addColorStop(0, this.palette.bg);
      grad.addColorStop(0.52, this.palette.bg2);
      grad.addColorStop(1, this.palette.bg);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);
    }

    /* A quiet pool of cyan under the pond area. Kept below the ambient asset. */
    var pond = layout.pond;
    var glow = ctx.createRadialGradient(pond.x, pond.y, 0, pond.x, pond.y, Math.max(w, h) * 0.44);
    glow.addColorStop(0, rgba(this.palette.cyan, 0.14));
    glow.addColorStop(0.35, rgba(this.palette.cyan, 0.045));
    glow.addColorStop(1, rgba(this.palette.cyan, 0));
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, w, h);

    var warm = ctx.createRadialGradient(pond.x, pond.y, 0, pond.x, pond.y, layout.rippleW * 0.7);
    warm.addColorStop(0, rgba(this.palette.gold, 0.085));
    warm.addColorStop(0.5, rgba(this.palette.gold, 0.025));
    warm.addColorStop(1, rgba(this.palette.gold, 0));
    ctx.fillStyle = warm;
    ctx.fillRect(0, 0, w, h);

    var mist = ctx.createLinearGradient(0, h * 0.26, 0, h * 0.72);
    mist.addColorStop(0, rgba(this.palette.cyan, 0));
    mist.addColorStop(0.55, rgba(this.palette.cyan, 0.035));
    mist.addColorStop(1, rgba(this.palette.cyan, 0));
    ctx.fillStyle = mist;
    ctx.fillRect(0, 0, w, h);
  };

  KeryxHero.prototype._drawBambooSway = function () {
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var t = this.time;
    var scale = this.narrow ? w * 0.34 : h * 0.23;
    var alpha = this.narrow ? 0.34 : 0.42;

    paintLeafSpray(ctx, w * -0.01, h * -0.01, scale, 0.42 + Math.sin(t * 0.5) * 0.022, this.palette, alpha);
    paintLeafSpray(ctx, w * 1.01, h * 0.01, scale * 0.93, Math.PI - 0.4 + Math.sin(t * 0.42 + 1.2) * 0.025, this.palette, alpha);
    paintLeafSpray(ctx, w * 0.02, h * 0.22, scale * 0.62, 0.6 + Math.sin(t * 0.46 + 2.1) * 0.025, this.palette, alpha * 0.78);
  };

  KeryxHero.prototype._drawPeach = function () {
    var image = this.art.peach || this.fallbackPeach;
    if (!image) return;
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var t = this.time;
    var iw = image.naturalWidth || image.width;
    var ih = image.naturalHeight || image.height;
    var ph = this.narrow ? h * 0.42 : h * 0.87;
    var pw = ph * iw / ih;
    var x = this.narrow ? -w * 0.32 : -w * 0.05;
    var y = this.narrow ? -h * 0.015 : -h * 0.02;
    var px = this.pointer.x;
    var py = this.pointer.y;

    ctx.save();
    ctx.globalAlpha = this.narrow ? 0.55 : 0.62;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(
      image,
      x + px * 12 + Math.sin(t * 0.4) * 4,
      y + py * 6,
      pw,
      ph
    );
    ctx.restore();
  };

  KeryxHero.prototype._drawAmbientPetals = function (far) {
    var ctx = this.ctx;
    var px = this.pointer.x;
    var py = this.pointer.y;
    var i;
    for (i = 0; i < this.petals.length; i += 1) {
      var petal = this.petals[i];
      if (!petal.active) continue;
      var isFar = petal.depth < 0.42;
      if (far !== isFar) continue;
      var offsetX = px * petal.depth * (this.narrow ? 16 : 28);
      var offsetY = py * petal.depth * (this.narrow ? 8 : 12);
      var alpha = far ? 0.34 + petal.depth * 0.22 : 0.5 + petal.depth * 0.24;
      this._drawPetalSprite(petal.x + offsetX, petal.y + offsetY, petal.size, petal.variant, petal.rotation, alpha);
    }
  };

  KeryxHero.prototype._drawAmbientTokens = function () {
    /* Gold coin tokens are intentionally removed; petals are the only ambient drops. */
  };

  KeryxHero.prototype._drawSeekers = function () {
    var ctx = this.ctx;
    for (var i = 0; i < this.seekers.length; i += 1) {
      var s = this.seekers[i];
      if (!s.active) continue;
      var t = clamp01(s.age / s.life);
      var eased = easeInOutCubic(t);
      var pos = bezier(
        { x: s.x0, y: s.y0 },
        { x: s.c1x, y: s.c1y },
        { x: s.c2x, y: s.c2y },
        { x: s.x1, y: s.y1 },
        eased
      );
      var alpha = s.alpha * smoothstep(0, 0.12, t) * (1 - smoothstep(0.78, 1, t));
      if (alpha <= 0.01) continue;
      this._drawPetalSprite(pos.x, pos.y, s.size, s.variant, s.rotation + t * s.spin, alpha);
    }
  };

  KeryxHero.prototype._drawPetalSprite = function (x, y, size, frame, rotation, alpha) {
    var sheet = this.art.petal;
    if (!sheet || !sheet.img) return;
    var ctx = this.ctx;
    var f = Math.floor(frame) % sheet.frames;
    if (f < 0) f += sheet.frames;
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    var length = size;
    var height = size;
    var scaleByHeight = height / sheet.frameHeight;
    var drawW = sheet.frameWidth * scaleByHeight;

    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation);
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(
      sheet.img,
      sx,
      sy,
      sheet.frameWidth,
      sheet.frameHeight,
      -drawW / 2,
      -length / 2,
      drawW,
      length
    );
    ctx.restore();
  };

  KeryxHero.prototype._drawToken = function (x, y, size, rotation, flip, alpha) {
    var sprite = this.tokenSprite;
    if (!sprite) return;
    var ctx = this.ctx;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation);
    ctx.scale(Math.max(0.08, flip), 1);
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sprite, -size / 2, -size * 0.62 / 2, size, size * 0.62);
    ctx.restore();
  };

  KeryxHero.prototype._drawWaterGlyphs = function (p) {
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var pond = this.layout.pond;
    var t = this.time;
    var size = this.narrow ? w * 0.012 : h * 0.0065;

    var groups = this.narrow
      ? [
          { x: pond.x - w * 0.21, y: pond.y - h * 0.103, text: '{ }', phase: 0.2 },
          { x: pond.x + w * 0.18, y: pond.y - h * 0.115, text: '< >', phase: 1.6 },
          { x: pond.x + w * 0.01, y: pond.y + h * 0.045, text: '<>', phase: 2.6 }
        ]
      : [
          { x: pond.x - w * 0.3, y: pond.y - h * 0.125, text: '{ }', phase: 0.2 },
          { x: pond.x + w * 0.21, y: pond.y - h * 0.14, text: '< >', phase: 1.6 },
          { x: pond.x + w * 0.02, y: pond.y + h * 0.055, text: '< >', phase: 2.6 }
        ];

    var alphaBase = smoothstep(PH.convergeStart, PH.convergeStart + 0.1, p);
    if (p > PH.touch) alphaBase *= 0.42;

    for (var i = 0; i < groups.length; i += 1) {
      var g = groups[i];
      var pulse = 0.7 + 0.3 * Math.sin(t * 1.05 + g.phase);
      var alpha = alphaBase * pulse * 0.46;
      if (alpha <= 0.01) continue;
      this._drawPixelText(
        g.text,
        g.x,
        g.y + Math.sin(t * 0.6 + g.phase) * 2,
        size,
        this.palette.cyan,
        alpha,
        'center'
      );
    }
  };

  KeryxHero.prototype._getBirdState = function (p) {
    var layout = this.layout;
    var w = this.width;
    var h = this.height;
    var Hc = layout.birdSize;
    var fs = layout.frameScale;
    var t = this.time;

    if (p < PH.diveStart) {
      var perchAlpha = smoothstep(PH.convergeStart, PH.convergeStart + 0.09, p) *
        (1 - smoothstep(PH.diveStart - 0.025, PH.diveStart, p));
      return {
        frame: 0,
        x: layout.perch.x,
        y: layout.perch.y + Math.sin(t * 0.85) * h * 0.003,
        cell: Hc * fs.perch,
        mirror: true,
        rotation: -0.02,
        alpha: perchAlpha
      };
    }

    if (p < PH.touch) {
      var u = clamp01((p - PH.diveStart) / (PH.touch - PH.diveStart));
      var pos = bezier(layout.perch, layout.dive.c1, layout.dive.c2, layout.touch, u);
      var tangent = bezierTangent(layout.perch, layout.dive.c1, layout.dive.c2, layout.touch, u);
      var diveRotation = clamp(Math.atan2(tangent.y, tangent.x) * 0.55, -0.22, 0.72);
      return {
        frame: 1,
        x: pos.x,
        y: pos.y,
        cell: Hc * fs.dive * lerp(0.68, 1, easeOutCubic(u)),
        mirror: true,
        rotation: diveRotation,
        alpha: smoothstep(PH.diveStart, PH.diveStart + 0.015, p)
      };
    }

    if (p < PH.catch) {
      return {
        frame: 2,
        x: layout.touch.x,
        y: layout.touch.y,
        cell: Hc * fs.touch,
        mirror: true,
        rotation: 0,
        alpha: 1
      };
    }

    if (p < PH.hover) {
      var rise = easeInOutCubic((p - PH.catch) / (PH.hover - PH.catch));
      return {
        frame: 3,
        x: lerp(layout.touch.x, layout.hover.x, rise),
        y: lerp(layout.touch.y, layout.hover.y, rise) - Math.sin(rise * Math.PI) * h * 0.014,
        cell: Hc * fs.catch * (1 + 0.02 * rise),
        mirror: false,
        rotation: lerp(0.12, 0, rise),
        alpha: 1
      };
    }

    return {
      frame: 4,
      x: layout.hover.x + Math.sin(t * 0.6) * w * 0.0016,
      y: layout.hover.y + Math.sin(t * 1.35 + 0.4) * h * 0.005,
      cell: Hc * fs.hover * (1 + Math.sin(t * 0.85) * 0.012),
      mirror: false,
      rotation: Math.sin(t * 0.5) * 0.02,
      alpha: 1
    };
  };

  KeryxHero.prototype._drawBird = function (p) {
    var state = this._getBirdState(p);
    if (!state || state.alpha <= 0.01) return;
    var sheet = this.art.bird;
    if (!sheet) return;

    var ctx = this.ctx;
    var x = state.x + this.pointer.x * (this.narrow ? 5 : 9);
    var y = state.y + this.pointer.y * (this.narrow ? 3 : 6);
    var cellW = state.cell * sheet.frameWidth / sheet.frameHeight;
    var colCount = sheet.cols || 1;
    var frame = clamp(state.frame, 0, sheet.frames - 1);
    var sx = (frame % colCount) * sheet.frameWidth;
    var sy = Math.floor(frame / colCount) * sheet.frameHeight;

    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(state.rotation);
    ctx.scale(state.mirror ? -1 : 1, 1);
    ctx.globalAlpha = state.alpha;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(
      sheet.img,
      sx,
      sy,
      sheet.frameWidth,
      sheet.frameHeight,
      -cellW / 2,
      -state.cell / 2,
      cellW,
      state.cell
    );
    ctx.restore();
  };

  KeryxHero.prototype._drawTrail = function (p) {
    if (p < PH.diveStart || p > PH.touch + 0.005) return;
    var ctx = this.ctx;
    var layout = this.layout;
    var u = clamp01((p - PH.diveStart) / (PH.touch - PH.diveStart));
    if (u <= 0.01) return;

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 13; i += 1) {
      var uu = u - i * 0.013;
      if (uu < 0) break;
      var pt = bezier(layout.perch, layout.dive.c1, layout.dive.c2, layout.touch, uu);
      var seed = i * 12.37 + 1.1;
      var size = 1.1 + hash01(seed) * 2.1;
      var ox = (hash01(seed + 2.1) - 0.5) * 18;
      var oy = (hash01(seed + 4.2) - 0.5) * 14;
      var alpha = (1 - i / 14) * 0.52;
      ctx.fillStyle = i % 3 === 0 ? rgba(this.palette.gold, 1) : rgba(this.palette.cyan, 1);
      ctx.globalAlpha = alpha;
      ctx.fillRect(pt.x + ox, pt.y + oy, size, size);
    }

    /* A handful of looser gold sparks falling away from the dive path. */
    for (var j = 0; j < 5; j += 1) {
      var uu2 = u - 0.045 - j * 0.03;
      if (uu2 < 0) break;
      var pt2 = bezier(layout.perch, layout.dive.c1, layout.dive.c2, layout.touch, uu2);
      ctx.fillStyle = rgba(this.palette.gold, 1);
      ctx.globalAlpha = (1 - j / 6) * 0.3;
      ctx.fillRect(pt2.x + (hash01(j + 8) - 0.5) * 30, pt2.y + (hash01(j + 18) - 0.5) * 24, 1.8, 1.8);
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawAmbientWater = function (p) {
    var pond = this.layout.pond;
    var layout = this.layout;
    var t = this.time;
    var groups = [
      {
        x: pond.x - layout.rippleW * 0.17,
        y: pond.y + layout.rippleW * 0.065,
        phase: 0,
        period: 7.6,
        rx: layout.rippleW * 0.37
      },
      {
        x: pond.x + layout.rippleW * 0.17,
        y: pond.y - layout.rippleW * 0.015,
        phase: 4.2,
        period: 9.0,
        rx: layout.rippleW * 0.28
      }
    ];
    for (var i = 0; i < groups.length; i += 1) {
      var g = groups[i];
      var age = (t + g.phase) % g.period;
      this._paintRippleRings(
        g.x,
        g.y,
        layout.rippleW * 0.018,
        g.rx,
        age,
        g.period * 0.88,
        0.22,
        this.palette.cyan,
        this.palette.cyan,
        2,
        this.narrow ? 1.1 : 1.4,
        0.47
      );
    }
  };

  KeryxHero.prototype._drawMainWater = function (p) {
    var ctx = this.ctx;
    var pond = this.layout.pond;
    var layout = this.layout;
    var age = (p - PH.touch) * this.duration;
    if (age < 0) return;

    var maxAge = 3.2;
    if (age > maxAge) return;

    if (this.art.ripple) {
      var widthScale = 0.9 + 0.15 * easeOutCubic(clamp01(age / 2.8));
      var width = layout.rippleW * widthScale;
      var fadeWindows = [
        [0.0, 0.65, 0.25, 0.25],
        [0.3, 1.25, 0.35, 0.35],
        [0.9, 2.0, 0.4, 0.4],
        [1.55, 3.0, 0.45, 0.55]
      ];
      for (var i = 0; i < 4; i += 1) {
        var wdw = fadeWindows[i];
        var alpha = smoothstep(wdw[0], wdw[0] + wdw[2], age) *
          (1 - smoothstep(wdw[1] - wdw[3], wdw[1], age));
        if (alpha <= 0.01) continue;
        this._drawRippleAsset(i, pond.x, pond.y, width * (1 + i * 0.015), alpha * 0.82);
      }
    }

    this._paintRippleRings(
      pond.x,
      pond.y,
      layout.rippleW * 0.05,
      layout.rippleW * 0.48,
      age,
      2.6,
      0.36,
      this.palette.cyan,
      this.palette.gold,
      3,
      this.narrow ? 1.6 : 2.2,
      0.47
    );

    this._paintGoldPulse(pond.x, pond.y, layout.rippleW * 0.34, age, 1.8, 0.55);
  };

  KeryxHero.prototype._drawEffects = function () {
    var ctx = this.ctx;
    for (var i = 0; i < this.effects.length; i += 1) {
      var effect = this.effects[i];
      if (!effect.active) continue;
      var t = clamp01(effect.age / effect.life);

      if (effect.kind === 'rippleAsset') {
        if (!this.art.ripple) continue;
        var width = lerp(effect.startWidth, effect.endWidth, easeOutCubic(t));
        var a = effect.alpha * smoothstep(0, 0.1, t) * (1 - smoothstep(0.58, 1, t));
        this._drawRippleAsset(effect.frame, effect.x, effect.y, width, a);
      } else if (effect.kind === 'ring') {
        var a2 = effect.alpha * (1 - smoothstep(0.55, 1, t)) * smoothstep(0, 0.08, t);
        this._paintRippleRings(
          effect.x,
          effect.y,
          effect.r0,
          effect.r1,
          effect.age,
          effect.life,
          a2,
          effect.color,
          effect.innerColor,
          effect.rings,
          effect.width,
          0.47
        );
      } else if (effect.kind === 'pulse') {
        this._paintGoldPulse(
          effect.x,
          effect.y,
          this.layout.rippleW * 0.26,
          effect.age,
          effect.life,
          effect.alpha
        );
      }
    }
  };

  KeryxHero.prototype._drawRippleAsset = function (frame, x, y, width, alpha) {
    var sheet = this.art.ripple;
    if (!sheet) return;
    var ctx = this.ctx;
    var f = clamp(Math.floor(frame), 0, sheet.frames - 1);
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    var dw = width;
    var dh = width * sheet.frameHeight / sheet.frameWidth;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(sheet.img, sx, sy, sheet.frameWidth, sheet.frameHeight, x - dw / 2, y - dh / 2, dw, dh);
    ctx.restore();
  };

  KeryxHero.prototype._paintRippleRings = function (x, y, r0, r1, age, life, alpha, color, innerColor, rings, lineWidth, ratio) {
    var ctx = this.ctx;
    if (!rings) rings = 1;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(1, ratio || 0.47);
    ctx.lineCap = 'butt';
    for (var i = 0; i < rings; i += 1) {
      var offset = i * 0.15 * life;
      var t = (age - offset) / life;
      if (t < 0 || t > 1) continue;
      var radius = lerp(r0, r1, easeOutCubic(t));
      var a = alpha * Math.pow(1 - t, 1.45) * smoothstep(0, 0.08, t);
      if (a <= 0.006) continue;
      ctx.globalAlpha = a;
      ctx.strokeStyle = i === rings - 1 && innerColor ? innerColor : color;
      ctx.lineWidth = lineWidth * (1 - 0.25 * t);
      ctx.setLineDash([Math.max(2, radius * 0.075), Math.max(1.6, radius * 0.052)]);
      ctx.lineDashOffset = -age * radius * 0.12 + i * 7;
      ctx.beginPath();
      ctx.arc(0, 0, radius, 0, TAU);
      ctx.stroke();
    }
    ctx.restore();
  };

  KeryxHero.prototype._paintGoldPulse = function (x, y, size, age, life, alpha) {
    if (age < 0 || age > life) return;
    var ctx = this.ctx;
    var t = clamp01(age / life);
    var fade = 1 - t;
    var e = easeOutCubic(t);

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';

    var glowRadius = size * (0.45 + 0.9 * e);
    var glow = ctx.createRadialGradient(x, y, 0, x, y, glowRadius);
    glow.addColorStop(0, rgba(this.palette.gold, 0.5 * fade * fade * alpha));
    glow.addColorStop(0.28, rgba(this.palette.gold, 0.22 * fade * alpha));
    glow.addColorStop(1, rgba(this.palette.gold, 0));
    ctx.fillStyle = glow;
    ctx.fillRect(x - glowRadius, y - glowRadius, glowRadius * 2, glowRadius * 2);

    ctx.globalAlpha = 1;
    ctx.strokeStyle = rgba(this.palette.gold, 0.62 * fade * fade * alpha);
    ctx.lineWidth = 2.2 * (1 - 0.35 * t);
    ctx.setLineDash([Math.max(3, size * 0.06), Math.max(2, size * 0.045)]);
    ctx.lineDashOffset = -age * 42;
    ctx.beginPath();
    ctx.ellipse(x, y, size * (0.18 + 0.82 * e), size * (0.18 + 0.82 * e) * 0.47, 0, 0, TAU);
    ctx.stroke();

    if (t < 0.32) {
      var f = (1 - t / 0.32) * alpha;
      ctx.fillStyle = rgba(this.palette.peach2, f);
      var s = size * 0.06;
      ctx.fillRect(x - s * 3.2, y - 0.7, s * 6.4, 1.4);
      ctx.fillRect(x - 0.7, y - s * 3.2, 1.4, s * 6.4);
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawFish = function (p) {
    var image = this.art.fish || this.fallbackFish;
    if (!image) return;
    var ctx = this.ctx;
    var layout = this.layout;
    var pond = layout.pond;

    if (p >= 0.235 && p < PH.touch) {
      var alpha = smoothstep(0.235, 0.29, p) * 0.58;
      var x = pond.x + Math.sin(this.time * 0.8) * layout.rippleW * 0.05;
      var y = pond.y + layout.rippleW * 0.04 + Math.sin(this.time * 0.95 + 1.2) * 4;
      this._drawFishImage(image, x, y, layout.fishW * 0.72, Math.sin(this.time * 0.6) * 0.08, alpha);
      return;
    }

    if (p >= PH.touch && p < PH.catch) {
      var u = clamp01((p - PH.touch) / (PH.catch - PH.touch));
      var e = easeInOutCubic(u);
      var catchState = this._getBirdState(PH.catch);
      var Hc = layout.birdSize * layout.frameScale.catch;
      var targetX = catchState.x - Hc * 0.32;
      var targetY = catchState.y - Hc * 0.31;
      var start = { x: pond.x, y: pond.y + layout.rippleW * 0.015 };
      var c1 = { x: pond.x - layout.rippleW * 0.12, y: pond.y - layout.rippleW * 0.25 };
      var c2 = { x: targetX + Hc * 0.2, y: targetY + Hc * 0.3 };
      var pos = bezier(start, c1, c2, { x: targetX, y: targetY }, e);
      var fishW = lerp(layout.fishW * 0.72, layout.fishW * 0.5, e);
      var fishAlpha = 1 - smoothstep(0.36, PH.catch, p) * 0.9;
      this._drawFishImage(image, pos.x, pos.y, fishW, lerp(0.12, -0.35, e), fishAlpha);
    }
  };

  KeryxHero.prototype._drawFishImage = function (image, x, y, width, rotation, alpha) {
    if (alpha <= 0.005) return;
    var ctx = this.ctx;
    var iw = image.naturalWidth || image.width;
    var ih = image.naturalHeight || image.height;
    var height = width * ih / iw;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation || 0);
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(image, -width / 2, -height / 2, width, height);
    ctx.restore();
  };

  KeryxHero.prototype._drawKSeal = function (p) {
    var a = smoothstep(0.43, 0.545, p);
    if (a <= 0.005) return;
    var ctx = this.ctx;
    var layout = this.layout;
    var size = layout.sealSize;
    var x = layout.seal.x + this.pointer.x * 4 + Math.sin(this.time * 0.55) * 2;
    var y = layout.seal.y + this.pointer.y * 3 + Math.cos(this.time * 0.48) * 2;
    var alpha = a * (this.narrow ? 0.54 : 0.62);
    var scale = 0.92 + 0.08 * easeOutCubic(a);

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    var glow = ctx.createRadialGradient(x, y, 0, x, y, size * 0.85);
    glow.addColorStop(0, rgba(this.palette.gold, 0.1 * a));
    glow.addColorStop(0.6, rgba(this.palette.gold, 0.035 * a));
    glow.addColorStop(1, rgba(this.palette.gold, 0));
    ctx.fillStyle = glow;
    ctx.fillRect(x - size, y - size, size * 2, size * 2);
    ctx.restore();

    if (this.art.seal) {
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.imageSmoothingEnabled = true;
      ctx.translate(x, y);
      ctx.scale(scale, scale);
      ctx.drawImage(this.art.seal, -size / 2, -size / 2, size, size);
      ctx.restore();
    } else {
      this._drawSealFallback(x, y, size, alpha * scale);
    }
  };

  KeryxHero.prototype._drawBirdTailPoint = function (state) {
    var sheet = this.art.bird;
    if (!sheet) return null;
    var cellW = state.cell * sheet.frameWidth / sheet.frameHeight;
    var dx = 0.285 * cellW;
    var dy = 0.235 * state.cell;
    if (state.mirror) dx = -dx;
    var cos = Math.cos(state.rotation);
    var sin = Math.sin(state.rotation);
    return {
      x: state.x + dx * cos - dy * sin,
      y: state.y + dx * sin + dy * cos
    };
  };

  KeryxHero.prototype._drawTailGlints = function (p) {
    if (p < PH.hover - 0.01) return;
    if (p < PH.catch) return;
    var state = this._getBirdState(p);
    if (!state || state.frame !== 4) return;
    var pt = this._drawBirdTailPoint(state);
    if (!pt) return;

    var ctx = this.ctx;
    var t = this.time;
    var strong = this.ctaHover;
    var base = strong ? 0.28 : 0.14;

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 3; i += 1) {
      var phase = t * (1.25 + i * 0.42) + i * 2.15;
      var flick = 0.5 + 0.5 * Math.sin(phase);
      var alpha = (base + flick * (strong ? 0.72 : 0.34));
      if (alpha <= 0.015) continue;
      var sx = pt.x + (i === 0 ? 0 : (i === 1 ? 12 : -9)) + Math.sin(t * 1.7 + i) * 2;
      var sy = pt.y + (i === 0 ? 0 : (i === 1 ? -7 : 9)) + Math.cos(t * 1.3 + i) * 2;
      var s = strong ? 2.8 + flick * 2.0 : 1.6 + flick * 1.5;
      ctx.fillStyle = rgba(this.palette.gold, alpha);
      ctx.fillRect(sx, sy, s, s);
      if (flick > 0.72) {
        ctx.fillRect(sx - s, sy + s * 0.35, s * 3, s * 0.45);
        ctx.fillRect(sx + s * 0.35, sy - s, s * 0.45, s * 3);
      }
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawCodeCard = function (p) {
    var ctx = this.ctx;
    var layout = this.layout;
    var cardW = layout.cardW;
    var cardH = cardW * 0.62;
    var sealX = layout.seal.x + this.pointer.x * 4;
    var sealY = layout.seal.y + this.pointer.y * 3;
    var endX = sealX + layout.sealSize * 0.52;
    var endY = sealY - layout.sealSize * 0.1;

    var catchState = this._getBirdState(PH.catch);
    var Hc = layout.birdSize * layout.frameScale.catch;
    var startX = catchState.x - Hc * 0.28 + this.pointer.x * 9;
    var startY = catchState.y - Hc * 0.3 + this.pointer.y * 6;

    var move = smoothstep(PH.catch, 0.495, p);
    var cardAlpha = smoothstep(PH.catch, PH.catch + 0.035, p) * (1 - smoothstep(0.52, 0.585, p));
    var cardScale = 0.8 + 0.2 * easeOutCubic(smoothstep(PH.catch, PH.catch + 0.055, p));
    var x = lerp(startX, endX, move) + Math.sin(move * Math.PI) * 10;
    var y = lerp(startY, endY, move) - Math.sin(move * Math.PI) * 22;

    if (cardAlpha > 0.01) {
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(cardScale, cardScale);
      ctx.globalAlpha = cardAlpha;

      ctx.fillStyle = rgba(this.palette.ink, 0.82);
      traceRoundRect(ctx, -cardW / 2, -cardH / 2, cardW, cardH, Math.max(2, cardW * 0.025));
      ctx.fill();
      ctx.strokeStyle = rgba(this.palette.gold, 0.62);
      ctx.lineWidth = 1.2;
      ctx.stroke();

      var inset = cardW * 0.12;
      ctx.fillStyle = rgba(this.palette.cyan, 0.7);
      ctx.fillRect(-cardW * 0.34, -cardH * 0.2, cardW * 0.28, Math.max(1.5, cardH * 0.045));
      ctx.fillStyle = rgba(this.palette.text, 0.35);
      ctx.fillRect(-cardW * 0.34, -cardH * 0.03, cardW * 0.2, Math.max(1.5, cardH * 0.045));
      ctx.fillStyle = rgba(this.palette.gold, 0.66);
      ctx.fillRect(-cardW * 0.34, cardH * 0.14, cardW * 0.26, Math.max(1.5, cardH * 0.045));

      this._drawPixelText('>_', -cardW * 0.34, -cardH * 0.4, Math.max(1, cardH * 0.07), this.palette.gold, 0.85, 'left');

      ctx.fillStyle = rgba(this.palette.gold, 0.1);
      ctx.beginPath();
      ctx.arc(cardW * 0.28, -cardH * 0.02, cardW * 0.16, 0, TAU);
      ctx.fill();
      ctx.strokeStyle = rgba(this.palette.gold, 0.42);
      ctx.lineWidth = 1;
      ctx.stroke();
      this._drawCheck(cardW * 0.28, -cardH * 0.03, cardW * 0.17, this.palette.gold, 0.92, Math.max(1.4, cardW * 0.014));
      ctx.restore();
    }

    var checkAlpha = smoothstep(0.5, 0.56, p);
    if (checkAlpha > 0.01) {
      var ping = 0.82 + 0.12 * Math.sin(this.time * 2.1);
      var s = layout.sealSize * 0.23;
      ctx.save();
      ctx.translate(endX + layout.sealSize * 0.03, endY - layout.sealSize * 0.1);
      ctx.globalAlpha = checkAlpha * 0.9;
      ctx.fillStyle = rgba(this.palette.ink, 0.66);
      traceRoundRect(ctx, -s, -s, s * 2, s * 2, s * 0.18);
      ctx.fill();
      ctx.strokeStyle = rgba(this.palette.gold, 0.52);
      ctx.lineWidth = 1;
      ctx.stroke();
      this._drawCheck(0, 0, s * 1.15, this.palette.gold, ping, Math.max(1.5, s * 0.16));
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawCodeBurst = function (p) {
    var age = (p - PH.touch) * this.duration;
    if (age < 0 || age > 1.6) return;
    var ctx = this.ctx;
    var layout = this.layout;
    var pond = layout.pond;
    var t = age / 1.6;
    var eased = easeOutCubic(t);
    var chars = ['<', '>', '{', '}', '[', ']', '/', '=', ';'];
    var alpha = (1 - smoothstep(0.55, 1, t)) * 0.82;
    if (alpha <= 0.01) return;
    var baseSize = this.narrow ? this.width * 0.0076 : this.width * 0.00155;

    ctx.save();
    for (var i = 0; i < 7; i += 1) {
      var angle = -2.35 + i * 0.55 + hash01(i * 4.1) * 0.28;
      var radius = layout.rippleW * (0.1 + 0.36 * eased) * (0.65 + hash01(i * 2.7) * 0.45);
      var x = pond.x + Math.cos(angle) * radius;
      var y = pond.y + Math.sin(angle) * radius * 0.5 - eased * 34;
      this._drawPixelText(chars[i % chars.length], x, y, baseSize, i % 3 === 0 ? this.palette.gold : this.palette.cyan, alpha, 'center');
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawMotes = function () {
    var ctx = this.ctx;
    for (var i = 0; i < this.motes.length; i += 1) {
      var mote = this.motes[i];
      if (!mote.active) continue;
      var t = clamp01(mote.age / mote.life);
      var alpha = Math.pow(1 - t, 1.5);
      if (alpha <= 0.01) continue;
      ctx.save();
      ctx.translate(mote.x, mote.y);
      ctx.rotate(mote.rotation);
      ctx.globalAlpha = alpha;
      ctx.fillStyle = mote.color;
      if (mote.cross) {
        ctx.fillRect(-mote.size * 1.7, -mote.size * 0.32, mote.size * 3.4, mote.size * 0.64);
        ctx.fillRect(-mote.size * 0.32, -mote.size * 1.7, mote.size * 0.64, mote.size * 3.4);
      } else {
        ctx.fillRect(-mote.size / 2, -mote.size / 2, mote.size, mote.size);
      }
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawSceneFade = function (p) {
    if (this.reduced || this.previewOnly || this.finished) return;
    var fadeIn = 1 - smoothstep(0, PH.fadeIn, p);
    var fadeOut = this.config.loop !== false ? smoothstep(PH.fadeOutStart, 1, p) : 0;
    var alpha = Math.max(fadeIn, fadeOut);
    if (alpha <= 0.002) return;
    var ctx = this.ctx;
    ctx.save();
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = rgba(this.palette.ink, alpha);
    ctx.fillRect(0, 0, this.width, this.height);
    ctx.restore();
  };

  /* ------------------------------------------------------------------------
     Procedural fallback art (used whenever an asset path is empty or fails)
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._buildTokenSprite = function () {
    var canvas = createCanvas(32, 32);
    var c = canvas.getContext('2d');
    var g = c.createRadialGradient(11, 10, 1, 15, 16, 16);
    g.addColorStop(0, this.palette.peach2);
    g.addColorStop(0.35, this.palette.gold);
    g.addColorStop(1, mixHex(this.palette.gold, this.palette.ink, 0.3));
    c.fillStyle = g;
    c.beginPath();
    c.arc(16, 16, 14, 0, TAU);
    c.fill();
    c.strokeStyle = rgba(this.palette.ink, 0.55);
    c.lineWidth = 1.2;
    c.stroke();

    c.globalCompositeOperation = 'destination-out';
    c.fillRect(12, 12, 8, 8);
    c.globalCompositeOperation = 'source-over';

    c.strokeStyle = rgba(this.palette.peach2, 0.5);
    c.lineWidth = 1.4;
    c.beginPath();
    c.arc(16, 16, 9, 0, TAU);
    c.stroke();
    c.fillStyle = rgba(this.palette.peach2, 0.65);
    c.fillRect(8, 8, 2, 2);
    return canvas;
  };

  KeryxHero.prototype._buildFallbackPetals = function () {
    var canvas = createCanvas(512, 64);
    var c = canvas.getContext('2d');
    var rnd = mulberry32(0x51F15E);
    for (var i = 0; i < 8; i += 1) {
      var x = i * 64 + 32;
      var y = 32;
      c.save();
      c.translate(x, y);
      c.rotate((i % 3 - 1) * 0.45 + (rnd() - 0.5) * 0.3);
      c.scale(0.86 + rnd() * 0.15, 0.86 + rnd() * 0.15);
      var g = c.createLinearGradient(0, -25, 0, 27);
      g.addColorStop(0, this.palette.peach2);
      g.addColorStop(0.52, this.palette.peach);
      g.addColorStop(1, mixHex(this.palette.peach, this.palette.ink, 0.16));
      c.fillStyle = g;
      c.beginPath();
      c.moveTo(0, -25);
      c.bezierCurveTo(17, -22, 24, -4, 17, 10);
      c.bezierCurveTo(12, 18, 4, 23, 0, 27);
      c.bezierCurveTo(-4, 23, -12, 18, -17, 10);
      c.bezierCurveTo(-24, -4, -17, -22, 0, -25);
      c.closePath();
      c.fill();
      c.strokeStyle = rgba(this.palette.ink, 0.24);
      c.lineWidth = 1;
      c.stroke();
      c.strokeStyle = rgba(this.palette.gold, 0.3);
      c.lineWidth = 0.8;
      c.beginPath();
      c.moveTo(0, -16);
      c.quadraticCurveTo(7, -4, 0, 19);
      c.stroke();
      c.fillStyle = rgba(this.palette.peach2, 0.55);
      c.beginPath();
      c.ellipse(-7, -8, 5, 10, -0.6, 0, TAU);
      c.fill();
      c.restore();
    }
    return {
      img: canvas,
      frameWidth: 64,
      frameHeight: 64,
      cols: 8,
      rows: 1,
      frames: 8
    };
  };

  KeryxHero.prototype._buildFallbackBird = function () {
    var cellW = 340;
    var cellH = 240;
    var lowW = 85;
    var lowH = 60;
    var atlas = createCanvas(cellW * 5, cellH);
    var atlasCtx = atlas.getContext('2d');
    atlasCtx.clearRect(0, 0, atlas.width, atlas.height);

    for (var i = 0; i < 5; i += 1) {
      var low = createCanvas(lowW, lowH);
      var lc = low.getContext('2d');
      lc.imageSmoothingEnabled = true;

      /* Draw the pose in 170x120 design space, then deliberately downsample it
         to 85x60 and threshold the alpha. Nearest-neighbour enlargement gives
         the fallback a chunky pixel-art edge instead of a smooth vector look. */
      lc.save();
      lc.translate(lowW / 2, lowH / 2);
      lc.scale(0.78 * 0.5, 0.78 * 0.5);
      lc.translate(-85, -60);
      paintFallbackBirdPose(lc, i, this.palette);
      lc.restore();

      try {
        var imageData = lc.getImageData(0, 0, lowW, lowH);
        var data = imageData.data;
        for (var p = 0; p < data.length; p += 4) {
          if (data[p + 3] < 118) {
            data[p] = 0;
            data[p + 1] = 0;
            data[p + 2] = 0;
            data[p + 3] = 0;
          } else {
            data[p + 3] = 255;
          }
        }
        lc.putImageData(imageData, 0, 0);
      } catch (e) {
        /* Canvas remains a valid fallback even if alpha thresholding is blocked. */
      }

      atlasCtx.imageSmoothingEnabled = false;
      atlasCtx.drawImage(low, 0, 0, lowW, lowH, i * cellW, 0, cellW, cellH);
    }

    return {
      img: atlas,
      frameWidth: cellW,
      frameHeight: cellH,
      cols: 5,
      rows: 1,
      frames: 5
    };
  };

  KeryxHero.prototype._buildFallbackBackground = function () {
    var canvas = createCanvas(1600, 900);
    paintFallbackBackground(canvas, this.palette);
    return canvas;
  };

  KeryxHero.prototype._buildFallbackPeach = function () {
    var canvas = createCanvas(900, 800);
    paintFallbackPeach(canvas, this.palette);
    return canvas;
  };

  KeryxHero.prototype._buildFallbackFish = function () {
    var canvas = createCanvas(562, 340);
    paintFallbackFish(canvas, this.palette);
    return canvas;
  };

  KeryxHero.prototype._drawPixelText = function (text, x, y, cell, color, alpha, align) {
    if (!text) return;
    var ctx = this.ctx;
    var total = text.length * 6 * cell - cell;
    var startX = x;
    if (align === 'center') startX -= total / 2;
    else if (align === 'right') startX -= total;

    ctx.save();
    ctx.fillStyle = color;
    ctx.globalAlpha *= alpha == null ? 1 : alpha;
    var cursor = startX;
    for (var i = 0; i < text.length; i += 1) {
      var glyph = PIXEL_FONT[text.charAt(i)] || PIXEL_FONT[' '];
      for (var row = 0; row < 7; row += 1) {
        for (var col = 0; col < 5; col += 1) {
          if (glyph[row].charAt(col) === '#') {
            ctx.fillRect(cursor + col * cell, y + row * cell, cell, cell);
          }
        }
      }
      cursor += 6 * cell;
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawCheck = function (x, y, size, color, alpha, lineWidth) {
    var ctx = this.ctx;
    ctx.save();
    ctx.translate(x, y);
    ctx.globalAlpha *= alpha == null ? 1 : alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth || Math.max(1.4, size * 0.16);
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(-size * 0.38, 0);
    ctx.lineTo(-size * 0.06, size * 0.3);
    ctx.lineTo(size * 0.48, -size * 0.34);
    ctx.stroke();
    ctx.restore();
  };

  KeryxHero.prototype._drawSealFallback = function (x, y, size, alpha) {
    var ctx = this.ctx;
    var gold = this.palette.gold;
    var ivory = this.palette.ivory;
    var kRows = [
      '1100001',
      '1100010',
      '1100100',
      '1111000',
      '1100100',
      '1100010',
      '1100001'
    ];
    var cell = size * 0.068;
    var side = size * 0.78;
    var startX = x - side / 2;
    var startY = y - side / 2;
    var kx = x - cell * 3.5;
    var ky = y - cell * 3.5;

    ctx.save();
    ctx.globalAlpha *= alpha == null ? 1 : alpha;
    ctx.fillStyle = rgba(this.palette.ink, 0.58);
    ctx.strokeStyle = rgba(gold, 0.9);
    ctx.lineWidth = Math.max(1, size * 0.022);
    ctx.fillRect(startX, startY, side, side);
    ctx.strokeRect(startX, startY, side, side);
    ctx.strokeStyle = rgba(gold, 0.24);
    ctx.lineWidth = 1;
    ctx.strokeRect(x - side * 0.41, y - side * 0.41, side * 0.82, side * 0.82);

    for (var row = 0; row < 7; row += 1) {
      for (var col = 0; col < 7; col += 1) {
        if (kRows[row].charAt(col) !== '1') continue;
        ctx.fillStyle = col < 2 ? rgba(ivory, 0.94) : rgba(gold, 0.94);
        ctx.fillRect(kx + col * cell, ky + row * cell, cell, cell);
      }
    }

    ctx.fillStyle = rgba(this.palette.cyan, 0.7);
    ctx.fillRect(x + size * 0.2, y - size * 0.21, size * 0.06, size * 0.06);
    ctx.fillStyle = rgba(gold, 0.5);
    ctx.fillRect(startX + 4, startY + 4, 4, 4);
    ctx.fillRect(startX + side - 8, startY + side - 8, 4, 4);
    ctx.restore();
  };

  /* ------------------------------------------------------------------------
     Fallback painting helpers
     ------------------------------------------------------------------------ */

  function mixHex(a, b, t) {
    var ca = parseHex(a);
    var cb = parseHex(b);
    if (!ca || !cb) return a;
    t = clamp01(t);
    return '#' +
      ('0' + Math.round(lerp(ca[0], cb[0], t)).toString(16)).slice(-2) +
      ('0' + Math.round(lerp(ca[1], cb[1], t)).toString(16)).slice(-2) +
      ('0' + Math.round(lerp(ca[2], cb[2], t)).toString(16)).slice(-2);
  }

  function traceRoundRect(c, x, y, w, h, r) {
    r = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2);
    c.beginPath();
    c.moveTo(x + r, y);
    c.lineTo(x + w - r, y);
    c.quadraticCurveTo(x + w, y, x + w, y + r);
    c.lineTo(x + w, y + h - r);
    c.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    c.lineTo(x + r, y + h);
    c.quadraticCurveTo(x, y + h, x, y + h - r);
    c.lineTo(x, y + r);
    c.quadraticCurveTo(x, y, x + r, y);
    c.closePath();
  }

  function paintLeaf(c, x, y, length, width, angle, color, alpha) {
    c.save();
    c.translate(x, y);
    c.rotate(angle);
    c.globalAlpha *= alpha == null ? 1 : alpha;
    c.fillStyle = color;
    c.beginPath();
    c.moveTo(0, 0);
    c.quadraticCurveTo(length * 0.52, -width, length, 0);
    c.quadraticCurveTo(length * 0.52, width, 0, 0);
    c.closePath();
    c.fill();
    c.restore();
  }

  function paintLeafSpray(c, x, y, scale, angle, palette, alpha) {
    var stem = mixHex(palette.bamboo, palette.ink, 0.2);
    var colors = [
      mixHex(palette.bambooLight, palette.cyan, 0.12),
      palette.bambooLight,
      mixHex(palette.bambooLight, palette.bamboo, 0.62)
    ];
    c.save();
    c.translate(x, y);
    c.rotate(angle);
    c.globalAlpha *= alpha == null ? 0.55 : alpha;
    c.strokeStyle = rgba(stem, 0.92);
    c.lineWidth = Math.max(1, scale * 0.018);
    c.beginPath();
    c.moveTo(0, 0);
    c.quadraticCurveTo(scale * 0.45, -scale * 0.06, scale * 0.94, scale * 0.02);
    c.stroke();

    var specs = [
      [0.19, -0.72, 0.64, 0.085],
      [0.32, 0.58, 0.68, 0.08],
      [0.49, -0.46, 0.78, 0.09],
      [0.67, 0.74, 0.82, 0.085],
      [0.83, -0.2, 0.64, 0.07],
      [0.95, 0.3, 0.5, 0.06]
    ];
    for (var i = 0; i < specs.length; i += 1) {
      var s = specs[i];
      paintLeaf(c, scale * s[0], 0, scale * s[2], scale * s[3], s[1], colors[i % colors.length], 0.85);
    }
    c.restore();
  }

  function paintBambooCluster(c, w, h, palette, side, seed) {
    var rnd = mulberry32(seed);
    var xPositions = side === 'left' ? [0.035, 0.095, 0.155] : [0.845, 0.905, 0.965];
    var lean = side === 'left' ? -1 : 1;

    for (var i = 0; i < xPositions.length; i += 1) {
      var xBase = w * xPositions[i] + (rnd() - 0.5) * w * 0.025;
      var xTop = xBase + lean * (w * 0.018 + rnd() * w * 0.03);
      var ctrlX = xBase + lean * (w * 0.007 + rnd() * w * 0.018);
      var width = w * (0.0048 + rnd() * 0.0052);
      var shade = mixHex(palette.bamboo, palette.ink, 0.15 + i * 0.1);

      c.save();
      c.globalAlpha = 0.82;
      c.strokeStyle = rgba(shade, 0.92);
      c.lineCap = 'round';
      c.lineWidth = width;
      c.beginPath();
      c.moveTo(xBase, h + 30);
      c.quadraticCurveTo(ctrlX, h * 0.5, xTop, -20);
      c.stroke();
      c.restore();

      /* Bamboo joints */
      c.save();
      c.globalAlpha = 0.55;
      c.strokeStyle = rgba(mixHex(shade, palette.cyan, 0.2), 0.85);
      c.lineWidth = Math.max(1, width * 0.18);
      for (var j = 0; j < 5; j += 1) {
        var t = 0.16 + j * 0.15;
        var yy = lerp(h + 30, -20, t);
        var xx = lerp(xBase, xTop, t) + lean * w * 0.012 * Math.sin(t * Math.PI);
        c.beginPath();
        c.moveTo(xx - width * 0.55, yy);
        c.lineTo(xx + width * 0.55, yy);
        c.stroke();
      }
      c.restore();

      /* Leaf fans along the stalk */
      for (var k = 0; k < 4; k += 1) {
        var tt = 0.08 + k * 0.17 + rnd() * 0.05;
        var yLeaf = lerp(h + 20, -10, tt);
        var xLeaf = lerp(xBase, xTop, tt) + lean * w * 0.015 * Math.sin(tt * Math.PI);
        var ang = (side === 'left' ? -0.9 : Math.PI + 0.9) + (rnd() - 0.5) * 0.9 + (rnd() < 0.5 ? Math.PI : 0);
        paintLeafSpray(c, xLeaf, yLeaf, h * 0.075, ang, palette, 0.55 + rnd() * 0.16);
      }
    }
  }

  function paintFallbackBackground(canvas, palette) {
    var c = canvas.getContext('2d');
    var w = canvas.width;
    var h = canvas.height;
    var rnd = mulberry32(0xB4C0DE);

    var base = c.createLinearGradient(0, 0, 0, h);
    base.addColorStop(0, '#041015');
    base.addColorStop(0.42, mixHex(palette.bg, palette.bg2, 0.55));
    base.addColorStop(1, palette.bg);
    c.fillStyle = base;
    c.fillRect(0, 0, w, h);

    var moon = c.createRadialGradient(w * 0.63, h * 0.22, 0, w * 0.63, h * 0.22, w * 0.42);
    moon.addColorStop(0, rgba(palette.cyan, 0.16));
    moon.addColorStop(0.3, rgba(palette.cyan, 0.055));
    moon.addColorStop(1, rgba(palette.cyan, 0));
    c.fillStyle = moon;
    c.fillRect(0, 0, w, h);

    /* Stars — deliberately scarce and dull so the scene stays nocturnal. */
    c.save();
    for (var s = 0; s < 48; s += 1) {
      var sx = rnd() * w;
      var sy = rnd() * h * 0.4;
      var sa = 0.08 + rnd() * 0.2;
      c.fillStyle = rgba(s % 5 === 0 ? palette.gold : palette.text, sa);
      c.fillRect(sx, sy, s % 7 === 0 ? 1.8 : 1, s % 7 === 0 ? 1.8 : 1);
    }
    c.restore();

    /* Far hills. Two layers create depth without any external imagery. */
    c.save();
    c.fillStyle = rgba(mixHex(palette.bamboo, palette.bg2, 0.34), 0.72);
    c.beginPath();
    c.moveTo(0, h * 0.58);
    c.bezierCurveTo(w * 0.16, h * 0.5, w * 0.25, h * 0.53, w * 0.37, h * 0.61);
    c.bezierCurveTo(w * 0.46, h * 0.55, w * 0.56, h * 0.5, w * 0.64, h * 0.56);
    c.bezierCurveTo(w * 0.78, h * 0.48, w * 0.88, h * 0.52, w, h * 0.57);
    c.lineTo(w, h * 0.68);
    c.lineTo(0, h * 0.68);
    c.closePath();
    c.fill();

    c.fillStyle = rgba(mixHex(palette.bamboo, palette.ink, 0.42), 0.9);
    c.beginPath();
    c.moveTo(0, h * 0.64);
    c.bezierCurveTo(w * 0.11, h * 0.59, w * 0.27, h * 0.62, w * 0.42, h * 0.68);
    c.bezierCurveTo(w * 0.54, h * 0.64, w * 0.72, h * 0.6, w, h * 0.65);
    c.lineTo(w, h);
    c.lineTo(0, h);
    c.closePath();
    c.fill();
    c.restore();

    /* Pond. */
    var water = c.createLinearGradient(0, h * 0.54, 0, h);
    water.addColorStop(0, rgba(mixHex(palette.bg2, palette.cyan, 0.16), 0.38));
    water.addColorStop(0.35, rgba(mixHex(palette.bg2, palette.bamboo, 0.45), 0.72));
    water.addColorStop(1, palette.bg);
    c.fillStyle = water;
    c.fillRect(0, h * 0.55, w, h * 0.45);

    var waterGlow = c.createRadialGradient(
      w * 0.63, h * 0.7, 0,
      w * 0.63, h * 0.7, w * 0.28
    );
    waterGlow.addColorStop(0, rgba(palette.cyan, 0.15));
    waterGlow.addColorStop(0.45, rgba(palette.gold, 0.035));
    waterGlow.addColorStop(1, rgba(palette.cyan, 0));
    c.fillStyle = waterGlow;
    c.fillRect(0, h * 0.45, w, h * 0.55);

    c.save();
    c.strokeStyle = rgba(palette.cyan, 0.13);
    c.lineWidth = 1.2;
    for (var line = 0; line < 15; line += 1) {
      var ly = h * (0.61 + line * 0.023);
      var lx = w * (0.33 + rnd() * 0.42);
      var lw = w * (0.04 + rnd() * 0.16);
      c.beginPath();
      c.moveTo(lx, ly);
      c.lineTo(lx + lw, ly);
      c.stroke();
    }
    c.restore();

    paintBambooCluster(c, w, h, palette, 'left', 0x1A2B3C);
    paintBambooCluster(c, w, h, palette, 'right', 0x4D5E6F);

    /* Foreground reeds and dark edge falloff. */
    paintLeafSpray(c, w * 0.03, h * 0.98, h * 0.15, 0.55, palette, 0.6);
    paintLeafSpray(c, w * 0.96, h * 0.99, h * 0.14, Math.PI - 0.5, palette, 0.55);

    var fog = c.createLinearGradient(0, h * 0.34, 0, h * 0.7);
    fog.addColorStop(0, rgba(palette.cyan, 0));
    fog.addColorStop(0.5, rgba(palette.cyan, 0.05));
    fog.addColorStop(1, rgba(palette.cyan, 0));
    c.fillStyle = fog;
    c.fillRect(0, 0, w, h);

    var vignette = c.createRadialGradient(w * 0.5, h * 0.45, 0, w * 0.5, h * 0.45, Math.max(w, h) * 0.7);
    vignette.addColorStop(0, rgba(palette.ink, 0));
    vignette.addColorStop(0.6, rgba(palette.ink, 0.15));
    vignette.addColorStop(1, rgba(palette.ink, 0.78));
    c.fillStyle = vignette;
    c.fillRect(0, 0, w, h);
  }

  function paintBlossom(c, x, y, radius, rotation, palette, alpha) {
    c.save();
    c.translate(x, y);
    c.rotate(rotation || 0);
    c.globalAlpha *= alpha == null ? 1 : alpha;
    for (var i = 0; i < 5; i += 1) {
      c.save();
      c.rotate(i * TAU / 5);
      c.fillStyle = i % 2 === 0 ? palette.peach2 : palette.peach;
      c.beginPath();
      c.moveTo(0, 0);
      c.quadraticCurveTo(radius * 0.58, -radius * 0.22, radius * 0.4, -radius * 0.78);
      c.quadraticCurveTo(radius * 0.24, -radius * 1.16, 0, -radius * 0.82);
      c.quadraticCurveTo(-radius * 0.24, -radius * 1.16, -radius * 0.4, -radius * 0.78);
      c.quadraticCurveTo(-radius * 0.58, -radius * 0.22, 0, 0);
      c.closePath();
      c.fill();
      c.restore();
    }
    c.fillStyle = rgba(palette.gold, 0.86);
    c.beginPath();
    c.arc(0, 0, radius * 0.18, 0, TAU);
    c.fill();
    c.fillStyle = rgba(palette.bg, 0.55);
    for (var j = 0; j < 5; j += 1) {
      var a = j * TAU / 5 + 0.4;
      c.fillRect(Math.cos(a) * radius * 0.1 - 0.7, Math.sin(a) * radius * 0.1 - 0.7, 1.4, 1.4);
    }
    c.restore();
  }

  function paintFallbackPeach(canvas, palette) {
    var c = canvas.getContext('2d');
    var w = canvas.width;
    var h = canvas.height;
    var rnd = mulberry32(0x7EA2C4);
    var blossoms = 0;
    var maxBlossoms = 44;
    c.lineCap = 'round';
    c.lineJoin = 'round';

    function branch(x, y, angle, length, width, depth) {
      if (depth <= 0 || blossoms >= maxBlossoms) return;
      var bend = (rnd() - 0.5) * length * 0.22;
      var x2 = x + Math.cos(angle) * length;
      var y2 = y + Math.sin(angle) * length;
      var cx = x + Math.cos(angle) * length * 0.55 - Math.sin(angle) * bend;
      var cy = y + Math.sin(angle) * length * 0.55 + Math.cos(angle) * bend;

      c.strokeStyle = rgba(mixHex(palette.bamboo, palette.ink, 0.46), 0.95);
      c.lineWidth = Math.max(1, width);
      c.beginPath();
      c.moveTo(x, y);
      c.quadraticCurveTo(cx, cy, x2, y2);
      c.stroke();

      if (depth <= 2 || rnd() < 0.34) {
        if (blossoms < maxBlossoms) {
          paintBlossom(c, x2 + (rnd() - 0.5) * 24, y2 + (rnd() - 0.5) * 20, 12 + rnd() * 10, rnd() * TAU, palette, 0.92);
          blossoms += 1;
        }
      } else if (rnd() < 0.35) {
        /* Bud */
        c.fillStyle = rgba(palette.peach, 0.8);
        c.beginPath();
        c.arc(x2 + (rnd() - 0.5) * 16, y2 + (rnd() - 0.5) * 12, 3 + rnd() * 2.5, 0, TAU);
        c.fill();
      }

      if (depth > 1) {
        branch(x2, y2, angle + (rnd() - 0.5) * 0.8 - 0.18, length * 0.74, width * 0.65, depth - 1);
        branch(x2, y2, angle + (rnd() - 0.5) * 0.8 + 0.28, length * 0.62, width * 0.55, depth - 1);
        if (rnd() < 0.5) {
          branch(x2, y2, angle + (rnd() - 0.5) * 1.2, length * 0.46, width * 0.42, depth - 1);
        }
      }
    }

    branch(w * 0.02, h * 0.93, -1.12, w * 0.27, 15, 4);
    branch(w * 0.012, h * 0.84, -0.72, w * 0.17, 10, 3);
    branch(w * 0.08, h * 0.95, -0.8, w * 0.2, 9, 3);

    /* A few dark leaves to anchor the blossoms. */
    for (var i = 0; i < 7; i += 1) {
      var lx = w * (0.08 + rnd() * 0.38);
      var ly = h * (0.34 + rnd() * 0.36);
      paintLeaf(c, lx, ly, 28 + rnd() * 34, 6 + rnd() * 4, -0.7 + rnd() * 1.4, mixHex(palette.bamboo, palette.ink, 0.25), 0.65);
    }
  }

  function paintFallbackFish(canvas, palette) {
    var c = canvas.getContext('2d');
    var w = canvas.width;
    var h = canvas.height;
    c.save();
    c.globalAlpha = 1;

    c.shadowColor = rgba(palette.gold, 0.75);
    c.shadowBlur = 21;

    /* Tail first; it sits behind the body. */
    var tailGradient = c.createLinearGradient(w * 0.7, h * 0.5, w * 0.94, h * 0.38);
    tailGradient.addColorStop(0, palette.gold);
    tailGradient.addColorStop(1, mixHex(palette.gold, palette.ink, 0.22));
    c.fillStyle = tailGradient;
    c.strokeStyle = rgba(palette.peach2, 0.55);
    c.lineWidth = 2.4;
    c.beginPath();
    c.moveTo(w * 0.72, h * 0.5);
    c.lineTo(w * 0.94, h * 0.27);
    c.quadraticCurveTo(w * 0.89, h * 0.48, w * 0.93, h * 0.7);
    c.lineTo(w * 0.72, h * 0.55);
    c.closePath();
    c.fill();
    c.stroke();

    /* Main body. */
    var bodyGradient = c.createLinearGradient(w * 0.2, h * 0.25, w * 0.75, h * 0.75);
    bodyGradient.addColorStop(0, '#FFE7A0');
    bodyGradient.addColorStop(0.38, palette.gold);
    bodyGradient.addColorStop(1, mixHex(palette.gold, palette.ink, 0.3));
    c.fillStyle = bodyGradient;
    c.strokeStyle = rgba(palette.peach2, 0.65);
    c.lineWidth = 3;
    c.beginPath();
    c.moveTo(w * 0.2, h * 0.5);
    c.bezierCurveTo(w * 0.31, h * 0.25, w * 0.6, h * 0.27, w * 0.73, h * 0.48);
    c.bezierCurveTo(w * 0.65, h * 0.72, w * 0.34, h * 0.73, w * 0.2, h * 0.5);
    c.closePath();
    c.fill();
    c.stroke();

    /* Top fin. */
    c.fillStyle = rgba(palette.gold, 0.82);
    c.beginPath();
    c.moveTo(w * 0.46, h * 0.29);
    c.quadraticCurveTo(w * 0.55, h * 0.1, w * 0.61, h * 0.32);
    c.closePath();
    c.fill();

    /* Code-like mark on the body. */
    c.shadowBlur = 6;
    c.strokeStyle = rgba(palette.text, 0.8);
    c.lineWidth = 5;
    c.lineJoin = 'round';
    c.beginPath();
    c.moveTo(w * 0.45, h * 0.4);
    c.lineTo(w * 0.53, h * 0.5);
    c.lineTo(w * 0.45, h * 0.6);
    c.stroke();

    /* Eye. */
    c.shadowBlur = 0;
    c.fillStyle = rgba(palette.ink, 0.9);
    c.beginPath();
    c.arc(w * 0.3, h * 0.45, 5, 0, TAU);
    c.fill();
    c.fillStyle = rgba(palette.text, 0.86);
    c.beginPath();
    c.arc(w * 0.292, h * 0.437, 1.8, 0, TAU);
    c.fill();

    /* Water ring and a little glowing pearl. */
    c.strokeStyle = rgba(palette.cyan, 0.38);
    c.lineWidth = 2;
    c.beginPath();
    c.ellipse(w * 0.42, h * 0.82, w * 0.2, h * 0.035, 0, 0, TAU);
    c.stroke();

    var pearl = c.createRadialGradient(w * 0.87, h * 0.8, 0, w * 0.87, h * 0.8, 40);
    pearl.addColorStop(0, rgba(palette.peach2, 0.95));
    pearl.addColorStop(0.25, rgba(palette.gold, 0.95));
    pearl.addColorStop(1, rgba(palette.gold, 0));
    c.fillStyle = pearl;
    c.beginPath();
    c.arc(w * 0.87, h * 0.8, 40, 0, TAU);
    c.fill();

    c.restore();
  }

  function paintFallbackBirdPose(c, pose, palette) {
    var ink = palette.ink;
    var gold = palette.gold;
    var cream = palette.text;
    var bodyTeal = mixHex(palette.cyan, palette.bamboo, 0.62);
    var headTeal = mixHex(palette.cyan, cream, 0.14);
    var wingTeal = mixHex(palette.cyan, ink, 0.5);
    var wingGrey = mixHex(cream, ink, 0.48);
    var outline = rgba(ink, 0.62);

    function ell(x, y, rx, ry, fill, stroke, lw) {
      c.beginPath();
      c.ellipse(x, y, rx, ry, 0, 0, TAU);
      if (fill) {
        c.fillStyle = fill;
        c.fill();
      }
      if (stroke) {
        c.strokeStyle = stroke;
        c.lineWidth = lw || 1.3;
        c.stroke();
      }
    }

    function tri(a, b, d, fill, stroke, lw) {
      c.beginPath();
      c.moveTo(a[0], a[1]);
      c.lineTo(b[0], b[1]);
      c.lineTo(d[0], d[1]);
      c.closePath();
      if (fill) {
        c.fillStyle = fill;
        c.fill();
      }
      if (stroke) {
        c.strokeStyle = stroke;
        c.lineWidth = lw || 1.2;
        c.stroke();
      }
    }

    c.save();
    c.lineJoin = 'round';
    c.lineCap = 'round';

    if (pose === 1) {
      c.translate(88, 64);
      c.rotate(0.12);
      c.translate(-88, -64);
    } else if (pose === 2) {
      c.translate(88, 62);
      c.rotate(0.06);
      c.translate(-88, -62);
    } else if (pose === 3) {
      c.translate(90, 64);
      c.rotate(-0.1);
      c.translate(-90, -64);
    }

    /* Tail. */
    tri([118, 60], [158, 78], [148, 49], wingTeal, outline, 1.2);

    /* Raised wings for the hover pose. */
    if (pose === 4) {
      c.beginPath();
      c.moveTo(86, 58);
      c.quadraticCurveTo(87, 8, 122, -2);
      c.quadraticCurveTo(147, 22, 126, 64);
      c.closePath();
      c.fillStyle = wingTeal;
      c.fill();
      c.strokeStyle = outline;
      c.lineWidth = 1.2;
      c.stroke();

      c.beginPath();
      c.moveTo(96, 56);
      c.quadraticCurveTo(102, 17, 132, 9);
      c.quadraticCurveTo(147, 37, 122, 67);
      c.closePath();
      c.fillStyle = wingGrey;
      c.fill();
      c.stroke();

      c.strokeStyle = rgba(ink, 0.24);
      c.lineWidth = 0.8;
      for (var f = 0; f < 4; f += 1) {
        c.beginPath();
        c.moveTo(103 + f * 5, 49);
        c.lineTo(123 + f * 2, 13 + f * 5);
        c.stroke();
      }
    }

    /* Body and belly. */
    ell(90, 68, 42, 29, bodyTeal, outline, 1.4);
    ell(78, 77, 26, 19, gold, null);

    /* White throat patch. */
    c.save();
    c.translate(60, 58);
    c.rotate(-0.25);
    ell(0, 0, 15, 5.4, cream, null);
    c.restore();

    /* Head. */
    ell(50, 45, 21, 20, headTeal, outline, 1.4);
    c.fillStyle = rgba(cream, 0.72);
    c.fillRect(35, 31, 2.5, 2.5);
    c.fillRect(44, 27, 2.5, 2.5);
    c.fillRect(54, 29, 2.5, 2.5);

    /* Eye. */
    c.beginPath();
    c.arc(41, 43, 3.3, 0, TAU);
    c.fillStyle = ink;
    c.fill();
    c.beginPath();
    c.arc(40, 42, 1.15, 0, TAU);
    c.fillStyle = cream;
    c.fill();

    /* Beak. */
    var tips = {
      0: [2, 53],
      1: [16, 84],
      2: [38, 104],
      3: [4, 35],
      4: [2, 50]
    };
    var tip = tips[pose] || tips[0];
    tri([31, 42], tip, [35, 58], gold, outline, 1.1);

    /* Folded wing. */
    if (pose !== 4) {
      c.beginPath();
      c.moveTo(76, 56);
      c.quadraticCurveTo(105, 56, 125, 71);
      c.quadraticCurveTo(108, 86, 84, 79);
      c.closePath();
      c.fillStyle = wingTeal;
      c.fill();
      c.strokeStyle = outline;
      c.lineWidth = 1.2;
      c.stroke();
    }

    if (pose === 0) {
      c.strokeStyle = rgba(mixHex(palette.bambooLight, palette.cyan, 0.06), 0.92);
      c.lineWidth = 3;
      c.beginPath();
      c.moveTo(20, 107);
      c.quadraticCurveTo(82, 100, 153, 87);
      c.stroke();
      paintLeaf(c, 66, 103, 34, 5.5, -0.65, mixHex(palette.bambooLight, palette.cyan, 0.08), 0.9);
      paintLeaf(c, 116, 96, 32, 5, 0.55, mixHex(palette.bambooLight, palette.cyan, 0.08), 0.9);
      c.strokeStyle = gold;
      c.lineWidth = 1.5;
      c.beginPath();
      c.moveTo(82, 92);
      c.lineTo(84, 102);
      c.lineTo(78, 104);
      c.moveTo(100, 88);
      c.lineTo(101, 99);
      c.lineTo(96, 101);
      c.stroke();
    }

    if (pose === 2) {
      c.strokeStyle = rgba(palette.cyan, 0.8);
      c.lineWidth = 1.3;
      for (var r = 0; r < 3; r += 1) {
        c.beginPath();
        c.ellipse(66, 113, 34 + r * 13, 4 + r * 2, 0, 0, TAU);
        c.stroke();
      }
    }

    if (pose === 3) {
      /* Small golden fish held at the beak. */
      c.save();
      c.translate(13, 33);
      c.rotate(0.25);
      ell(0, 0, 13, 6.2, gold, outline, 1);
      tri([12, 0], [26, -8], [26, 8], gold, outline, 1);
      c.beginPath();
      c.arc(-6, -1.6, 1.2, 0, TAU);
      c.fillStyle = ink;
      c.fill();
      c.restore();
    }

    c.restore();
  }


  /* ========================================================================
     Interactive Kerk update (v2)
     ------------------------------------------------------------------------
     The original cinematic renderer above remains in the file for the legacy
     fallback art builders, but every live method below replaces the fixed
     timeline with a delta-time, pointer-driven state machine:

       IDLE_HOVER -> PRE_DIVE -> DIVE_TAP -> CATCH_RISE
                 \-> POINTER_FOLLOW -> PRE_DIVE / ORBIT_DRAG

     The order of prototypes matters: these assignments happen after the legacy
     definitions and before the public API is assembled.
     ======================================================================== */

  var K_DEG = Math.PI / 180;
  var K_SQRT = Math.sqrt;
  var K_RAD_18 = 18 * K_DEG;

  /* The body/head angles used when Kerk locks onto a water point and when it
     actually touches the surface. Angles are radians. */
  var K_PRE_DIVE = { yaw: Math.PI, pitch: 0.28, roll: 0, headYaw: 0, headPitch: 0.14, headRoll: 0, beakYaw: 0, beakPitch: 0.22, cameraYaw: 0, cameraPitch: 0, wingOpen: 0.06 };
  var K_DIVE = { yaw: Math.PI, pitch: 0.62, roll: 0, headYaw: 0, headPitch: 0.18, headRoll: 0, beakYaw: 0, beakPitch: 0.40, cameraYaw: 0, cameraPitch: 0, wingOpen: 0.02 };
  var K_HOVER = { yaw: Math.PI, wingOpen: 0.68, pitch: -0.35 };
  var K_CATCH = { yaw: Math.PI, pitch: 0, roll: 0, headYaw: 0, headPitch: 0, headRoll: 0, beakYaw: 0, beakPitch: 0.18, cameraYaw: 0, cameraPitch: 0 };
  var K_FALLBACK_UNITS = 12;

  /* Tiny pixel music-note sprites used only while Kerk is idle/singing. */
  var SONG_PATTERNS = {
    eighth: [
      '....###..',
      '.....##..',
      '....##...',
      '....##...',
      '....##...',
      '....##...',
      '....##...',
      '....##...',
      '..####...',
      '.#####...',
      '.#####...',
      '..###....'
    ],
    beamed: [
      '..#########...',
      '..##.....##...',
      '..##.....##...',
      '..##.....##...',
      '..##.....##...',
      '..##.....##...',
      '..##.....##...',
      '..##.....##...',
      '.####...####..',
      '.#####..#####.',
      '..###....###..',
      '..............'
    ],
    quarter: [
      '....##..',
      '....##..',
      '....##..',
      '....##..',
      '....##..',
      '....##..',
      '....##..',
      '....##..',
      '..####..',
      '.#####..',
      '.#####..',
      '..###...'
    ]
  };


  function kSpringStep(value, velocity, target, cfg, dt) {
    var k = cfg && Number(cfg.stiffness) > 0 ? Number(cfg.stiffness) : 40;
    var c = cfg && Number(cfg.damping) > 0 ? Number(cfg.damping) : 14;
    var steps = Math.max(1, Math.ceil(dt / 0.016));
    var h = dt / steps;
    var x = value;
    var v = velocity;
    for (var i = 0; i < steps; i += 1) {
      var a = k * (target - x) - c * v;
      v += a * h;
      x += v * h;
    }
    return [x, v];
  }

  function kSpringTo(obj, key, velKey, target, cfg, dt) {
    var r = kSpringStep(obj[key], obj[velKey], target, cfg, dt);
    obj[key] = r[0];
    obj[velKey] = r[1];
  }

  function kRotX(v, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: v.x, y: v.y * c - v.z * s, z: v.y * s + v.z * c };
  }
  function kRotY(v, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: v.x * c + v.z * s, y: v.y, z: -v.x * s + v.z * c };
  }
  function kRotZ(v, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: v.x * c - v.y * s, y: v.x * s + v.y * c, z: v.z };
  }
  function kEulerYXZ(v, xRot, yRot, zRot) {
    v = kRotZ(v, zRot);
    v = kRotX(v, xRot);
    v = kRotY(v, yRot);
    return v;
  }

  /* Pure-math mirror of the Three.js hierarchy. This gives the same root
     position as Kerk3D.solveRootForBeak, so the state machine can position
     both the WebGL bird and the 2.5D fallback before Three.js resolves. */
  function kBeakOffset(pose, scale) {
    var p = kEulerYXZ(
      { x: KERK_LOCAL.tip.x, y: KERK_LOCAL.tip.y, z: KERK_LOCAL.tip.z },
      pose.beakRoll || 0, pose.beakYaw || 0, pose.beakPitch || 0
    );
    p = { x: KERK_LOCAL.beak.x + p.x, y: KERK_LOCAL.beak.y + p.y, z: KERK_LOCAL.beak.z + p.z };
    p = kEulerYXZ(p, pose.headRoll || 0, pose.headYaw || 0, pose.headPitch || 0);
    p = { x: KERK_LOCAL.head.x + p.x, y: KERK_LOCAL.head.y + p.y, z: KERK_LOCAL.head.z + p.z };
    p = kEulerYXZ(p, pose.roll || 0, pose.yaw || 0, pose.pitch || 0);
    p = { x: p.x * scale, y: p.y * scale, z: p.z * scale };
    p = kEulerYXZ(p, pose.cameraPitch || 0, pose.cameraYaw || 0, 0);
    return p;
  }

  function kSolveRootForBeak(targetX, targetY, pose, scale) {
    var p = kBeakOffset(pose, scale);
    return { x: targetX - p.x, y: targetY + p.y, offsetX: p.x, offsetY: p.y };
  }

  function kClampWaterPoint(x, y, water, factor) {
    var lim = factor == null ? 0.86 : factor;
    var dx = (x - water.cx) / water.rx;
    var dy = (y - water.cy) / water.ry;
    var d = K_SQRT(dx * dx + dy * dy);
    if (!isFinite(d) || d < 0.0001) return { x: water.cx, y: water.cy };
    if (d > lim) {
      dx = dx / d * lim;
      dy = dy / d * lim;
    }
    return { x: water.cx + dx * water.rx, y: water.cy + dy * water.ry };
  }

  function kClampNumber(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  /* ------------------------------------------------------------------------
     Sizing / layout
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._makeLayout = function () {
    var w = this.width;
    var h = this.height;
    var narrow = this.narrow;
    var cfg = this.config.water || {};
    var wcfg = narrow ? cfg.narrow : cfg.desktop;
    if (!wcfg || typeof wcfg.cx !== 'number') {
      if (typeof cfg.cx === 'number') wcfg = cfg;
      else wcfg = narrow ? WATER.narrow : WATER.desktop;
    }
    var scene = this.art && this.art.scene;
    var water;
    var pondW;
    var pondH;
    var pondX;
    var pondY;
    if (scene) {
      var siw = scene.naturalWidth || scene.width || 16;
      var sih = scene.naturalHeight || scene.height || 9;
      var sc = this.config.sceneWater || SCENE_WATER;
      var sw = narrow ? sc.narrow : sc.desktop;
      if (!sw || typeof sw.cx !== 'number') sw = narrow ? SCENE_WATER.narrow : SCENE_WATER.desktop;
      var sScale = Math.max(w / siw, h / sih);
      var sdw = siw * sScale;
      var sdh = sih * sScale;
      var sdx = (w - sdw) * 0.5;
      var sdy = (h - sdh) * 0.5;
      water = {
        cx: sdx + sw.cx * sdw,
        cy: sdy + sw.cy * sdh,
        rx: sw.rx * sdw,
        ry: sw.ry * sdh,
        tapX: sdx + sw.tapX * sdw,
        tapY: sdy + sw.tapY * sdh
      };
      pondX = sdx;
      pondY = sdy;
      pondW = sdw;
      pondH = sdh;
    } else {
      water = {
        cx: wcfg.cx * w,
        cy: wcfg.cy * h,
        rx: wcfg.rx * w,
        ry: wcfg.ry * h,
        tapX: wcfg.tapX * w,
        tapY: wcfg.tapY * h
      };
      pondW = water.rx / POND_BASE_WATER.rx;
      pondH = water.ry / POND_BASE_WATER.ry;
      pondX = water.cx - POND_BASE_WATER.cx * pondW;
      pondY = water.cy - POND_BASE_WATER.cy * pondH;
    }
    /* Guarantee the default tap is inside the rendered ellipse. */
    var tap = kClampWaterPoint(water.tapX, water.tapY, water, 0.86);
    water.tapX = tap.x;
    water.tapY = tap.y;

    var unit = narrow
      ? Math.min(w * 0.0095, h * 0.0050)
      : Math.min(w * 0.0047, h * 0.0085);
    if (!isFinite(unit) || unit <= 0) unit = 4;

    var home = narrow
      ? { x: w * 0.52, y: h * 0.18 }
      : { x: w * 0.70, y: h * 0.27 };

    var birdWidth = unit * KERK_LOCAL.width;
    var fallbackCell = birdWidth / 0.891;

    return {
      narrow: narrow,
      water: water,
      pond: { x: water.cx, y: water.cy },
      pondRect: { x: pondX, y: pondY, w: pondW, h: pondH },
      home: home,
      birdScale: unit,
      birdWidth: birdWidth,
      fallbackCell: fallbackCell,
      preDiveLift: narrow ? h * 0.10 : h * 0.16,
      fishW: narrow ? w * 0.17 : w * 0.078,
      rippleW: narrow ? w * 0.58 : w * 0.70,
      bgFocus: narrow ? { x: 0.5, y: 0.4 } : { x: 0.5, y: 0.5 }
    };
  };

  KeryxHero.prototype._homePoint = function () {
    return this.layout ? this.layout.home : { x: 0, y: 0 };
  };

  KeryxHero.prototype._defaultTap = function () {
    var water = this.layout.water;
    return { x: water.tapX, y: water.tapY };
  };

  KeryxHero.prototype._resetMotionToHome = function () {
    var home = this._homePoint();
    var m = this.motion;
    m.position.x = home.x;
    m.position.y = home.y;
    m.position.vx = 0;
    m.position.vy = 0;
    var keys = ['body', 'head', 'beak', 'tail', 'camera', 'orbit'];
    for (var i = 0; i < keys.length; i += 1) {
      var o = m[keys[i]];
      if (!o) continue;
      var kk = Object.keys(o);
      for (var j = 0; j < kk.length; j += 1) o[kk[j]] = 0;
    }
    m.body.pitch = K_HOVER.pitch;
    m.body.yaw = K_HOVER.yaw;
    m.wing.open = K_HOVER.wingOpen;
    m.wing.vOpen = 0;
  };

  KeryxHero.prototype._initInteractive = function () {
    this.state = this.reduced ? 'REDUCED' : 'IDLE_HOVER';
    this.stateTime = 0;
    this.source = this.reduced ? 'reduced' : 'idle';
    this.preDiveSource = 'idle';
    this.idleTimer = 0;
    this.autoKick = 0;
    this.autoQueued = false;
    this.autoCycles = 0;
    this.pointerInside = false;
    this.pointerOverUI = false;
    this.pointerDown = null;
    this.dragging = false;
    this.drag = { startX: 0, startY: 0, startYaw: 0, startPitch: 0, yaw: 0, pitch: 0, targetYaw: 0, targetPitch: 0 };
    this.dive = null;
    this.rise = null;
    this.ripples = [];
    this.splash = [];
    this.fish = { active: false, mode: 'hidden', x: 0, y: 0, vx: 0, vy: 0, age: 0, alpha: 0, targetX: 0, targetY: 0, startX: 0, startY: 0, carry: 0, lastX: 0, lastY: 0 };
    this.fishTimer = 0;
    this.time = 0;
    if (this.song) {
      this.song.notes.length = 0;
      this.song.left = 0;
      this.song.nextNoteAt = 0;
      this.song.nextPhraseAt = 0;
    }
    this.ctaHover = false;
    this.currentTarget = this._defaultTap();
    this.lureTarget = null;
    this.lureRespawnAt = 0;
    this.lastTap = null;
    this.hintAlpha = 0;
    this.lastDblClickAt = (global.performance && global.performance.now) ? global.performance.now() : Date.now();

    this.pointer.x = 0;
    this.pointer.y = 0;
    this.pointer.targetX = 0;
    this.pointer.targetY = 0;
    this.pointer.vx = 0;
    this.pointer.vy = 0;
    this.pointer.lastRipple = 0;

    this._resetMotionToHome();
    this.el.removeAttribute('data-keryx-dragging');
    this.el.setAttribute('data-keryx-state', this.state);
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
    if (!this.reduced) this._startLure();
  };

  KeryxHero.prototype._startLure = function () {
    if (!this.layout || !this.layout.water) return;
    var target = this.lureTarget || this._defaultTap();
    if (!this._isWaterPoint(target.x, target.y)) target = this._defaultTap();
    var f = this.fish || (this.fish = { active: false });
    f.active = true;
    f.mode = 'lure';
    f.above = false;
    f.alpha = 0;
    f.age = 0;
    f.carry = 0;
    f.x = target.x;
    f.y = target.y;
    f.vx = 0;
    f.vy = 0;
    f.targetX = target.x;
    f.targetY = target.y;
    f.startX = target.x;
    f.startY = target.y;
    f.lastX = target.x;
    f.lastY = target.y;
    f.facing = 1;
  };

  KeryxHero.prototype._setLureTarget = function (target) {
    if (!target) return;
    this.lureTarget = { x: target.x, y: target.y };
    var f = this.fish;
    if (!f) return;
    if (f.active && (f.mode === 'lure' || f.mode === 'approach')) {
      f.targetX = target.x;
      f.targetY = target.y;
    }
  };

  KeryxHero.prototype._syncCanvasVisibility = function () {
    var active3D = !!(this.kerk3d && !this.reduced);
    var showBird = !!(this.ready && active3D);
    var fxNeeded = !!(this.ready && (!active3D || this._fxHasContent() || this._bloomActive()));
    if (this.birdCanvas) {
      var bd = showBird ? 'block' : 'none';
      if (this.birdCanvas.style.display !== bd) this.birdCanvas.style.display = bd;
    }
    if (this.fxCanvas) {
      var fd = fxNeeded ? 'block' : 'none';
      if (this.fxCanvas.style.display !== fd) this.fxCanvas.style.display = fd;
    }
    this.birdVisible = showBird;
    this.fxVisible = fxNeeded;
    this.el.setAttribute('data-keryx-renderer', active3D ? 'webgl' : 'canvas2d');
    var state3d = 'pending';
    if (this.config.use3D === false) state3d = 'disabled';
    else if (this.threeLoaded) state3d = 'ready';
    else if (this.threeFailed) state3d = 'failed';
    else if (this.threeLoading) state3d = 'loading';
    this.el.setAttribute('data-keryx-3d', state3d);
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
  };

  KeryxHero.prototype._resize = function (force) {
    var rect = this.el.getBoundingClientRect();
    var newW = Math.max(1, Math.round(rect.width));
    var newH = Math.max(1, Math.round(rect.height));
    var newNarrow = this.mobileMq ? this.mobileMq.matches : false;
    if (!force && newW === this.width && newH === this.height && newNarrow === this.narrow) return;

    var oldW = this.width;
    var oldH = this.height;
    var oldNarrow = this.narrow;
    var oldReady = this.ready;

    this.width = newW;
    this.height = newH;
    this.narrow = newNarrow;
    this.dpr = Math.min(global.devicePixelRatio || 1, newNarrow ? this.config.mobileMaxDpr : this.config.maxDpr);

    if (this.canvas) {
      this.canvas.width = Math.max(1, Math.round(newW * this.dpr));
      this.canvas.height = Math.max(1, Math.round(newH * this.dpr));
    }
    if (this.fxCanvas) {
      this.fxCanvas.width = Math.max(1, Math.round(newW * this.dpr));
      this.fxCanvas.height = Math.max(1, Math.round(newH * this.dpr));
    }
    if (this.birdCanvas) {
      var birdDpr = this._birdDpr();
      this.birdCanvas.width = Math.max(1, Math.round(newW * birdDpr));
      this.birdCanvas.height = Math.max(1, Math.round(newH * birdDpr));
    }
    if (this.waterCanvas) {
      this.waterCanvas.width = Math.max(1, Math.round(newW * this.dpr));
      this.waterCanvas.height = Math.max(1, Math.round(newH * this.dpr));
    }

    this.layout = this._makeLayout();
    this.birdScale = this.layout.birdScale;

    if (oldReady && oldW && oldH) {
      if (oldNarrow !== newNarrow) {
        this._initAmbient();
      } else {
        this._reflowAmbient(oldW, oldH);
      }
    }

    if (this.kerk3d) {
      try { this.kerk3d.resize(newW, newH, this._birdDpr()); } catch (e) {}
    }

    if (this.ctx) this.ctx.imageSmoothingEnabled = true;

    if (this.ready) {
      if (oldReady) this._initInteractive();
      this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');
      this._syncCanvasVisibility();
      if (!this._shouldAdvance()) this._draw();
      this._updateControls();
    } else {
      this._resetMotionToHome();
    }
  };

  /* ------------------------------------------------------------------------
     Asset loading
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._loadAssets = function () {
    var self = this;
    var assets = this.config.assets || {};
    var base = this.config.assetBase || '';
    var keys = ['sceneBackdrop', 'sceneWaterMask', 'bambooBg', 'peachForeground', 'pondBase', 'waterMask', 'rippleSprite', 'waterRipples', 'petalSprite', 'kingfisherSpriteSheet', 'kerkFallback', 'codeFish', 'kMark'];

    var jobs = keys.map(function (key) {
      var descriptor = assets[key];
      self.loadedDescriptors[key] = descriptor;
      var src = resolveSrc(descriptor, base);
      if (!src) {
        self.loaded[key] = null;
        return Promise.resolve(null);
      }
      return loadImage(src, 2200).then(function (img) {
        self.loaded[key] = img || null;
        return img;
      }).catch(function () {
        self.loaded[key] = null;
        return null;
      });
    });

    this._startThree();

    this.assetPromise = Promise.all(jobs).then(function () {
      self.assetsLoaded = true;
      try {
        self._begin();
      } catch (error) {
        self._fail(error);
      }
    }).catch(function (error) {
      self.assetsLoaded = true;
      try {
        self._begin();
      } catch (err) {
        self._fail(err || error);
      }
    });
  };

  KeryxHero.prototype._prepareArt = function () {
    var art = {
      scene: this.loaded.sceneBackdrop || null,
      sceneWaterMask: this.loaded.sceneWaterMask || null,
      bamboo: this.loaded.bambooBg || null,
      peach: this.loaded.peachForeground || null,
      pond: this.loaded.pondBase || null,
      waterMask: this.loaded.waterMask || null,
      fish: this.loaded.codeFish || null,
      seal: this.loaded.kMark || null,
      ripple: parseSheet(this.loaded.rippleSprite, this.loadedDescriptors.rippleSprite),
      rippleLegacy: parseSheet(this.loaded.waterRipples, this.loadedDescriptors.waterRipples),
      petal: parseSheet(this.loaded.petalSprite, this.loadedDescriptors.petalSprite),
      bird: parseSheet(this.loaded.kingfisherSpriteSheet, this.loadedDescriptors.kingfisherSpriteSheet),
      kerk: parseSheet(this.loaded.kerkFallback, this.loadedDescriptors.kerkFallback)
    };

    if (!art.ripple || art.ripple.frames < 4) art.ripple = null;
    if (!art.kerk || art.kerk.frames < 4) art.kerk = null;
    if (!art.bird || art.bird.frames < 5) art.bird = this._buildFallbackBird();
    if (!art.petal) art.petal = this._buildFallbackPetals();

    this.art = art;
    this.sceneMaskSample = null;
    if (art.scene && art.sceneWaterMask) {
      try {
        var maskSampleW = 320;
        var maskSampleH = 180;
        var maskCanvas = createCanvas(maskSampleW, maskSampleH);
        var maskCtx = maskCanvas.getContext('2d');
        maskCtx.drawImage(art.sceneWaterMask, 0, 0, maskSampleW, maskSampleH);
        this.sceneMaskSample = {
          w: maskSampleW,
          h: maskSampleH,
          data: maskCtx.getImageData(0, 0, maskSampleW, maskSampleH).data
        };
      } catch (error) {
        this.sceneMaskSample = null;
      }
    }
    if (!art.bamboo) this.fallbackBg = this._buildFallbackBackground();
    if (!art.peach) this.fallbackPeach = this._buildFallbackPeach();
    if (!art.fish) this.fallbackFish = this._buildFallbackFish();
    if (!art.pond) this.fallbackPond = this._buildFallbackPond();
    this.tokenSprite = this._buildTokenSprite();
    this.reflectionSprite = this._buildReflectionSprite();
  };

  KeryxHero.prototype._begin = function () {
    if (this.begun) return;
    this.begun = true;
    if (!this.ctx) {
      this.el.setAttribute('data-keryx-canvas', 'false');
      this._setRevealed(true);
      this._updateControls();
      return;
    }

    this._prepareArt();
    this._resize(true);
    this._initAmbient();
    this._initInteractive();
    this.ready = true;
    this.el.setAttribute('data-keryx-ready', 'true');
    this.el.setAttribute('data-keryx-state', this.state);
    this._setRevealed(true);
    this._syncCanvasVisibility();

    if (this.reduced) {
      this.playing = false;
      this.previewOnly = false;
      this.finished = false;
      this.userPaused = false;
      this.state = 'REDUCED';
      this.source = 'reduced';
      this.el.setAttribute('data-keryx-state', this.state);
      this._updateControls();
      this._syncCanvasVisibility();
      this._draw();
      return;
    }

    if (this.config.autoplay === false) {
      this.playing = false;
      this.previewOnly = true;
      this.finished = false;
      this.userPaused = false;
      this.autoEnabled = false;
      this._updateControls();
      this._syncCanvasVisibility();
      this._draw();
      return;
    }

    this.playing = true;
    this.previewOnly = false;
    this.finished = false;
    this.userPaused = false;
    this.autoEnabled = true;
    this._updateControls();
    this._syncCanvasVisibility();
    this._draw();
    this._schedule();
  };

  KeryxHero.prototype._restart = function (reveal) {
    if (!this.ready || this.reduced) return;
    this._cancelLoop();
    this.previewOnly = false;
    this.finished = false;
    this.userPaused = false;
    this.playing = true;
    this.autoEnabled = true;
    this._initInteractive();
    this.autoKick = 0.35;
    this.el.setAttribute('data-keryx-motion', 'auto');
    this._setRevealed(true);
    this._updateControls();
    this._syncCanvasVisibility();
    this._draw();
    this._schedule();
  };

  KeryxHero.prototype._onReducedChange = function () {
    var matches = (this.reducedMq ? this.reducedMq.matches : false) || this.config.reducedMotion === 'static';
    if (matches === this.reduced) return;
    this.reduced = matches;
    this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');
    if (!this.ready) return;

    if (this.reduced) {
      this._cancelLoop();
      this.playing = false;
      this.previewOnly = false;
      this.finished = false;
      this.userPaused = false;
      this._initInteractive();
      this.state = 'REDUCED';
      this.source = 'reduced';
      this.el.setAttribute('data-keryx-state', this.state);
      this.ripples = [];
      this.splash = [];
      this.fish = { active: false, mode: 'hidden', x: 0, y: 0, vx: 0, vy: 0, age: 0, alpha: 0, targetX: 0, targetY: 0, startX: 0, startY: 0, carry: 0 };
      this._setRevealed(true);
      this._updateControls();
      this._syncCanvasVisibility();
      this._draw();
    } else {
      if (!this.threeLoaded && !this.threeFailed) this._startThree();
      if (this.config.autoplay === false) {
        this.previewOnly = true;
        this.playing = false;
        this._initInteractive();
        this._updateControls();
        this._syncCanvasVisibility();
        this._draw();
      } else {
        this._restart(true);
      }
    }
  };

  /* ------------------------------------------------------------------------
     Three.js optional path
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._webglAvailable = function () {
    try {
      var c = doc.createElement('canvas');
      var gl = c.getContext('webgl2') || c.getContext('webgl') || c.getContext('experimental-webgl');
      return !!gl;
    } catch (e) {
      return false;
    }
  };

  KeryxHero.prototype._birdDpr = function () {
    var cap = this.narrow ? this.config.mobileMax3DDpr : this.config.max3DDpr;
    var sceneCap = this.narrow ? this.config.mobileMaxDpr : this.config.maxDpr;
    return Math.min(global.devicePixelRatio || 1, cap, sceneCap);
  };

  KeryxHero.prototype._startThree = function () {
    var self = this;
    if (this.threeLoaded || this.threeLoading || this.threeFailed) return;
    if (this.threePromise) return;
    if (this.reduced) return;
    if (this.config.use3D === false) {
      this.el.setAttribute('data-keryx-3d', 'disabled');
      return;
    }
    if (!this.birdCanvas || !global.KeryxKerk3D || typeof global.KeryxKerk3D.create !== 'function') {
      this.threeFailed = true;
      this.el.setAttribute('data-keryx-3d', 'failed');
      return;
    }
    if (!this._webglAvailable()) {
      this.threeFailed = true;
      this.el.setAttribute('data-keryx-3d', 'failed');
      return;
    }

    var urls = this.config.threeUrls;
    if (typeof urls === 'string') urls = [urls];
    if (!urls || !urls.length) {
      this.threeFailed = true;
      this.el.setAttribute('data-keryx-3d', 'failed');
      return;
    }

    this.threeLoading = true;
    this.el.setAttribute('data-keryx-3d', 'loading');
    this._syncCanvasVisibility();

    function loadAt(index) {
      if (index >= urls.length) return Promise.reject(new Error('No Three.js source succeeded'));
      return import(urls[index]).catch(function () {
        return loadAt(index + 1);
      });
    }

    this.threePromise = loadAt(0).then(function (THREE) {
      self.threeLoading = false;
      self.threeLoaded = true;
      try {
        self._install3D(THREE);
      } catch (error) {
        self.threeLoaded = false;
        self.threeFailed = true;
        self.kerk3d = null;
        self._syncCanvasVisibility();
        if (self.ready) self._draw();
      }
    }).catch(function () {
      self.threeLoading = false;
      self.threeFailed = true;
      self._syncCanvasVisibility();
      if (self.ready) self._draw();
    });
  };

  KeryxHero.prototype._install3D = function (THREE) {
    if (!global.KeryxKerk3D || !this.birdCanvas) throw new Error('Kerk3D is not available');
    this.kerk3d = global.KeryxKerk3D.create(THREE, this.birdCanvas, {
      width: this.width,
      height: this.height,
      dpr: this._birdDpr(),
      palette: this.palette,
      preserveDrawingBuffer: !!(this.config.bloom !== false && !this.reduced && !this._isLowPower()),
      lowPower: this._isLowPower()
    });
    this.use3D = true;
    this.el.setAttribute('data-keryx-3d', 'ready');
    this._syncCanvasVisibility();
    if (this.ready) this._draw();
  };

  /* ------------------------------------------------------------------------
     Input
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._eventPoint = function (event) {
    if (!event || typeof event.clientX !== 'number') return null;
    var rect = this.el.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };

  KeryxHero.prototype._pointerIsOnUI = function (event) {
    var t = event && event.target;
    return !!(t && t.closest && t.closest('.keryx-hero__content, .keryx-hero__controls'));
  };

  KeryxHero.prototype._pointerIsInteractive = function (event) {
    var t = event && event.target;
    return !!(t && t.closest && t.closest('a, button, input, select, textarea, [role="button"]'));
  };

  /* The new full-scene pond uses a soft water mask instead of a single
     ellipse. Sample the mask in scene-image space so pointer/catch targets
     can reach the whole pond while staying on water, never on the stone bank. */
  KeryxHero.prototype._maskAlphaAt = function (x, y) {
    var sample = this.sceneMaskSample;
    if (!sample || !this.layout) return 0;
    var rect = this.layout.pondRect;
    if (!rect || !rect.w || !rect.h) return 0;
    var u = (x - rect.x) / rect.w;
    var v = (y - rect.y) / rect.h;
    if (u < 0 || u > 1 || v < 0 || v > 1) return 0;
    var ix = Math.min(sample.w - 1, Math.max(0, Math.floor(u * sample.w)));
    var iy = Math.min(sample.h - 1, Math.max(0, Math.floor(v * sample.h)));
    return sample.data[(iy * sample.w + ix) * 4 + 3];
  };

  KeryxHero.prototype._isWaterPoint = function (x, y) {
    if (!this.layout || !this.layout.water) return false;
    if (this.art && this.art.scene && this.art.sceneWaterMask) {
      return this._maskAlphaAt(x, y) > 48;
    }
    return pointInEllipse(x, y, this.layout.water.cx, this.layout.water.cy,
      this.layout.water.rx, this.layout.water.ry);
  };

  KeryxHero.prototype._pointerWaterTarget = function (x, y, near) {
    if (!this.layout || !this.layout.water) return null;
    if (this.art && this.art.scene && this.art.sceneWaterMask) {
      if (!this._isWaterPoint(x, y)) return null;
      return { x: x, y: y };
    }
    var water = this.layout.water;
    var factor = near ? 1.16 : 1.0;
    var dx = (x - water.cx) / (water.rx * factor);
    var dy = (y - water.cy) / (water.ry * factor);
    if (dx * dx + dy * dy > 1) return null;
    return kClampWaterPoint(x, y, water, 0.86);
  };

  KeryxHero.prototype._setPointerFromPoint = function (pt) {
    if (!pt || !this.width || !this.height) return;
    this.pointer.targetX = clamp((pt.x / this.width) * 2 - 1, -1, 1);
    this.pointer.targetY = clamp((pt.y / this.height) * 2 - 1, -1, 1);
  };

  KeryxHero.prototype._setState = function (name, source) {
    this.state = name;
    this.stateTime = 0;
    if (source !== undefined) this.source = source;
    this.el.setAttribute('data-keryx-state', name);
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
  };

  KeryxHero.prototype._interruptAuto = function (target) {
    if (!(this.source === 'auto' && (this.state === 'PRE_DIVE' || this.state === 'DIVE_TAP' || this.state === 'CATCH_RISE'))) return false;
    this.dive = null;
    this.rise = null;
    if (target) {
      this.currentTarget = target;
      this._setState('PRE_DIVE', 'pointer');
      this.preDiveSource = 'hover';
      this._ensureFish(target);
    } else {
      this.currentTarget = null;
      this._setState('POINTER_FOLLOW', 'pointer');
    }
    return true;
  };

  KeryxHero.prototype._startOrbitDrag = function (event, pt) {
    if (!this.pointerDown || !this.config.drag || this.pointerDown.onUI) return;
    this.dragging = true;
    this.dive = null;
    this.rise = null;
    this.currentTarget = null;
    this._setState('ORBIT_DRAG', 'drag');
    this.drag.startX = this.pointerDown.x;
    this.drag.startY = this.pointerDown.y;
    this.drag.targetYaw = 0;
    this.drag.targetPitch = 0;
    this.pointerDown.moved = true;
    this.autoKick = 0;
    this.el.setAttribute('data-keryx-dragging', 'true');
    if (global.getSelection) {
      try { global.getSelection().removeAllRanges(); } catch (e) {}
    }
    if (this.pointerDown.pointerType !== 'touch') {
      try { this.el.setPointerCapture(event.pointerId); } catch (e) {}
    }
    this._updateDragTargets(pt);
  };

  KeryxHero.prototype._updateDragTargets = function (pt) {
    if (!this.dragging || !pt) return;
    var look = this.config.look;
    var dx = pt.x - this.drag.startX;
    var dy = pt.y - this.drag.startY;
    var yaw = clamp(dx / (this.width * 0.28), -1, 1) * look.dragYaw * K_DEG;
    var pitch = clamp(dy / (this.height * 0.28), -1, 1) * look.dragPitch * K_DEG;
    this.drag.targetYaw = yaw;
    this.drag.targetPitch = pitch;
    this.drag.yaw = yaw;
    this.drag.pitch = pitch;
  };

  KeryxHero.prototype._onPointerDown = function (event) {
    if (!this.ready || this.reduced) return;
    var pt = this._eventPoint(event);
    if (!pt) return;
    this.pointerInside = true;
    this.pointerOverUI = this._pointerIsOnUI(event);
    this._setPointerFromPoint(pt);
    if (!this._canInteract()) return;
    this.idleTimer = 0;
    this.autoKick = 0;

    if (event.pointerType === 'mouse' && event.button !== 0) return;
    if (this._pointerIsOnUI(event) || this._pointerIsInteractive(event)) return;
    if (this.dragging) return;

    this.pointerDown = {
      id: event.pointerId,
      x: pt.x,
      y: pt.y,
      time: (global.performance && global.performance.now) ? global.performance.now() : Date.now(),
      pointerType: event.pointerType || 'mouse',
      moved: false,
      onUI: false,
      target: event.target
    };
  };

  KeryxHero.prototype._onPointerMove = function (event) {
    if (!this.ready || this.reduced) return;
    var pt = this._eventPoint(event);
    if (!pt) return;
    this.pointerInside = true;
    this.pointerOverUI = this._pointerIsOnUI(event);
    this._setPointerFromPoint(pt);

    if (this.pointerDown) {
      this.idleTimer = 0;
      this.autoKick = 0;
      var dist = K_SQRT(Math.pow(pt.x - this.pointerDown.x, 2) + Math.pow(pt.y - this.pointerDown.y, 2));
      var threshold = this.pointerDown.pointerType === 'touch' ? 9 : 4;
      if (!this.dragging && dist > threshold && this.config.drag && !this.pointerDown.onUI) {
        this._startOrbitDrag(event, pt);
      }
      if (this.dragging) {
        this._updateDragTargets(pt);
      } else if (!this.pointerOverUI && this.state === 'IDLE_HOVER' && this._canInteract()) {
        var dragFishTarget = this._pointerWaterTarget(pt.x, pt.y, true);
        if (dragFishTarget) this._setLureTarget(dragFishTarget);
      }
      return;
    }

    if (!this._canInteract()) return;
    this.idleTimer = 0;
    this.autoKick = 0;

    /* Mouse movement is deliberately the lure only. The kingfisher stays on
       its perch until a double-click on the pond. */
    if (this.pointerOverUI || this.state !== 'IDLE_HOVER') return;
    var target = this._pointerWaterTarget(pt.x, pt.y, true);
    if (target) this._setLureTarget(target);
  };

  KeryxHero.prototype._onPointerUp = function (event) {
    if (!this.ready || this.reduced) return;
    var pt = this._eventPoint(event);
    var down = this.pointerDown;
    if (!down) {
      if (this.dragging) {
        this.dragging = false;
        this.el.removeAttribute('data-keryx-dragging');
        this._setState('POINTER_FOLLOW', 'pointer');
      }
      return;
    }
    if (event && down.id !== event.pointerId) return;

    if (this.dragging) {
      this.dragging = false;
      this.el.removeAttribute('data-keryx-dragging');
      try { if (event && this.el.hasPointerCapture && this.el.hasPointerCapture(event.pointerId)) this.el.releasePointerCapture(event.pointerId); } catch (e) {}
      this.pointerDown = null;
      this.idleTimer = 0;
      this.autoKick = 0;
      this.currentTarget = null;
      this._setState('POINTER_FOLLOW', 'pointer');
      return;
    }

    var dist = pt ? K_SQRT(Math.pow(pt.x - down.x, 2) + Math.pow(pt.y - down.y, 2)) : 999;
    var threshold = down.pointerType === 'touch' ? 12 : 8;
    var elapsed = ((global.performance && global.performance.now) ? global.performance.now() : Date.now()) - down.time;
    this.pointerDown = null;
    this.idleTimer = 0;
    this.autoKick = 0;

    if (!pt || dist > threshold || elapsed > 900 || !this._canInteract()) return;
    if (this._pointerIsOnUI(event)) return;
    if (down.pointerType !== 'touch') return;
    var now = (global.performance && global.performance.now) ? global.performance.now() : Date.now();
    var last = this.lastTap;
    if (last && now - last.time <= 380 && Math.abs(pt.x - last.x) + Math.abs(pt.y - last.y) <= 34) {
      this.lastTap = null;
      this.lastDblClickAt = now;
      var target = this._pointerWaterTarget(pt.x, pt.y, false);
      if (target) this._requestUserTap(target);
    } else {
      this.lastTap = { time: now, x: pt.x, y: pt.y };
    }
  };

  KeryxHero.prototype._onPointerCancel = function () {
    if (this.dragging) {
      this.dragging = false;
      this.el.removeAttribute('data-keryx-dragging');
    }
    this.pointerDown = null;
    this.idleTimer = 0;
    this.autoKick = 0;
    if (this.state === 'ORBIT_DRAG') this._setState('POINTER_FOLLOW', 'pointer');
  };

  KeryxHero.prototype._onPointerLeave = function () {
    if (!this.ready || this.reduced) return;
    if (this.dragging) return;
    this.pointerInside = false;
    this.pointerOverUI = false;
    this.lastTap = null;
    this.pointer.targetX = 0;
    this.pointer.targetY = 0;
  };

  KeryxHero.prototype._onPointerEnter = function (event) {
    if (!this.ready || this.reduced) return;
    this.pointerInside = true;
    this.pointerOverUI = this._pointerIsOnUI(event);
  };

  KeryxHero.prototype._bindEvents = function () {
    var self = this;
    function listen(target, type, handler, options) {
      target.addEventListener(type, handler, options);
      self._bound.push([target, type, handler, options]);
    }
    listen(global, 'resize', this._onResize, { passive: true });
    listen(doc, 'visibilitychange', this._onVisibility, { passive: true });

    if (typeof global.ResizeObserver === 'function') {
      this.resizeObserver = new global.ResizeObserver(this._onResize);
      this.resizeObserver.observe(this.el);
    }
    if (typeof global.IntersectionObserver === 'function') {
      this.intersectionObserver = new global.IntersectionObserver(function (entries) {
        var entry = entries[entries.length - 1];
        self.inView = !!entry.isIntersecting;
        if (!self.inView) self._cancelLoop();
        else self._wake();
      }, { threshold: 0.04 });
      this.intersectionObserver.observe(this.el);
    }
    if (this.mobileMq) {
      if (this.mobileMq.addEventListener) this.mobileMq.addEventListener('change', this._onMobileChange);
      else if (this.mobileMq.addListener) this.mobileMq.addListener(this._onMobileChange);
    }
    if (this.reducedMq) {
      if (this.reducedMq.addEventListener) this.reducedMq.addEventListener('change', this._onReducedChange);
      else if (this.reducedMq.addListener) this.reducedMq.addListener(this._onReducedChange);
    }

    if (this.pauseButton) {
      listen(this.pauseButton, 'click', function () { self._onPauseClick(); });
    }
    if (this.replayButton) {
      listen(this.replayButton, 'click', function () { self._onReplayClick(); });
    }
    listen(this.el, 'pointermove', function (e) { self._onPointerMove(e); }, { passive: true });
    listen(this.el, 'pointerdown', function (e) { self._onPointerDown(e); }, { passive: true });
    listen(this.el, 'mousedown', function (e) {
      if (self.pointerDown && e.cancelable) e.preventDefault();
    });
    listen(this.el, 'pointerup', function (e) { self._onPointerUp(e); }, { passive: true });
    listen(this.el, 'dblclick', function (e) { self._onDoubleClick(e); });
    listen(this.el, 'pointercancel', function () { self._onPointerCancel(); }, { passive: true });
    listen(this.el, 'pointerleave', function (e) { self._onPointerLeave(e); }, { passive: true });
    listen(this.el, 'pointerenter', function (e) { self._onPointerEnter(e); }, { passive: true });
    listen(global, 'pointerup', function (e) {
      if (self.pointerDown) self._onPointerUp(e);
    }, { passive: true });
    listen(global, 'pointercancel', function () {
      if (self.pointerDown || self.dragging) self._onPointerCancel();
    }, { passive: true });
  };



  /* ------------------------------------------------------------------------
     State transitions and animation
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._onDoubleClick = function (event) {
    if (!this.ready || this.reduced) return;
    var now = (global.performance && global.performance.now) ? global.performance.now() : Date.now();
    this.lastDblClickAt = now;
    this.lastTap = null;
    var pt = this._eventPoint(event);
    if (!pt) return;
    if (this.state !== 'IDLE_HOVER' && this.state !== 'POINTER_FOLLOW') return;
    if (this._pointerIsOnUI(event) || this._pointerIsInteractive(event)) return;
    if (!this._canInteract()) return;
    var target = this._pointerWaterTarget(pt.x, pt.y, false);
    if (!target) return;
    if (event.cancelable) event.preventDefault();
    this._requestUserTap(target);
  };

  KeryxHero.prototype._startAutoDive = function () {
    if (!this.config.autoDive) return false;
    if (!this.autoEnabled) return false;
    if (!this.config.loop && this.autoCycles >= 1) return false;
    if (this.pointerDown || this.dragging) return false;
    this.autoCycles += 1;
    this.autoKick = 0;
    this.currentTarget = this._defaultTap();
    this.preDiveSource = 'auto';
    this._ensureFish(this.currentTarget);
    this._setState('PRE_DIVE', 'auto');
    this.preDiveSource = 'auto';
    return true;
  };

  KeryxHero.prototype._requestUserTap = function (target) {
    if (!target || !this._canInteract()) return false;
    if (this.state === 'DIVE_TAP' || this.state === 'CATCH_RISE') {
      if (this.source === 'user') return false;
    }
    if (this.source === 'auto') this._interruptAuto(target);
    if (this.dragging) return false;
    this.dive = null;
    this.rise = null;
    this.currentTarget = target;
    this.idleTimer = 0;
    this.autoKick = 0;
    this._ensureFish(target);
    this._setState('PRE_DIVE', 'user');
    this.preDiveSource = 'click';
    return true;
  };

  KeryxHero.prototype._snapshotAngles = function () {
    var m = this.motion;
    return {
      bodyYaw: m.body.yaw, bodyPitch: m.body.pitch, bodyRoll: m.body.roll,
      headYaw: m.head.yaw, headPitch: m.head.pitch, headRoll: m.head.roll,
      beakYaw: m.beak.yaw, beakPitch: m.beak.pitch, beakRoll: m.beak.roll,
      tailYaw: m.tail.yaw, tailPitch: m.tail.pitch, tailRoll: m.tail.roll,
      wingOpen: m.wing.open,
      cameraYaw: m.camera.yaw, cameraPitch: m.camera.pitch
    };
  };

  KeryxHero.prototype._diveAngles = function () {
    return {
      bodyYaw: K_DIVE.yaw, bodyPitch: K_DIVE.pitch, bodyRoll: K_DIVE.roll,
      headYaw: K_DIVE.headYaw, headPitch: K_DIVE.headPitch, headRoll: K_DIVE.headRoll,
      beakYaw: K_DIVE.beakYaw, beakPitch: K_DIVE.beakPitch, beakRoll: K_DIVE.beakRoll,
      tailYaw: 0, tailPitch: 0.04, tailRoll: 0,
      wingOpen: K_DIVE.wingOpen,
      cameraYaw: 0, cameraPitch: 0
    };
  };

  KeryxHero.prototype._enterDive = function () {
    var timing = this.config.timing;
    var target = this.currentTarget || this._defaultTap();
    var scale = this.layout.birdScale;
    var finalPose = {
      yaw: K_DIVE.yaw, pitch: K_DIVE.pitch, roll: K_DIVE.roll,
      headYaw: K_DIVE.headYaw, headPitch: K_DIVE.headPitch, headRoll: K_DIVE.headRoll,
      beakYaw: K_DIVE.beakYaw, beakPitch: K_DIVE.beakPitch, beakRoll: K_DIVE.beakRoll,
      cameraYaw: 0, cameraPitch: 0
    };
    var finalRoot = kSolveRootForBeak(target.x, target.y, finalPose, scale);
    var m = this.motion;
    var from = { x: m.position.x, y: m.position.y };
    var dx = finalRoot.x - from.x;
    var dy = finalRoot.y - from.y;
    this.dive = {
      from: from,
      to: finalRoot,
      c1: { x: from.x + dx * 0.34, y: from.y + dy * 0.16 },
      c2: { x: from.x + dx * 0.76, y: from.y + dy * 0.70 },
      fromAngles: this._snapshotAngles(),
      toAngles: this._diveAngles(),
      duration: timing.dive,
      hold: timing.impactHold,
      target: { x: target.x, y: target.y },
      impacted: false,
      source: this.source
    };
    m.position.vx = 0;
    m.position.vy = 0;
    m.orbit.yaw = 0;
    m.orbit.pitch = 0;
    m.orbit.vYaw = 0;
    m.orbit.vPitch = 0;
    this._setState('DIVE_TAP', this.source);
    this.preDiveSource = '';
    this.idleTimer = 0;
  };

  KeryxHero.prototype._applyDiveAngles = function (from, to, e) {
    var m = this.motion;
    var pairs = [
      ['body', 'yaw', 'bodyYaw'], ['body', 'pitch', 'bodyPitch'], ['body', 'roll', 'bodyRoll'],
      ['head', 'yaw', 'headYaw'], ['head', 'pitch', 'headPitch'], ['head', 'roll', 'headRoll'],
      ['beak', 'yaw', 'beakYaw'], ['beak', 'pitch', 'beakPitch'], ['beak', 'roll', 'beakRoll'],
      ['tail', 'yaw', 'tailYaw'], ['tail', 'pitch', 'tailPitch'], ['tail', 'roll', 'tailRoll']
    ];
    for (var i = 0; i < pairs.length; i += 1) {
      var p = pairs[i];
      var o = m[p[0]];
      o[p[1]] = lerp(from[p[2]], to[p[2]], e);
    }
    m.wing.open = lerp(from.wingOpen, to.wingOpen, e);
    m.camera.yaw = lerp(from.cameraYaw, to.cameraYaw, e);
    m.camera.pitch = lerp(from.cameraPitch, to.cameraPitch, e);
    for (var n = 0; n < pairs.length; n += 1) {
      var oo = m[pairs[n][0]];
      oo['v' + pairs[n][1].charAt(0).toUpperCase() + pairs[n][1].slice(1)] = 0;
    }
    m.wing.vOpen = 0;
    m.camera.vYaw = 0;
    m.camera.vPitch = 0;
  };

  KeryxHero.prototype._enterCatchRise = function () {
    var timing = this.config.timing;
    var m = this.motion;
    var home = this._homePoint();
    var from = { x: m.position.x, y: m.position.y };
    var dx = home.x - from.x;
    var dy = home.y - from.y;
    this.rise = {
      from: from,
      to: { x: home.x, y: home.y },
      c1: { x: from.x + dx * 0.18, y: from.y - this.height * 0.075 },
      c2: { x: from.x + dx * 0.72, y: home.y - this.height * 0.018 },
      duration: timing.rise,
      source: this.source
    };
    this.dive = null;
    m.position.vx = 0;
    m.position.vy = 0;
    this.el.setAttribute('data-keryx-state', 'CATCH_RISE');
    this.state = 'CATCH_RISE';
    this.stateTime = 0;
    this.preDiveSource = '';
    this.idleTimer = 0;
  };

  KeryxHero.prototype._finishRise = function () {
    var m = this.motion;
    var home = this._homePoint();
    var source = this.source;
    m.position.x = home.x;
    m.position.y = home.y;
    m.position.vx = 0;
    m.position.vy = 0;
    this.rise = null;
    this.dive = null;
    this.idleTimer = 0;
    this.autoKick = 0;
    if (source === 'auto') {
      if (this.config.loop === false) this.autoEnabled = false;
      this.pointer.targetX = 0;
      this.pointer.targetY = 0;
      this.currentTarget = this._defaultTap();
      this.source = 'idle';
      this.state = 'IDLE_HOVER';
      this.stateTime = 0;
    } else {
      this.source = 'idle';
      this.state = 'IDLE_HOVER';
      this.stateTime = 0;
      this.currentTarget = null;
      this.lureRespawnAt = this.time + 0.85;
    }
    this.preDiveSource = '';
    this.el.setAttribute('data-keryx-state', this.state);
  };

  KeryxHero.prototype._advanceState = function (dt) {
    var timing = this.config.timing;
    if (this.state === 'PRE_DIVE') {
      if (this.source === 'auto' || this.preDiveSource === 'click') {
        var lead = this.source === 'auto' ? timing.preDiveLead : Math.min(0.16, timing.preDiveLead);
        if (this.stateTime >= lead) this._enterDive();
      }
    }

    if (this.state === 'CATCH_RISE' && this.rise && this.stateTime >= this.rise.duration) {
      this._finishRise();
    }

    if (!this.dragging && !this.pointerDown) {
      var ret = (this.config.pointerReturnDelay || 900) / 1000;
      if (this.state === 'POINTER_FOLLOW' || (this.state === 'PRE_DIVE' && this.source === 'pointer')) {
        if (this.idleTimer >= ret) {
          this.currentTarget = null;
          this.pointer.targetX = 0;
          this.pointer.targetY = 0;
          this._setState('IDLE_HOVER', 'idle');
        }
      }
    }

    if (this.state === 'IDLE_HOVER') {
      if (!this.config.pointerLook) {
        this.pointer.targetX = 0;
        this.pointer.targetY = 0;
      }
      var canAuto = this.autoEnabled && !this.pointerDown && !this.dragging;
      if (!this.config.loop && this.autoCycles >= 1) canAuto = false;
      if (canAuto) {
        var due = false;
        if (this.autoKick > 0 && this.autoKick <= 0.0001) due = true;
        else if (this.autoKick <= 0 && this.idleTimer >= this.config.idleDelay / 1000) due = true;
        if (due) this._startAutoDive();
      }
    }
  };

  KeryxHero.prototype._update = function (dt) {
    if (!this.ready) return;
    dt = clamp(dt, 0, 0.05);
    this.time += dt;
    this.stateTime += dt;
    this.idleTimer += dt;
    if (this.autoKick > 0) this.autoKick = Math.max(0, this.autoKick - dt);

    var sp = this.config.springs;
    kSpringTo(this.pointer, 'x', 'vx', this.pointer.targetX, sp.pointer, dt);
    kSpringTo(this.pointer, 'y', 'vy', this.pointer.targetY, sp.pointer, dt);

    this._updateAmbient(dt);
    this._advanceState(dt);
    this._updateMotion(dt);
    this._updateDive(dt);
    this._updateRisePosition(dt);
    this._updateRipples(dt);
    this._updateSplash(dt);
    this._updateFish(dt);
    this._updateSong(dt);
    if (this.lureRespawnAt && this.time >= this.lureRespawnAt && this.state === 'IDLE_HOVER' && !this.reduced) {
      this.lureRespawnAt = 0;
      if (!this.fish || !this.fish.active) this._startLure();
    }
    this._updatePetalContacts();
  };

  KeryxHero.prototype._idleLookOffset = function (t) {
    if (this.config.idleLook === false) return 0;
    var period = Math.max(2.4, Number(this.config.lookPeriod) || 7.2);
    var u = ((t % period) + period) % period / period;
    function pulse(a, b, c, d) {
      return smoothstep(a, b, u) * (1 - smoothstep(c, d, u));
    }
    // Look to the right, then to the left, with calm holds between.
    return pulse(0.10, 0.18, 0.28, 0.38) - pulse(0.52, 0.60, 0.72, 0.82);
  };

  KeryxHero.prototype._updateMotion = function (dt) {
    var m = this.motion;
    var sp = this.config.springs;
    var look = this.config.look;
    var t = this.time;
    var narrow = this.narrow;
    var home = this._homePoint();
    var pointer = this.pointer;
    var orbit = m.orbit;
    var st = this.state;

    kSpringTo(orbit, 'yaw', 'vYaw', this.dragging ? this.drag.targetYaw : 0, sp.orbit, dt);
    kSpringTo(orbit, 'pitch', 'vPitch', this.dragging ? this.drag.targetPitch : 0, sp.orbit, dt);

    if (st === 'DIVE_TAP') return;

    var bodyYaw, bodyPitch, bodyRoll, headYaw, headPitch, headRoll;
    var beakYaw, beakPitch, beakRoll, cameraYaw, cameraPitch;
    var tailYaw, tailPitch, tailRoll, wingOpen;
    var positionTarget = null;
    var maxYaw = Math.max(look.yaw, look.dragYaw) * K_DEG;
    var maxPitch = Math.max(look.pitch, look.dragPitch) * K_DEG;

    if (st === 'IDLE_HOVER') {
      var idleLook = this._idleLookOffset(t);
      var idleLookLag = this._idleLookOffset(t - 0.26);
      var plx = this.config.pointerLook ? pointer.x : 0;
      var ply = this.config.pointerLook ? pointer.y : 0;
      var pointerWeight = 1;
      if (this.config.pointerLook) {
        pointerWeight = 1 - Math.min(1, Math.sqrt(plx * plx + ply * ply) / 0.32);
      }
      idleLook *= pointerWeight;
      idleLookLag *= pointerWeight;
      bodyYaw = K_HOVER.yaw + Math.sin(t * 0.50) * 1.1 * K_DEG + idleLook * this.config.lookBodyYaw * K_DEG + plx * look.yaw * K_DEG;
      bodyPitch = K_HOVER.pitch + Math.sin(t * 0.72 + 0.6) * 1.4 * K_DEG + idleLook * 1.6 * K_DEG + ply * look.pitch * K_DEG;
      bodyRoll = Math.sin(t * 0.37 + 1.2) * 0.7 * K_DEG + idleLook * this.config.lookRoll * K_DEG + plx * look.roll * K_DEG;
      headYaw = Math.sin(t * 0.56 + 0.4) * 1.6 * K_DEG + idleLook * this.config.lookHeadYaw * K_DEG + plx * look.headYaw * K_DEG;
      headPitch = Math.sin(t * 0.65 + 1.3) * 1.1 * K_DEG + Math.abs(idleLook) * this.config.lookHeadPitch * K_DEG + ply * look.headPitch * K_DEG;
      headRoll = idleLook * 2.2 * K_DEG + Math.sin(t * 1.1) * 0.5 * K_DEG + plx * look.headRoll * K_DEG;
      beakYaw = idleLook * 4 * K_DEG + plx * 4 * K_DEG;
      beakPitch = ply * 1.5 * K_DEG;
      beakRoll = 0;
      cameraYaw = Math.sin(t * 0.33) * 1.4 * K_DEG + idleLook * 1.2 * K_DEG + plx * look.cameraYaw * K_DEG;
      cameraPitch = Math.sin(t * 0.27 + 0.8) * 0.9 * K_DEG + ply * look.cameraPitch * K_DEG;
      tailYaw = Math.sin(t * 0.8 + 1.5) * 3 * K_DEG + idleLookLag * 4 * K_DEG - plx * 0.05;
      tailPitch = Math.sin(t * 1.1 + 0.2) * 2 * K_DEG + ply * 0.012;
      tailRoll = 0;
      wingOpen = K_HOVER.wingOpen + Math.sin(t * 0.9) * 0.018 + Math.abs(idleLook) * this.config.lookWing + ply * 0.028;
      positionTarget = {
        x: home.x + Math.sin(t * 0.55) * this.width * 0.0012,
        y: home.y + Math.sin(t * 1.15 + 0.4) * this.height * 0.006
      };
    } else if (st === 'PRE_DIVE') {
      var pre = K_PRE_DIVE;
      bodyYaw = pre.yaw;
      bodyPitch = pre.pitch;
      bodyRoll = pre.roll;
      headYaw = pre.headYaw;
      headPitch = pre.headPitch;
      headRoll = pre.headRoll;
      beakYaw = pre.beakYaw;
      beakPitch = pre.beakPitch;
      beakRoll = 0;
      cameraYaw = pre.cameraYaw;
      cameraPitch = pre.cameraPitch;
      tailYaw = Math.sin(t * 1.4) * 0.03;
      tailPitch = 0.02 + Math.sin(t * 1.7) * 0.02;
      tailRoll = 0;
      wingOpen = pre.wingOpen;
      var target = this.currentTarget || this._defaultTap();
      var bob = Math.sin(t * 2.1) * Math.min(3, this.layout.preDiveLift * 0.035);
      var prePose = {
        yaw: pre.yaw, pitch: pre.pitch, roll: pre.roll,
        headYaw: pre.headYaw, headPitch: pre.headPitch, headRoll: pre.headRoll,
        beakYaw: pre.beakYaw, beakPitch: pre.beakPitch, beakRoll: 0,
        cameraYaw: pre.cameraYaw, cameraPitch: pre.cameraPitch
      };
      positionTarget = kSolveRootForBeak(target.x, target.y - this.layout.preDiveLift + bob, prePose, this.layout.birdScale);
    } else {
      var lx = this.config.pointerLook ? pointer.x : 0;
      var ly = this.config.pointerLook ? pointer.y : 0;
      var yaw = lx * look.yaw * K_DEG + orbit.yaw;
      bodyYaw = K_HOVER.yaw + clamp(yaw, -maxYaw, maxYaw);
      bodyPitch = K_HOVER.pitch + clamp(ly * look.pitch * K_DEG + orbit.pitch, -maxPitch, maxPitch);
      bodyRoll = lx * look.roll * K_DEG;
      headYaw = lx * look.headYaw * K_DEG;
      headPitch = ly * look.headPitch * K_DEG;
      headRoll = 0;
      beakYaw = st === 'CATCH_RISE' ? 0 : lx * look.beakYaw * K_DEG;
      beakPitch = st === 'CATCH_RISE' ? K_CATCH.beakPitch : ly * look.beakPitch * K_DEG;
      beakRoll = 0;
      cameraYaw = lx * look.cameraYaw * K_DEG + orbit.yaw * 0.30;
      cameraPitch = ly * look.cameraPitch * K_DEG + orbit.pitch * 0.30;
      wingOpen = st === 'CATCH_RISE' ? 0.60 : (K_HOVER.wingOpen + ly * 0.04);
      tailYaw = -orbit.yaw * 0.2 - lx * 0.06 + Math.sin(t * 0.9 + 2) * 0.03;
      tailPitch = ly * 0.01 + Math.sin(t * 1.2) * 0.03;
      tailRoll = 0;
      if (st === 'CATCH_RISE') {
        positionTarget = null;
      } else {
        positionTarget = {
          x: home.x + pointer.x * (narrow ? 3 : 7) + Math.sin(t * 0.55) * this.width * 0.0012,
          y: home.y + pointer.y * (narrow ? 2 : 4) + Math.sin(t * 1.15 + 0.4) * this.height * 0.006
        };
      }
    }

    if (this.ctaHover) {
      tailYaw += Math.sin(t * 9) * 0.08;
      tailPitch += Math.cos(t * 7) * 0.05;
    }

    kSpringTo(m.body, 'yaw', 'vYaw', bodyYaw, sp.body, dt);
    kSpringTo(m.body, 'pitch', 'vPitch', bodyPitch, sp.body, dt);
    kSpringTo(m.body, 'roll', 'vRoll', bodyRoll, sp.body, dt);
    kSpringTo(m.head, 'yaw', 'vYaw', headYaw, sp.head, dt);
    kSpringTo(m.head, 'pitch', 'vPitch', headPitch, sp.head, dt);
    kSpringTo(m.head, 'roll', 'vRoll', headRoll, sp.head, dt);
    kSpringTo(m.beak, 'yaw', 'vYaw', beakYaw, sp.beak, dt);
    kSpringTo(m.beak, 'pitch', 'vPitch', beakPitch, sp.beak, dt);
    kSpringTo(m.beak, 'roll', 'vRoll', beakRoll, sp.beak, dt);
    kSpringTo(m.camera, 'yaw', 'vYaw', cameraYaw, sp.camera, dt);
    kSpringTo(m.camera, 'pitch', 'vPitch', cameraPitch, sp.camera, dt);
    kSpringTo(m.tail, 'yaw', 'vYaw', tailYaw, sp.tail, dt);
    kSpringTo(m.tail, 'pitch', 'vPitch', tailPitch, sp.tail, dt);
    kSpringTo(m.tail, 'roll', 'vRoll', tailRoll, sp.tail, dt);
    kSpringTo(m.wing, 'open', 'vOpen', wingOpen, sp.wing, dt);

    if (st !== 'CATCH_RISE' && positionTarget) {
      kSpringTo(m.position, 'x', 'vx', positionTarget.x, sp.position, dt);
      kSpringTo(m.position, 'y', 'vy', positionTarget.y, sp.position, dt);
    }
  };

  KeryxHero.prototype._updateDive = function (dt) {
    if (this.state !== 'DIVE_TAP' || !this.dive) return;
    var d = this.dive;
    var t = clamp(this.stateTime / d.duration, 0, 1);
    var e = easeInOutCubic(t);
    var p = bezier(d.from, d.c1, d.c2, d.to, e);
    var m = this.motion;
    m.position.x = p.x;
    m.position.y = p.y;
    m.position.vx = 0;
    m.position.vy = 0;
    this._applyDiveAngles(d.fromAngles, d.toAngles, e);
    if (t >= 1) {
      if (!d.impacted) {
        d.impacted = true;
        this._triggerImpact(d.target);
      }
      if (this.stateTime >= d.duration + d.hold) this._enterCatchRise();
    }
  };

  KeryxHero.prototype._updateRisePosition = function (dt) {
    if (this.state !== 'CATCH_RISE' || !this.rise) return;
    var r = this.rise;
    var t = clamp(this.stateTime / r.duration, 0, 1);
    var e = easeInOutCubic(t);
    var p = bezier(r.from, r.c1, r.c2, r.to, e);
    this.motion.position.x = p.x;
    this.motion.position.y = p.y;
    this.motion.position.vx = 0;
    this.motion.position.vy = 0;
  };

  KeryxHero.prototype._buildPose = function () {
    var m = this.motion;
    return {
      x: m.position.x,
      y: m.position.y,
      scale: this.layout.birdScale,
      yaw: m.body.yaw,
      pitch: m.body.pitch,
      roll: m.body.roll,
      headYaw: m.head.yaw,
      headPitch: m.head.pitch,
      headRoll: m.head.roll,
      beakYaw: m.beak.yaw,
      beakPitch: m.beak.pitch,
      beakRoll: m.beak.roll,
      tailYaw: m.tail.yaw,
      tailPitch: m.tail.pitch,
      tailRoll: m.tail.roll,
      cameraYaw: m.camera.yaw,
      cameraPitch: m.camera.pitch,
      wingOpen: m.wing.open
    };
  };



  /* ------------------------------------------------------------------------
     Water effects, splash, code fish and petal contacts
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._spawnRipple = function (kind, x, y) {
    var timing = this.config.timing;
    var maxGroups = Math.max(1, Math.round(timing.rippleMax || 3));
    var water = this.layout.water;
    var p = kClampWaterPoint(x, y, water, 0.92);
    var priority = kind === 'tap' ? 3 : (kind === 'cta' ? 2 : (kind === 'petal' ? 1 : 0));
    var life = kind === 'tap' || kind === 'cta' ? timing.rippleLife : (kind === 'petal' ? 0.55 : timing.rippleHoverLife);
    var group = {
      kind: kind,
      x: p.x,
      y: p.y,
      age: 0,
      life: life,
      priority: priority,
      rings: kind === 'tap' || kind === 'cta' ? 3 : 1,
      sprite: kind === 'tap' || kind === 'cta',
      ding: kind === 'tap' || kind === 'cta',
      seed: this.rand() * 1000
    };
    if (this.ripples.length >= maxGroups) {
      var victim = -1;
      var best = Infinity;
      for (var i = 0; i < this.ripples.length; i += 1) {
        var g = this.ripples[i];
        if (g.priority < best || (g.priority === best && victim >= 0 && g.age > this.ripples[victim].age)) {
          best = g.priority;
          victim = i;
        }
      }
      if (victim < 0 || priority <= best) return null;
      this.ripples.splice(victim, 1);
    }
    this.ripples.push(group);
    return group;
  };

  KeryxHero.prototype._spawnCtaRipple = function () {
    if (!this.layout || !this._canInteract()) return;
    var tap = this._defaultTap();
    this._spawnRipple('cta', tap.x, tap.y);
  };

  KeryxHero.prototype._maybeHoverRipple = function (target) {
    if (!target || !this._canInteract()) return;
    var now = (global.performance && global.performance.now) ? global.performance.now() : Date.now();
    var interval = this.narrow ? 260 : 180;
    if (now - this.pointer.lastRipple < interval) return;
    this.pointer.lastRipple = now;
    this._spawnRipple('hover', target.x, target.y);
  };

  KeryxHero.prototype._ensureFish = function (target) {
    if (!target) return;
    var water = this.layout.water;
    var f = this.fish;
    if (!f) {
      f = this.fish = { active: false };
    }
    if (f.active && (f.mode === 'lure' || f.mode === 'approach')) {
      f.targetX = target.x;
      f.targetY = target.y;
      f.mode = 'lure';
      return;
    }
    f.active = true;
    f.mode = 'lure';
    f.above = false;
    f.alpha = 1;
    f.age = 0;
    f.carry = 0;
    f.x = target.x;
    f.y = target.y;
    f.vx = 0;
    f.vy = 0;
    f.targetX = target.x;
    f.targetY = target.y;
    f.startX = target.x;
    f.startY = target.y;
    f.lastX = target.x;
    f.lastY = target.y;
    f.facing = 1;
  };

  KeryxHero.prototype._spawnSplash = function (x, y) {
    if (!this.ripples) return;
    var timing = this.config.timing;
    var count = Math.max(4, Math.round((timing.splashCount || 10) * (this.narrow ? this.config.mobileParticleFactor : 1)));
    var palette = this.palette;
    for (var i = 0; i < count; i += 1) {
      var r1 = this.rand();
      var r2 = this.rand();
      var r3 = this.rand();
      var p = {
        x: x + (r1 - 0.5) * (this.narrow ? 14 : 22),
        y: y - 2 - r2 * 7,
        x0: x,
        y0: y,
        vx: (r1 - 0.5) * (this.narrow ? 34 : 54),
        vy: -(12 + r3 * (this.narrow ? 34 : 48)),
        gravity: this.narrow ? 110 : 150,
        age: 0,
        life: 0.28 + r2 * 0.20,
        size: 1.5 + r3 * 3.0,
        color: i % 4 === 0 ? palette.gold : (i % 4 === 1 ? palette.text : palette.cyan)
      };
      this.splash.push(p);
    }
    if (this.splash.length > 48) this.splash.splice(0, this.splash.length - 48);
  };

  KeryxHero.prototype._triggerImpact = function (target) {
    if (!target || !this.layout) return;
    this._spawnRipple('tap', target.x, target.y);
    this._spawnSplash(target.x, target.y);
    var f = this.fish;
    if (!f) f = this.fish = { active: false };
    f.active = true;
    f.mode = 'caught';
    f.above = true;
    f.alpha = 1;
    f.age = 0;
    f.carry = 0;
    f.x = target.x;
    f.y = target.y;
    this.currentTarget = { x: target.x, y: target.y };
  };

  KeryxHero.prototype._updateRipples = function (dt) {
    if (!this.ripples.length) return;
    for (var i = this.ripples.length - 1; i >= 0; i -= 1) {
      var g = this.ripples[i];
      g.age += dt;
      if (g.age >= g.life) this.ripples.splice(i, 1);
    }
  };

  KeryxHero.prototype._updateSplash = function (dt) {
    if (!this.splash.length) return;
    var water = this.layout.water;
    for (var i = this.splash.length - 1; i >= 0; i -= 1) {
      var p = this.splash[i];
      p.age += dt;
      p.vy += p.gravity * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      if (p.age >= p.life || p.y > p.y0 + 3) this.splash.splice(i, 1);
    }
  };

  KeryxHero.prototype._beakScreenPoint = function () {
    var pose = this._buildPose();
    var off = kBeakOffset(pose, pose.scale);
    return { x: pose.x + off.x, y: pose.y - off.y };
  };

  KeryxHero.prototype._updateFish = function (dt) {
    var f = this.fish;
    if (!f || !f.active) return;
    var water = this.layout.water;
    var sp = this.config.springs.fish;
    if (f.mode === 'lure') {
      kSpringTo(f, 'x', 'vx', f.targetX, sp, dt);
      kSpringTo(f, 'y', 'vy', f.targetY, sp, dt);
      if (!this._isWaterPoint(f.x, f.y)) {
        if (this._isWaterPoint(f.x, f.lastY)) {
          f.y = f.lastY;
          f.vy = 0;
        } else if (this._isWaterPoint(f.lastX, f.y)) {
          f.x = f.lastX;
          f.vx = 0;
        } else {
          f.x = f.lastX;
          f.y = f.lastY;
          f.vx = 0;
          f.vy = 0;
        }
      }
      f.lastX = f.x;
      f.lastY = f.y;
      if (f.vx > 9) f.facing = -1;
      else if (f.vx < -9) f.facing = 1;
      f.above = false;
      f.alpha = Math.min(1, f.alpha + dt * 5);
      f.age += dt;
      return;
    }
    if (f.mode === 'approach') {
      var activeDive = (this.state === 'DIVE_TAP' && this.dive && this.dive.target) ||
        (this.state === 'PRE_DIVE' && this.currentTarget);
      if (!activeDive) {
        f.mode = 'fade';
        f.above = false;
      } else {
        var target = this.state === 'DIVE_TAP' ? this.dive.target : this.currentTarget;
        if (target) {
          f.targetX = target.x;
          f.targetY = target.y;
        }
        kSpringTo(f, 'x', 'vx', f.targetX, sp, dt);
        kSpringTo(f, 'y', 'vy', f.targetY, sp, dt);
        var clamped = kClampWaterPoint(f.x, f.y, water, 0.90);
        f.x = clamped.x;
        f.y = clamped.y;
        f.alpha = Math.min(1, f.alpha + dt * 4);
        f.age += dt;
      }
    } else if (f.mode === 'caught') {
      f.age += dt;
      if (this.state !== 'DIVE_TAP' && this.state !== 'CATCH_RISE') {
        f.mode = 'fade';
        f.above = true;
      }
    }
    if (f.mode === 'fade') {
      f.alpha -= dt / 0.42;
      if (f.alpha <= 0) {
        f.active = false;
        f.mode = 'hidden';
        f.above = false;
        f.alpha = 0;
      }
    }
  };

  KeryxHero.prototype._updatePetalContacts = function () {
    if (!this.petals || !this.petals.length) return;
    if (this.reduced) return;
    var water = this.layout.water;
    var pointer = this.pointer;
    var now = this.time;
    if (now - (this._lastPetalRipple || 0) < 0.34) {
      // Still reset flags so a petal can ripple again after respawn.
      for (var q = 0; q < this.petals.length; q += 1) {
        var p0 = this.petals[q];
        if (p0.waterTouched && (p0.y < water.cy - water.ry * 1.8 || p0.y > water.cy + water.ry * 1.5)) p0.waterTouched = false;
      }
      return;
    }
    for (var i = 0; i < this.petals.length; i += 1) {
      var p = this.petals[i];
      if (!p.active) continue;
      var px = p.x + pointer.x * p.depth * (this.narrow ? 16 : 28);
      var py = p.y + pointer.y * p.depth * (this.narrow ? 8 : 12);
      var inside = pointInEllipse(px, py, water.cx, water.cy, water.rx, water.ry * 0.94);
      if (inside && !p.waterTouched) {
        p.waterTouched = true;
        this._lastPetalRipple = now;
        this._spawnRipple('petal', px, py);
        break;
      }
      if (!inside && (p.y < water.cy - water.ry * 1.8 || p.y > water.cy + water.ry * 1.5)) {
        p.waterTouched = false;
      }
    }
  };

  KeryxHero.prototype._isLowPower = function () {
    if (this.config.lowPower === true) return true;
    if (this.config.lowPower === false) return false;
    if (this.narrow) return true;
    var nav = global.navigator || {};
    var cores = Number(nav.hardwareConcurrency) || 0;
    var mem = Number(nav.deviceMemory) || 0;
    return (cores > 0 && cores <= 4) || (mem > 0 && mem <= 4);
  };

  KeryxHero.prototype._bloomActive = function () {
    return !!(this.config.bloom !== false && this.birdCanvas && this.kerk3d && !this.reduced && !this._isLowPower());
  };

  KeryxHero.prototype._fxHasContent = function () {
    if (this.song && this.song.notes && this.song.notes.length) return true;
    if (this.splash && this.splash.length) return true;
    if (this.fish && this.fish.active && this.fish.above) return true;
    return false;
  };



  /* ------------------------------------------------------------------------
     Fallback pond and reflection art
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._buildFallbackPond = function () {
    var W = 1024, H = 576;
    var canvas = createCanvas(W, H);
    var c = canvas.getContext('2d');
    var pal = this.palette;
    var cx = 0.50 * W, cy = 0.54 * H, rx = 0.34 * W, ry = 0.28 * H;
    var rng = mulberry32(0x5EED1234);
    var outerX = rx * 1.32, outerY = ry * 1.56;

    c.save();
    c.beginPath();
    c.ellipse(cx, cy + 8, outerX + 8, outerY + 8, 0, 0, TAU);
    c.fillStyle = rgba(pal.ink, 0.78);
    c.fill();
    c.restore();

    var stoneCount = 60;
    for (var i = 0; i < stoneCount; i += 1) {
      var a = (i / stoneCount) * TAU + (rng() - 0.5) * 0.03;
      var jitter = 0.90 + rng() * 0.16;
      var bx = cx + Math.cos(a) * rx * 1.18 * jitter;
      var by = cy + Math.sin(a) * ry * 1.34 * jitter;
      var sw = 38 + rng() * 22;
      var sh = 48 + rng() * 28;
      var rot = a + Math.PI / 2 + (rng() - 0.5) * 0.14;
      var tone = rng();
      var stone = mixHex(pal.bamboo, pal.bambooLight, 0.35 + tone * 0.35);
      var edge = mixHex(stone, pal.ink, 0.42);
      var light = mixHex(stone, pal.text, 0.18);

      c.save();
      c.translate(bx, by);
      c.rotate(rot);

      c.save();
      c.translate(2, 5);
      traceRoundRect(c, -sw / 2, -sh / 2, sw, sh, Math.min(sw, sh) * 0.36);
      c.fillStyle = rgba(pal.ink, 0.58);
      c.fill();
      c.restore();

      traceRoundRect(c, -sw / 2, -sh / 2, sw, sh, Math.min(sw, sh) * 0.36);
      var g = c.createLinearGradient(-sw / 2, -sh / 2, sw / 2, sh / 2);
      g.addColorStop(0, light);
      g.addColorStop(0.52, stone);
      g.addColorStop(1, mixHex(stone, pal.ink, 0.45));
      c.fillStyle = g;
      c.fill();
      c.lineWidth = 2;
      c.strokeStyle = rgba(edge, 0.7);
      c.stroke();

      c.save();
      c.globalAlpha = 0.2 + rng() * 0.16;
      c.fillStyle = rgba(pal.cyan, 0.7);
      c.beginPath();
      c.ellipse(-sw * 0.15, -sh * 0.24, sw * 0.17, sh * 0.045, -0.2, 0, TAU);
      c.fill();
      c.restore();

      c.restore();
    }

    /* Inner water. Drawn over the inner edges of the rocks so the mask ellipse
       is a clean, flat water plane. */
    c.save();
    c.beginPath();
    c.ellipse(cx, cy, rx, ry, 0, 0, TAU);
    var wg = c.createRadialGradient(cx - rx * 0.2, cy - ry * 0.3, 0, cx, cy, rx * 1.12);
    wg.addColorStop(0, mixHex(pal.bg2, pal.cyan, 0.24));
    wg.addColorStop(0.55, mixHex(pal.bg2, pal.ink, 0.12));
    wg.addColorStop(1, mixHex(pal.bg, pal.ink, 0.42));
    c.fillStyle = wg;
    c.fill();

    c.lineWidth = 7;
    c.strokeStyle = rgba(pal.ink, 0.78);
    c.stroke();

    c.beginPath();
    c.ellipse(cx, cy, rx - 5, ry - 4, 0, 0, TAU);
    c.lineWidth = 2;
    c.strokeStyle = rgba(pal.cyan, 0.16);
    c.stroke();
    c.restore();

    for (var k = 0; k < 12; k += 1) {
      var gx = cx + (rng() - 0.5) * rx * 1.5;
      var gy = cy + (rng() - 0.5) * ry * 1.3;
      c.save();
      c.globalAlpha = 0.12 + rng() * 0.22;
      c.fillStyle = rng() > 0.8 ? pal.gold : pal.cyan;
      c.beginPath();
      c.ellipse(gx, gy, 2 + rng() * 8, 0.8 + rng() * 1.8, 0, 0, TAU);
      c.fill();
      c.restore();
    }

    return canvas;
  };

  KeryxHero.prototype._buildReflectionSprite = function () {
    var voxel = this.art && this.art.kerk;
    var sheet = voxel || (this.art && this.art.bird);
    if (!sheet || !sheet.img) return null;
    var fw = sheet.frameWidth, fh = sheet.frameHeight;
    var frame = voxel ? 0 : Math.min(4, sheet.frames - 1);
    var sx = (frame % sheet.cols) * fw;
    var sy = Math.floor(frame / sheet.cols) * fh;
    var canvas = createCanvas(fw, fh);
    var c = canvas.getContext('2d');
    c.clearRect(0, 0, fw, fh);
    c.imageSmoothingEnabled = false;
    c.drawImage(sheet.img, sx, sy, fw, fh, 0, 0, fw, fh);
    c.globalCompositeOperation = 'source-atop';
    c.fillStyle = rgba(this.palette.cyan, 0.34);
    c.fillRect(0, 0, fw, fh);
    c.fillStyle = rgba(this.palette.ink, 0.24);
    c.fillRect(0, 0, fw, fh);
    c.globalCompositeOperation = 'source-over';
    return { img: canvas, frameWidth: fw, frameHeight: fh, frame: frame, voxel: !!voxel };
  };

  /* ------------------------------------------------------------------------
     Main 2D scene and water layers
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._draw = function () {
    if (!this.ctx || !this.ready) return;
    var useWebGL = !!(this.kerk3d && !this.reduced);
    var pose = this._buildPose();

    if (useWebGL) {
      try {
        this.kerk3d.setPose(pose);
        this.kerk3d.render();
      } catch (error) {
        this.threeFailed = true;
        this.threeLoaded = false;
        this.kerk3d = null;
        useWebGL = false;
      }
    }

    this._drawScene2D(pose);
    this._drawFx(useWebGL, pose);
    this._syncCanvasVisibility();
  };

  KeryxHero.prototype._drawScene2D = function (pose) {
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var dpr = this.dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = this.palette.bg;
    ctx.fillRect(0, 0, w, h);

    if (this.art.scene) {
      this._drawSceneBackdrop();
      this._drawWaterLayer();
      this._drawAmbientPetals(true);
      this._drawAmbientPetals(false);
      this._drawAmbientTokens();
      this._drawLureHint();
      return;
    }
    this._drawBackdrop(0);
    this._drawBambooSway();
    this._drawPondBase();
    this._drawWaterLayer();
    this._drawAmbientPetals(true);
    this._drawPeach();
    this._drawAmbientPetals(false);
    this._drawAmbientTokens();
    this._drawLureHint();
  };

  KeryxHero.prototype._drawSceneBackdrop = function () {
    var img = this.art && this.art.scene;
    if (!img) return;
    // Full-scene art replaces the old three-layer composition. Keep it fixed so
    // the water ellipse and all clipped effects stay locked to the pond.
    this._drawCover(img, 0.5, 0.5, 1.0, 0, 0, 1);
  };

  KeryxHero.prototype._drawPondBase = function () {
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var rect = this.layout.pondRect;
    var img = this.art.pond || this.fallbackPond;
    var p = this.palette;

    if (img) {
      ctx.save();
      var grad = ctx.createLinearGradient(0, h * 0.36, 0, h);
      grad.addColorStop(0, rgba(p.ink, 0));
      grad.addColorStop(0.52, rgba(p.ink, 0.22));
      grad.addColorStop(1, rgba(p.ink, 0.44));
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);

      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(img, rect.x, rect.y, rect.w, rect.h);
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawWaterLayer = function () {
    var ctx = this.ctx;
    var water = this.layout.water;
    var dpr = this.dpr;
    var scene = !!(this.art && this.art.scene);
    var mask = scene
      ? (this.art.sceneWaterMask || this.art.waterMask)
      : (this.art && this.art.waterMask);

    if (!mask) {
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(water.cx, water.cy, water.rx, water.ry, 0, 0, TAU);
      ctx.clip();
      this._drawWaterContents();
      ctx.restore();
      return;
    }

    if (!this.waterCanvas || this.waterCanvas.width !== this.canvas.width || this.waterCanvas.height !== this.canvas.height) {
      this.waterCanvas = createCanvas(this.canvas.width, this.canvas.height);
      this.waterCtx = this.waterCanvas.getContext('2d');
    }
    var bctx = this.waterCtx;
    var mainCtx = this.ctx;
    bctx.setTransform(1, 0, 0, 1, 0, 0);
    bctx.globalCompositeOperation = 'source-over';
    bctx.clearRect(0, 0, this.waterCanvas.width, this.waterCanvas.height);
    bctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.ctx = bctx;
    this._drawWaterContents();
    this.ctx = mainCtx;
    bctx.setTransform(1, 0, 0, 1, 0, 0);
    bctx.globalCompositeOperation = 'destination-in';
    var rect = this.layout.pondRect;
    bctx.imageSmoothingEnabled = true;
    bctx.drawImage(mask, rect.x * dpr, rect.y * dpr, rect.w * dpr, rect.h * dpr);
    bctx.globalCompositeOperation = 'source-over';
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(this.waterCanvas, 0, 0);
    ctx.restore();
  };

  KeryxHero.prototype._drawWaterContents = function () {
    var water = this.layout.water;
    this._drawWaterShimmer(water);
    this._drawPetalHighlights();
    this._drawWaterReflections(water);
    this._drawFishUnderwater();
    if (this.reduced) this._drawReducedWaterMark(water);
    else this._drawRippleGroups();
  };

  KeryxHero.prototype._drawWaterShimmer = function (water) {
    var ctx = this.ctx;
    var pal = this.palette;
    var t = this.time;
    ctx.save();

    var gx = water.cx + Math.sin(t * 0.23) * water.rx * 0.10;
    var gy = water.cy - water.ry * 0.34;
    var g = ctx.createRadialGradient(gx, gy, 0, gx, gy, water.rx * 0.58);
    g.addColorStop(0, rgba(pal.cyan, 0.095));
    g.addColorStop(0.42, rgba(pal.cyan, 0.028));
    g.addColorStop(1, rgba(pal.cyan, 0));
    ctx.save();
    ctx.translate(gx, gy);
    ctx.scale(1, 1.35);
    ctx.translate(-gx, -gy);
    ctx.fillStyle = g;
    ctx.fillRect(water.cx - water.rx, water.cy - water.ry * 1.4, water.rx * 2, water.ry * 3);
    ctx.restore();

    var px = water.cx - water.rx * 0.54;
    var py = water.cy - water.ry * 0.05;
    var pg = ctx.createRadialGradient(px, py, 0, px, py, water.rx * 0.26);
    pg.addColorStop(0, rgba(pal.peach, 0.075));
    pg.addColorStop(0.5, rgba(pal.peach, 0.025));
    pg.addColorStop(1, rgba(pal.peach, 0));
    ctx.save();
    ctx.translate(px, py);
    ctx.scale(1, 1.55);
    ctx.translate(-px, -py);
    ctx.fillStyle = pg;
    ctx.fillRect(px - water.rx * 0.3, py - water.ry * 1.2, water.rx * 0.6, water.ry * 2.4);
    ctx.restore();

    for (var i = 0; i < 5; i += 1) {
      var xx = water.cx + Math.sin(t * 0.35 + i * 1.7) * water.rx * 0.48;
      var yy = water.cy + Math.cos(t * 0.29 + i * 1.13) * water.ry * 0.38;
      var aa = 0.035 + 0.025 * (0.5 + 0.5 * Math.sin(t * 1.1 + i));
      ctx.globalAlpha = aa;
      ctx.fillStyle = i === 2 ? pal.gold : pal.cyan;
      ctx.beginPath();
      ctx.ellipse(xx, yy, 2 + (i % 2) * 2.2, 0.6 + (i % 2) * 0.6, 0, 0, TAU);
      ctx.fill();
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawWaterReflections = function (water) {
    if (!this.reflectionSprite) return;
    var ctx = this.ctx;
    var m = this.motion;
    var ref = this.reflectionSprite;
    var x = clamp(m.position.x, water.cx - water.rx * 0.72, water.cx + water.rx * 0.72);
    var y = water.cy - water.ry * 0.18 + Math.sin(this.time * 0.8) * 2;
    var cell = ref.voxel
      ? (ref.frameWidth / K_FALLBACK_UNITS) * this.layout.birdScale * 0.55
      : this.layout.fallbackCell * 0.55;
    var cellW = cell * (ref.frameWidth / ref.frameHeight);
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(1, ref.voxel ? -0.55 : -0.42);
    ctx.globalAlpha = this.reduced ? 0.11 : 0.17;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(ref.img, -cellW / 2, -cell / 2, cellW, cell);
    ctx.restore();
  };

  KeryxHero.prototype._drawFishUnderwater = function () {
    var f = this.fish;
    if (!f || !f.active || f.above) return;
    var img = (this.art && this.art.fish) || this.fallbackFish;
    if (!img) return;
    var ctx = this.ctx;
    var width = this.layout.fishW * 0.86;
    var iw = img.naturalWidth || img.width;
    var ih = img.naturalHeight || img.height;
    var height = width * ih / iw;
    var speed = Math.sqrt(f.vx * f.vx + f.vy * f.vy);
    var wake = clamp((speed - 8) / 180, 0, 0.18);
    var rot = -0.10 + Math.sin(f.age * 6) * 0.04 + clamp(f.vy / 700, -0.07, 0.07);
    if (wake > 0.005) {
      kFlatRing(ctx, f.x - f.vx * 0.045, f.y - f.vy * 0.045 + height * 0.16,
        width * 0.25, 0.35, this.palette.cyan, wake, 1);
      kFlatRing(ctx, f.x - f.vx * 0.085, f.y - f.vy * 0.085 + height * 0.18,
        width * 0.34, 0.35, this.palette.cyan, wake * 0.55, 1);
    }
    ctx.save();
    ctx.globalAlpha = 0.26 * f.alpha;
    ctx.fillStyle = 'rgba(0,8,12,0.75)';
    ctx.beginPath();
    ctx.ellipse(f.x + width * 0.03, f.y + height * 0.30, width * 0.33, height * 0.11, -0.04, 0, TAU);
    ctx.fill();
    ctx.restore();
    ctx.save();
    ctx.globalAlpha = f.alpha;
    var glow = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, width * 0.58);
    glow.addColorStop(0, rgba(this.palette.gold, 0.12));
    glow.addColorStop(0.5, rgba(this.palette.gold, 0.035));
    glow.addColorStop(1, rgba(this.palette.gold, 0));
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.ellipse(f.x, f.y + height * 0.16, width * 0.58, height * 0.52, 0, 0, TAU);
    ctx.fill();
    ctx.translate(f.x, f.y);
    ctx.rotate(rot);
    ctx.scale(f.facing || 1, 1);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(img, -width / 2, -height / 2, width, height);
    ctx.restore();
  };

  KeryxHero.prototype._drawLureHint = function () {
    if (this.reduced || !this.ready) return;
    var f = this.fish;
    if (!f || !f.active || f.above || f.mode !== 'lure' || f.alpha < 0.5) return;
    if (this.state !== 'IDLE_HOVER' || !this._canInteract()) return;
    var now = (global.performance && global.performance.now) ? global.performance.now() : Date.now();
    var delay = this.config.hintDelay == null ? 30000 : this.config.hintDelay;
    var since = now - this.lastDblClickAt;
    if (since < delay) return;
    var appear = clamp((since - delay) / 420, 0, 1);
    var ctx = this.ctx;
    var w = this.width;
    var h = this.height;
    var label = 'double-click';
    var fontSize = this.narrow ? 11 : 12;
    ctx.save();
    ctx.globalAlpha = appear;
    ctx.font = '600 ' + fontSize + 'px "Cormorant Garamond", Georgia, serif';
    var tw = ctx.measureText(label).width;
    var bw = tw + 16;
    var bh = fontSize + 12;
    var bx = f.x + this.layout.fishW * 0.24;
    var by = f.y - this.layout.fishW * 0.30 - bh + (1 - appear) * 5;
    bx = clamp(bx, 8, w - bw - 8);
    by = clamp(by, 8, h - bh - 8);
    ctx.fillStyle = 'rgba(6,19,26,0.78)';
    ctx.strokeStyle = rgba(this.palette.gold, 0.68);
    ctx.lineWidth = 1;
    ctx.beginPath();
    var rad = 3;
    ctx.moveTo(bx + rad, by);
    ctx.lineTo(bx + bw - rad, by);
    ctx.quadraticCurveTo(bx + bw, by, bx + bw, by + rad);
    ctx.lineTo(bx + bw, by + bh - rad);
    ctx.quadraticCurveTo(bx + bw, by + bh, bx + bw - rad, by + bh);
    ctx.lineTo(bx + rad, by + bh);
    ctx.quadraticCurveTo(bx, by + bh, bx, by + bh - rad);
    ctx.lineTo(bx, by + rad);
    ctx.quadraticCurveTo(bx, by, bx + rad, by);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = this.palette.gold;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, bx + 8, by + bh * 0.52);
    ctx.restore();
  };

  KeryxHero.prototype._drawPetalHighlights = function () {
    if (this.reduced) return;
    var ctx = this.ctx;
    var water = this.layout.water;
    var t = this.time;
    for (var i = 0; i < 3; i += 1) {
      var x = water.cx - water.rx * 0.50 + i * water.rx * 0.22 + Math.sin(t * 0.22 + i * 1.7) * water.rx * 0.08;
      var y = water.cy + water.ry * (0.34 + i * 0.08);
      ctx.save();
      ctx.globalAlpha = 0.14 + 0.05 * Math.sin(t * 0.6 + i);
      ctx.fillStyle = this.palette.peach;
      ctx.beginPath();
      ctx.ellipse(x, y, 2.8 + i * 0.7, 1.0, 0.2 + i * 0.2, 0, TAU);
      ctx.fill();
      ctx.restore();
    }
  };



  /* ------------------------------------------------------------------------
     Ripple rendering: every ring is an ellipse, and the layer itself is already
     clipped to the pond water by _drawWaterLayer().
     ------------------------------------------------------------------------ */

  function kFlatRing(ctx, x, y, radius, ratio, color, alpha, lineWidth) {
    if (alpha <= 0.002 || radius <= 0.4) return;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = Math.max(0.65, lineWidth);
    ctx.beginPath();
    ctx.ellipse(x, y + radius * 0.12, radius, radius * ratio, 0, 0, TAU);
    ctx.stroke();
    ctx.restore();
  }

  KeryxHero.prototype._drawProceduralRings = function (group, count, maxRadius, alphaBase) {
    var water = this.layout.water;
    var ctx = this.ctx;
    var startR = water.rx * 0.018;
    var ratio = 0.35;
    for (var i = 0; i < count; i += 1) {
      var t = (group.age - i * 0.13 * group.life) / group.life;
      if (t < 0 || t > 1) continue;
      var radius = startR + (maxRadius - startR) * easeOutCubic(t);
      var alpha = alphaBase * Math.pow(1 - t, 1.35) * smoothstep(0, 0.08, t);
      kFlatRing(ctx, group.x, group.y, radius, ratio, this.palette.cyan, alpha, (this.narrow ? 1.0 : 1.4) * (1 - 0.2 * t));
    }
  };

  KeryxHero.prototype._drawRippleSprite = function (frame, x, y, width, alpha, squash) {
    var sheet = this.art && this.art.ripple;
    if (!sheet || alpha <= 0.002) return;
    var ctx = this.ctx;
    var f = clamp(Math.floor(frame), 0, sheet.frames - 1);
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    var dw = width;
    var dh = width * sheet.frameHeight / sheet.frameWidth;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(1, squash == null ? 0.86 : squash);
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(sheet.img, sx, sy, sheet.frameWidth, sheet.frameHeight, -dw / 2, -dh / 2, dw, dh);
    ctx.restore();
  };

  KeryxHero.prototype._drawDing = function (group, water) {
    var age = group.age;
    if (age < 0 || age > 0.95) return;
    var ctx = this.ctx;
    var t = clamp01(age / 0.95);
    var grow = easeOutCubic(t);
    var radius = water.rx * (0.055 + 0.12 * grow);
    var alpha = Math.pow(1 - t, 1.6) * 0.58 * smoothstep(0, 0.07, age);
    if (alpha <= 0.004) return;
    ctx.save();
    ctx.globalAlpha = alpha * 0.95;
    ctx.fillStyle = this.palette.gold;
    ctx.beginPath();
    ctx.ellipse(group.x, group.y, water.rx * 0.011, water.rx * 0.011 * 0.35, 0, 0, TAU);
    ctx.fill();
    ctx.restore();
    kFlatRing(ctx, group.x, group.y, radius, 0.35, this.palette.gold, alpha * 0.55, this.narrow ? 1.1 : 1.6);
  };

  KeryxHero.prototype._drawTapRippleGroup = function (g, water) {
    var ctx = this.ctx;
    var age = g.age;
    this._drawProceduralRings(g, g.rings || 3, water.rx * 0.52, 0.30);
    var baseW = water.rx * 0.92;
    var grow = 0.44 + 0.62 * easeOutCubic(clamp01(age / Math.min(1.12, g.life * 0.72)));
    var width = baseW * grow;
    if (g.sprite && this.art && this.art.ripple) {
      var drift = width * 0.5 * 0.12;
      var windows = [
        [0.00, 0.30, 0.15, 0.12, 0.82],
        [0.12, 0.70, 0.20, 0.20, 0.90],
        [0.52, 1.12, 0.24, 0.22, 0.94],
        [0.96, 1.58, 0.28, 0.28, 0.68]
      ];
      for (var i = 0; i < windows.length; i += 1) {
        var wdw = windows[i];
        var alpha = wdw[4] * smoothstep(wdw[0], wdw[0] + wdw[2], age) *
          (1 - smoothstep(wdw[1] - wdw[3], wdw[1], age));
        if (alpha <= 0.005) continue;
        this._drawRippleSprite(i, g.x, g.y + drift, width * (1 + i * 0.010), alpha, 0.86);
      }
    } else {
      this._drawProceduralRings(g, 3, water.rx * 0.56, 0.42);
    }
    if (g.ding) this._drawDing(g, water);
  };

  KeryxHero.prototype._drawRippleGroups = function () {
    var water = this.layout.water;
    for (var i = 0; i < this.ripples.length; i += 1) {
      var g = this.ripples[i];
      if (!g) continue;
      if (g.kind === 'hover') {
        this._drawProceduralRings(g, 1, water.rx * 0.18, 0.25);
      } else if (g.kind === 'petal') {
        this._drawProceduralRings(g, 1, water.rx * 0.075, 0.18);
      } else {
        this._drawTapRippleGroup(g, water);
      }
    }
  };

  KeryxHero.prototype._drawReducedWaterMark = function (water) {
    var target = this._defaultTap();
    this._drawRippleSprite(1, target.x, target.y, water.rx * 0.86, 0.30, 0.86);
    var group = { x: target.x, y: target.y, age: 0.32, life: 1.0 };
    this._drawProceduralRings(group, 2, water.rx * 0.38, 0.17);
  };

  /* ------------------------------------------------------------------------
     FX layer: 2.5D fallback bird, carried fish and splash.
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._drawFallbackFrame = function (ctx, sheet, frame, cell, alpha) {
    var f = clamp(Math.floor(frame), 0, sheet.frames - 1);
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    var cw = cell * sheet.frameWidth / sheet.frameHeight;
    ctx.globalAlpha = alpha;
    ctx.drawImage(sheet.img, sx, sy, sheet.frameWidth, sheet.frameHeight, -cw / 2, -cell / 2, cw, cell);
  };

  KeryxHero.prototype._drawFallbackBird = function (ctx, pose) {
    if (this.art && this.art.kerk) {
      this._drawFallbackVoxelBird(ctx, pose);
      return;
    }
    var sheet = this.art && this.art.bird;
    if (!sheet || !sheet.img) return;
    var frameA = 4, frameB = 4, mix = 0;
    var st = this.state;

    if (st === 'DIVE_TAP' && this.dive) {
      var td = clamp(this.stateTime / this.dive.duration, 0, 1);
      frameA = 4;
      frameB = 1;
      mix = smoothstep(0, 0.13, td);
    } else if (st === 'CATCH_RISE' && this.rise) {
      var tr = clamp(this.stateTime / this.rise.duration, 0, 1);
      if (tr < 0.56) {
        frameA = 1;
        frameB = 3;
        mix = smoothstep(0, 0.16, tr);
      } else {
        frameA = 3;
        frameB = 4;
        mix = smoothstep(0.56, 0.94, tr);
      }
    } else if (this.reduced) {
      frameA = 4;
    } else {
      frameA = 4;
    }

    var yawC = clamp(pose.yaw, -0.20, 0.20);
    var pitchC = clamp(pose.pitch, -0.20, 0.20);
    var rollC = clamp(pose.roll, -0.08, 0.08);
    var rotation = clamp(rollC + pitchC * 0.35, -0.21, 0.21);
    var shear = -yawC * 0.24;
    var sx = 1 - Math.abs(yawC) * 0.25;
    var sy = 1 - Math.abs(pitchC) * 0.08;
    var cell = this.layout.fallbackCell;

    ctx.save();
    ctx.translate(pose.x, pose.y);
    ctx.rotate(rotation);
    ctx.transform(1, 0, shear, 1, 0, 0);
    ctx.scale(sx, sy);
    ctx.imageSmoothingEnabled = false;
    this._drawFallbackFrame(ctx, sheet, frameA, cell, 1 - mix);
    if (mix > 0.001) this._drawFallbackFrame(ctx, sheet, frameB, cell, mix);
    ctx.restore();
  };


  KeryxHero.prototype._drawVoxelFallbackFrame = function (ctx, sheet, frame, pose, alpha, allowTilt, frameSize) {
    if (alpha <= 0.001) return;
    var f = clamp(Math.floor(frame), 0, sheet.frames - 1);
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    var yawC = allowTilt ? clamp(pose.yaw - K_HOVER.yaw, -0.20, 0.20) : 0;
    var pitchC = allowTilt ? clamp(pose.pitch, -0.26, 0.26) : 0;
    var rollC = allowTilt ? clamp(pose.roll, -0.08, 0.08) : 0;
    var rotation = clamp(rollC + pitchC * 0.95, -0.26, 0.26);
    var shear = -yawC * 0.28;
    var scaleX = 1 - Math.abs(yawC) * 0.28;
    var scaleY = 1 - Math.abs(pitchC) * 0.08;
    ctx.save();
    ctx.translate(pose.x, pose.y);
    if (allowTilt) {
      ctx.rotate(rotation);
      ctx.transform(1, 0, shear, 1, 0, 0);
      ctx.scale(scaleX, scaleY);
    }
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(sheet.img, sx, sy, sheet.frameWidth, sheet.frameHeight,
      -frameSize / 2, -frameSize / 2, frameSize, frameSize);
    ctx.restore();
  };

  KeryxHero.prototype._fallbackVoxelFrameState = function () {
    var st = this.state;
    var fs = { a: 0, b: 0, mix: 0, tiltA: true, tiltB: true };
    if (this.reduced) {
      fs.a = 0; fs.b = 0; fs.mix = 0; fs.tiltA = true; fs.tiltB = false;
    } else if (st === 'PRE_DIVE') {
      fs.a = 0; fs.b = 1; fs.mix = smoothstep(0, 0.14, this.stateTime);
      fs.tiltA = true; fs.tiltB = false;
    } else if (st === 'DIVE_TAP') {
      fs.a = 1; fs.b = 2; fs.mix = smoothstep(0, 0.10, this.stateTime);
      fs.tiltA = false; fs.tiltB = false;
    } else if (st === 'CATCH_RISE' && this.rise) {
      var t = clamp(this.stateTime / this.rise.duration, 0, 1);
      if (t < 0.16) {
        fs.a = 2; fs.b = 3; fs.mix = smoothstep(0, 0.16, t);
        fs.tiltA = false; fs.tiltB = true;
      } else if (t > 0.78) {
        fs.a = 3; fs.b = 0; fs.mix = smoothstep(0.78, 1, t);
        fs.tiltA = true; fs.tiltB = true;
      } else {
        fs.a = 3; fs.b = 3; fs.mix = 0; fs.tiltA = true; fs.tiltB = true;
      }
    }
    return fs;
  };

  KeryxHero.prototype._drawFallbackVoxelBird = function (ctx, pose) {
    var sheet = this.art && this.art.kerk;
    if (!sheet) return;
    var fs = this._fallbackVoxelFrameState();
    var frameSize = (sheet.frameWidth / K_FALLBACK_UNITS) * this.layout.birdScale;
    this._drawVoxelFallbackFrame(ctx, sheet, fs.a, pose, 1 - fs.mix, fs.tiltA, frameSize);
    if (fs.mix > 0.001) this._drawVoxelFallbackFrame(ctx, sheet, fs.b, pose, fs.mix, fs.tiltB, frameSize);
  };

  /* The 2.5D fallback reaches its fish using the pre-rendered frame's own beak
     anchor rather than the WebGL-only skeleton, so a 2D fallback still visibly
     carries the caught code fish. */
  KeryxHero.prototype._fallbackBeakScreenPoint = function (pose) {
    var fs = this._fallbackVoxelFrameState();
    var scale = this.layout.birdScale;
    var neutral = { yaw: Math.PI };
    var preOff = kBeakOffset(K_PRE_DIVE, scale);
    var diveOff = kBeakOffset(K_DIVE, scale);
    var neutralOff = kBeakOffset(neutral, scale);
    var catchOff = kBeakOffset(K_CATCH, scale);
    function pointFor(frame, allowTilt) {
      var off;
      if (frame === 1) off = preOff;
      else if (frame === 2) off = diveOff;
      else if (frame === 3) off = catchOff;
      else off = neutralOff;
      var bx = off.x;
      var by = -off.y;
      if (!allowTilt) return { x: pose.x + bx, y: pose.y + by };
      var yawC = clamp(pose.yaw - K_HOVER.yaw, -0.20, 0.20);
      var pitchC = clamp(pose.pitch, -0.26, 0.26);
      var rollC = clamp(pose.roll, -0.08, 0.08);
      var rotation = clamp(rollC + pitchC * 0.95, -0.26, 0.26);
      var shear = -yawC * 0.28;
      var sx = 1 - Math.abs(yawC) * 0.28;
      var sy = 1 - Math.abs(pitchC) * 0.08;
      var x = bx * sx;
      var y = by * sy;
      x += shear * y;
      var rx = x * Math.cos(rotation) - y * Math.sin(rotation);
      var ry = x * Math.sin(rotation) + y * Math.cos(rotation);
      return { x: pose.x + rx, y: pose.y + ry };
    }
    var pa = pointFor(fs.a, fs.tiltA);
    var pb = pointFor(fs.b, fs.tiltB);
    return { x: lerp(pa.x, pb.x, fs.mix), y: lerp(pa.y, pb.y, fs.mix) };
  };

  KeryxHero.prototype._drawFishAbove = function (ctx) {
    var f = this.fish;
    if (!f || !f.active || !f.above) return;
    var img = (this.art && this.art.fish) || this.fallbackFish;
    if (!img) return;
    var tip;
    if (this.kerk3d && !this.reduced) {
      tip = this._beakScreenPoint();
    } else if (this.art && this.art.kerk) {
      tip = this._fallbackBeakScreenPoint(this._buildPose());
    } else {
      tip = this._beakScreenPoint();
    }
    var width = this.layout.fishW * 0.88;
    var iw = img.naturalWidth || img.width;
    var ih = img.naturalHeight || img.height;
    var height = width * ih / iw;
    ctx.save();
    ctx.globalAlpha = f.alpha;
    ctx.translate(tip.x - width * 0.04, tip.y + width * 0.10);
    ctx.rotate(-0.18 + Math.sin(f.age * 2.2) * 0.03);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(img, -width / 2, -height / 2, width, height);
    ctx.restore();
  };

  KeryxHero.prototype._drawSplashParticles = function (ctx) {
    if (!this.splash.length) return;
    ctx.save();
    for (var i = 0; i < this.splash.length; i += 1) {
      var p = this.splash[i];
      var t = clamp01(p.age / p.life);
      var a = Math.pow(1 - t, 0.8);
      ctx.globalAlpha = 0.94 * a;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.ellipse(p.x, p.y, p.size, p.size * 0.75, 0, 0, TAU);
      ctx.fill();
    }
    ctx.restore();
  };

  /* ------------------------------------------------------------------------
     Idle singing: small pixel music notes when Kerk is left alone
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._songNoteSprites = function () {
    if (this.songSpriteCache) return this.songSpriteCache;
    var cache = {};
    var colors = [this.palette.gold, this.palette.cyan];
    var cell = 4;
    for (var glyph in SONG_PATTERNS) {
      if (!Object.prototype.hasOwnProperty.call(SONG_PATTERNS, glyph)) continue;
      var rows = SONG_PATTERNS[glyph];
      for (var ci = 0; ci < colors.length; ci += 1) {
        var color = colors[ci];
        var canvas = createCanvas(rows[0].length * cell, rows.length * cell);
        var c = canvas.getContext('2d');
        c.clearRect(0, 0, canvas.width, canvas.height);
        c.fillStyle = color;
        for (var r = 0; r < rows.length; r += 1) {
          var row = rows[r];
          for (var x = 0; x < row.length; x += 1) {
            if (row.charAt(x) === '#') c.fillRect(x * cell, r * cell, cell, cell);
          }
        }
        cache[glyph + ':' + color] = canvas;
      }
    }
    this.songSpriteCache = cache;
    return cache;
  };

  KeryxHero.prototype._spawnSongNote = function () {
    var cfg = this.config;
    var tip = this._beakScreenPoint();
    var w = this.width;
    var h = this.height;
    var glyphs = ['eighth', 'eighth', 'beamed', 'eighth', 'beamed', 'quarter'];
    var glyph = glyphs[Math.min(glyphs.length - 1, Math.floor(this.rand() * glyphs.length))];
    var color = this.rand() < 0.56 ? this.palette.gold : this.palette.cyan;
    var life = Math.max(0.8, (Number(cfg.songLife) || 2100) / 1000) * (0.82 + this.rand() * 0.38);
    this.song.notes.push({
      glyph: glyph,
      color: color,
      age: 0,
      life: life,
      x: tip.x - w * 0.003 + (this.rand() - 0.35) * w * 0.014,
      y: tip.y - h * 0.008 - this.rand() * h * 0.015,
      vx: (this.rand() - 0.50) * w * 0.009,
      vy: -h * (0.017 + this.rand() * 0.011),
      rot: (this.rand() - 0.5) * 0.30,
      phase: this.rand() * Math.PI * 2,
      sway: (this.narrow ? w * 0.003 : w * 0.008) * (0.6 + this.rand() * 0.6),
      scale: (this.narrow ? 0.50 : 0.66) * (0.82 + this.rand() * 0.42)
    });
  };

  KeryxHero.prototype._updateSong = function (dt) {
    var s = this.song;
    if (!s) return;
    var i;
    for (i = s.notes.length - 1; i >= 0; i -= 1) {
      var n = s.notes[i];
      n.age += dt;
      n.x += n.vx * dt;
      n.y += n.vy * dt;
      if (n.age >= n.life) s.notes.splice(i, 1);
    }
    var cfg = this.config;
    if (cfg.song === false || this.reduced) {
      s.notes.length = 0;
      s.left = 0;
      s.nextNoteAt = 0;
      s.nextPhraseAt = 0;
      return;
    }
    var delay = Math.max(0, Number(cfg.songDelay) || 0) / 1000;
    var quiet = this.state === 'IDLE_HOVER' && this._canInteract() && !this.pointerDown && this.idleTimer >= delay;
    if (!quiet) {
      s.notes.length = 0;
      s.left = 0;
      s.nextNoteAt = 0;
      s.nextPhraseAt = 0;
      return;
    }
    if (!s.nextPhraseAt) s.nextPhraseAt = this.time;
    if (s.left <= 0 && this.time >= s.nextPhraseAt) {
      s.left = Math.max(1, Math.round(Number(cfg.songCount) || 4));
      s.nextPhraseAt = this.time + Math.max(1.2, Number(cfg.songPeriod) || 5600) / 1000;
      s.nextNoteAt = this.time;
    }
    if (s.left > 0 && this.time >= s.nextNoteAt) {
      this._spawnSongNote();
      s.left -= 1;
      s.nextNoteAt = this.time + 0.24 + this.rand() * 0.18;
    }
  };

  KeryxHero.prototype._drawSongNotes = function (ctx) {
    var s = this.song;
    if (!s || !s.notes.length) return;
    var sprites = this._songNoteSprites();
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    for (var i = 0; i < s.notes.length; i += 1) {
      var n = s.notes[i];
      var t = n.age / n.life;
      var fade = smoothstep(0, 0.12, t) * (1 - smoothstep(0.69, 1, t));
      if (fade <= 0.01) continue;
      var sprite = sprites[n.glyph + ':' + n.color];
      if (!sprite) continue;
      var x = n.x + Math.sin(n.age * 1.6 + n.phase) * n.sway;
      var y = n.y + Math.sin(n.age * 2.1 + n.phase * 1.4) * n.sway * 0.22;
      ctx.save();
      ctx.globalAlpha = fade;
      ctx.translate(x, y);
      ctx.rotate(n.rot + Math.sin(n.age * 1.8 + n.phase) * 0.10);
      var w = sprite.width * n.scale;
      var h = sprite.height * n.scale;
      ctx.shadowColor = n.color;
      ctx.shadowBlur = this.narrow ? 6 : 10;
      ctx.drawImage(sprite, -w / 2, -h / 2, w, h);
      ctx.restore();
    }
    ctx.restore();
  };

  KeryxHero.prototype._drawFx = function (useWebGL, pose) {
    if (!this.fxCtx) return;
    var active3D = !!useWebGL;
    var bloom = active3D && this._bloomActive();
    if (active3D && !this._fxHasContent() && !bloom) return;
    var ctx = this.fxCtx;
    var w = this.width;
    var h = this.height;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, w, h);
    if (bloom && this.birdCanvas) {
      // Restrained screen-space bloom: a soft additive copy of the 3D bird
      // only. Wing rims, throat ring, bill tip and golden nodes carry the glow;
      // it is disabled for the narrow / low-power path.
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = 0.18;
      ctx.filter = 'blur(5px) saturate(1.12) brightness(1.03)';
      ctx.drawImage(this.birdCanvas, 0, 0, w, h);
      ctx.restore();
    }
    if (!active3D) this._drawFallbackBird(ctx, pose);
    this._drawFishAbove(ctx);
    this._drawSplashParticles(ctx);
    this._drawSongNotes(ctx);
  };


  /* ------------------------------------------------------------------------
     Public API + auto mount
     ------------------------------------------------------------------------ */

  KeryxHero.prototype.pause = function () {
    if (!this.ready || this.reduced) return;
    if (this.previewOnly || this.finished) return;
    if (this.userPaused) return;
    this.userPaused = true;
    this._cancelLoop();
    this._updateControls();
    this._draw();
  };

  KeryxHero.prototype.play = function () {
    if (!this.ready || this.reduced) return;
    if (this.previewOnly || this.finished) {
      this._restart(true);
      return;
    }
    if (!this.userPaused) return;
    this.userPaused = false;
    this._updateControls();
    this._schedule();
    this._draw();
  };

  KeryxHero.prototype.replay = function () {
    if (!this.ready || this.reduced) return;
    this._restart(true);
  };

  KeryxHero.prototype.getTime = function () {
    return this.time * 1000;
  };

  KeryxHero.prototype.getState = function () {
    return this.state;
  };

  KeryxHero.prototype.triggerWaterTap = function (x, y) {
    if (!this.ready || this.reduced || !this._canInteract() || !this.layout) return false;
    var water = this.layout.water;
    var target;
    if (typeof x === 'number' && typeof y === 'number') {
      target = this._pointerWaterTarget(x, y, true) || kClampWaterPoint(x, y, water, 0.86);
    } else {
      target = this._defaultTap();
    }
    return this._requestUserTap(target);
  };

  KeryxHero.prototype._fail = function (error) {
    this.el.setAttribute('data-keryx-canvas', 'false');
    this._setRevealed(true);
    this._updateControls();
    if (global.console && global.console.error) {
      global.console.error('[KeryxHero]', error);
    }
  };

  function mount(element, options) {
    if (!element) return null;
    if (instances.has(element)) return instances.get(element);
    var hero = new KeryxHero(element, options || {});
    instances.set(element, hero);
    try {
      hero.init();
    } catch (error) {
      hero._fail(error);
    }
    return hero;
  }

  function getInstance(element) {
    return instances.has(element) ? instances.get(element) : null;
  }

  function autoMount() {
    var config = global.KERYX_HERO_CONFIG || {};
    var sections = doc.querySelectorAll('[data-keryx-hero]');
    for (var i = 0; i < sections.length; i += 1) {
      if (!instances.has(sections[i])) {
        mount(sections[i], config);
      }
    }
  }

  global.KeryxHero = {
    version: VERSION,
    mount: mount,
    getInstance: getInstance,
    defaults: DEFAULTS,
    assets: ASSETS
  };

  if (doc.readyState === 'loading') {
    doc.addEventListener('DOMContentLoaded', autoMount);
  } else {
    autoMount();
  }
})(window);

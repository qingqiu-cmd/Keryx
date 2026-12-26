/* ==========================================================================
   Keryx Hero — Route A 2.5D final / head-only scene
   Static Kerk bust from the supplied art on the right; background, petals and
   water shimmer stay alive; periodic notes leave the beak. The dynamic Kerk
   and code-fish path is kept only as an opt-in legacy mode.

   The uploaded multi-frame sheets are sliced and matted at runtime. Each
   storyboard image has a pure dark background and a watermark at the bottom;
   the loader crops the watermark band, flood-fills the dark background from
   the cell edges, keeps the bird body (including dark feather interiors) and
   trims every frame. No 3D / voxel bird is used here.

   Asset slots and motion parameters are all in DEFAULTS below; override via
   window.KERYX_HERO_CONFIG or KeryxHero.mount(element, options).
   ========================================================================== */
(function (global) {
  'use strict';

  var doc = global.document;
  if (!doc) return;

  var TAU = Math.PI * 2;
  var VERSION = '4.0.0';
  var SCRIPT_URL = doc.currentScript && doc.currentScript.src ? doc.currentScript.src : '';
  var SCRIPT_BASE = '';
  try {
    if (SCRIPT_URL) SCRIPT_BASE = new URL('./', SCRIPT_URL).href;
  } catch (error) {
    SCRIPT_BASE = '';
  }

  var MOBILE_MQ = '(max-width: 760px), (orientation: portrait)';
  var REDUCE_MQ = '(prefers-reduced-motion: reduce)';

  var DEFAULTS = {
    assetBase: '',
    /* The production cover is the static big-head scene: no animated Kerk
       and no code fish. Set headOnly:false to use the previous interactive
       sprites when their full asset set is supplied. */
    headOnly: true,
    assets: {
      sceneBackdrop: 'assets/keryx-night-pond.webp',
      sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
      petalSprite: 'assets/petal-sheet.webp',
      kerkIcon: 'assets/kerk-icon.webp',
      kerkHead: 'assets/kerk-head.webp',
      kerkHero: 'assets/kerk-route-a/hero.jpg',
      turnSheet: 'assets/kerk-route-a/turn-sheet.jpg',
      diveSheet: 'assets/kerk-route-a/dive-sheet.jpg',
      idleSheet: 'assets/kerk-route-a/idle-sheet.jpg',
      notesSheet: 'assets/kerk-route-a/notes.jpg',
      rippleDing: 'assets/kerk-route-a/ripple-ding.jpg',
      codeFishSheet: 'assets/kerk-route-a/code-fish.jpg',
      waterRipplesSheet: 'assets/kerk-route-a/water-ripples.jpg',
      kMark: 'assets/k-mark.svg'
    },
    links: null,
    /* WATER ellipse, as fractions of the full-scene image. A real soft water
       mask (sceneWaterMask) is also loaded; both must agree for fish/effects. */
    water: {
      desktop: { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27 },
      narrow: { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27 }
    },
    /* The tiny Kerk size. The source sheets are high-resolution, so display
       height is deliberately small. */
    kerkHeight: { desktop: 200, narrow: 108 },
    /* Large right-side Kerk bust. Width fractions are of the viewport; the
       rendered height follows the cutout aspect ratio. */
    head: {
      desktop: { width: 0.50, right: 0.04, top: 0.15, maxHeight: 0.72 },
      narrow: { width: 0.95, right: 0.03, top: 0.09, maxHeight: 0.42 },
      fallbackAspect: 1.62,
      beak: { x: 0.63, y: 0.31 },
      noteInterval: 4600,
      noteBurst: 2,
      birdInterval: 4600,
      noteLife: 2.5
    },
    kerkHome: { desktop: { x: 0.705, y: 0.255 }, narrow: { x: 0.53, y: 0.17 } },
    fishHeight: { desktop: 58, narrow: 36 },
    noteHeight: { desktop: 58, narrow: 38 },
    maxFish: 4,
    initialFish: 1,
    fishFollow: { stiffness: 55, damping: 10, spacingX: 20, spacingY: 7 },
    pointer: { yaw: 8, pitch: 5, stiffness: 55, damping: 12 },
    doubleClickMs: 360,
    beakColor: 'black',
    doubleClickDistance: 38,
    singleClickDelay: 250,
    tapMoveTolerance: 10,
    fishHitRadius: 58,
    idleDelay: 6500,
    idleIntervalMin: 3200,
    idleIntervalMax: 5200,
    idleActionDuration: 2000,
    frameFade: 0.17,
    turnDuration: 0.68,
    prepDuration: 0.28,
    tapDuration: 0.20,
    catchDuration: 0.30,
    riseDuration: 0.78,
    returnDuration: 0.34,
    sound: false,
    volume: 0.34,
    waterVolume: 0.12,
    masterVolume: 0.34,
    chirpVolume: 0.70,
    dingVolume: 0.60,
    mutedDefault: true,
    useSynthFallback: true,
    audioAssets: { chirp: '', ding: '', wing: '', drop: '', splash: '', whoosh: '' },
    audioStorageKey: 'keryx.hero.sound',
    maxDpr: 2,
    mobileMaxDpr: 1.5,
    lowPower: 'auto'
  };

  /* Multi-frame storyboard specs. cropBottom removes the watermark band.
     mode=flood preserves dark feather interiors; mode=bright uses a luminance
     matte for glowing notes/ripples. */
  var SHEET_SPECS = {
    kerkHero: { cols: 1, rows: 1, cropBottom: 100, mode: 'flood', reference: 0, targetHeight: 400, beak: true, beakSides: [1] },
    turnSheet: { cols: 4, rows: 1, cropBottom: 100, mode: 'flood', reference: 0, targetHeight: 400, beak: true, beakSides: [1, 0, -1, -1] },
    diveSheet: {
      cols: 4, rows: 1, cropBottom: 100, mode: 'flood', reference: 0, targetHeight: 440, beak: true, beakSides: [-1, -1, -1, -1],
      keepBottomFrames: [2]
    },
    idleSheet: { cols: 4, rows: 1, cropBottom: 100, mode: 'flood', reference: 0, targetHeight: 400, beak: true, beakSides: [-1, -1, -1, -1] },
    notesSheet: { cols: 4, rows: 1, cropBottom: 100, mode: 'bright', lumaLo: 55, lumaHi: 150, chromaLo: 35, chromaHi: 110 },
    rippleDing: { cols: 1, rows: 1, cropBottom: 100, mode: 'bright', lumaLo: 50, lumaHi: 150, chromaLo: 35, chromaHi: 115 },
    codeFishSheet: { cols: 3, rows: 1, cropBottom: 100, mode: 'flood', reference: 0 },
    waterRipplesSheet: { cols: 2, rows: 1, cropBottom: 100, mode: 'bright', lumaLo: 55, lumaHi: 150, chromaLo: 35, chromaHi: 115 }
  };

  /* Normalized anchors (cell space) for the independent code fish held in the
     beak in the dive sheet. The baked-in realistic fish is erased from those
     frames; an independent code-fish sprite is drawn there instead. */
  var DIVE_FISH = {
    2: { x: 0.84, y: 0.76 },
    3: { x: 0.10, y: 0.47 }
  };

  /* Erase boxes for the baked-in fish in dive frames 2 and 3 (normalized cell
     coordinates). They are intentionally generous; the code fish is drawn over
     the same area. */
  var DIVE_FISH_ERASE = {
    2: [{ x0: 0.70, x1: 1.00, y0: 0.62, y1: 0.96 }, { x0: 0.00, x1: 1.00, y0: 0.78, y1: 1.00 }],
    3: [{ x0: 0.00, x1: 0.23, y0: 0.38, y1: 0.60 }]
  };

  function clamp(value, min, max) {
    return value < min ? min : value > max ? max : value;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function easeInOut(t) {
    t = clamp(t, 0, 1);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function easeOut(t) {
    t = clamp(t, 0, 1);
    return 1 - Math.pow(1 - t, 3);
  }

  function smoothstep(a, b, value) {
    var t = clamp((value - a) / (b - a || 1), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function nowMs() {
    return global.performance && global.performance.now ? global.performance.now() : Date.now();
  }

  function makeCanvas(width, height) {
    var canvas = doc.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width));
    canvas.height = Math.max(1, Math.round(height));
    return canvas;
  }

  function mergeDeep(base, over) {
    var out = {};
    var key;
    for (key in base) {
      if (!Object.prototype.hasOwnProperty.call(base, key)) continue;
      out[key] = base[key] && typeof base[key] === 'object' && !Array.isArray(base[key])
        ? mergeDeep(base[key], {})
        : base[key];
    }
    if (!over || typeof over !== 'object') return out;
    for (key in over) {
      if (!Object.prototype.hasOwnProperty.call(over, key)) continue;
      if (over[key] && typeof over[key] === 'object' && !Array.isArray(over[key]) &&
          out[key] && typeof out[key] === 'object' && !Array.isArray(out[key])) {
        out[key] = mergeDeep(out[key], over[key]);
      } else {
        out[key] = over[key];
      }
    }
    return out;
  }

  function resolveSrc(descriptor, base) {
    if (!descriptor) return '';
    var src = descriptor;
    if (typeof descriptor === 'object') src = descriptor.src;
    if (!src) return '';
    if (/^(data:|blob:|https?:)/i.test(src) || src.indexOf('/') === 0) return src;
    if (base) return base.replace(/\/?$/, '/') + src.replace(/^\.\//, '');
    return src;
  }

  function loadImage(descriptor, base) {
    var src = resolveSrc(descriptor, base || SCRIPT_BASE);
    if (!src) return Promise.resolve(null);
    return new Promise(function (resolve) {
      var image = new global.Image();
      if (!/^data:/i.test(src)) image.crossOrigin = 'anonymous';
      image.onload = function () { resolve(image); };
      image.onerror = function () { resolve(null); };
      image.src = src;
    });
  }

  function pointInEllipse(x, y, ellipse) {
    if (!ellipse) return false;
    var dx = (x - ellipse.cx) / ellipse.rx;
    var dy = (y - ellipse.cy) / ellipse.ry;
    return dx * dx + dy * dy <= 1;
  }

  function lumaAt(data, index) {
    return data[index] * 0.2126 + data[index + 1] * 0.7152 + data[index + 2] * 0.0722;
  }

  function matteBright(data, spec) {
    var out = new Uint8Array(data.length / 4);
    var lo = spec.lumaLo == null ? 28 : spec.lumaLo;
    var hi = spec.lumaHi == null ? 115 : spec.lumaHi;
    var clo = spec.chromaLo == null ? 20 : spec.chromaLo;
    var chi = spec.chromaHi == null ? 80 : spec.chromaHi;
    for (var i = 0; i < out.length; i += 1) {
      var p = i * 4;
      var r = data[p];
      var g = data[p + 1];
      var b = data[p + 2];
      var chroma = Math.max(r, g, b) - Math.min(r, g, b);
      var a1 = smoothstep(lo, hi, lumaAt(data, p));
      var a2 = smoothstep(clo, chi, chroma);
      out[i] = Math.round(Math.max(a1, a2) * 255);
    }
    return out;
  }

  function paintBeak(data, mask, w, h, colorValue, side, maxLength) {
    var n = w * h;
    var fg = 0;
    var i;
    for (i = 0; i < n; i += 1) if (mask[i] > 8) fg += 1;
    if (fg < 200) return;
    var target;
    if (typeof colorValue === 'string' && /^#[0-9a-f]{6}$/i.test(colorValue)) {
      target = [parseInt(colorValue.slice(1, 3), 16), parseInt(colorValue.slice(3, 5), 16), parseInt(colorValue.slice(5, 7), 16)];
    } else if (colorValue === 'yellow') {
      target = [255, 213, 37];
    } else {
      target = [11, 15, 18];
    }

    var warm = new Uint8Array(n);
    for (i = 0; i < n; i += 1) {
      if (mask[i] <= 8) continue;
      var p = i * 4;
      var r = data[p];
      var g = data[p + 1];
      var b = data[p + 2];
      var luma = r * 0.2126 + g * 0.7152 + b * 0.0722;
      if (r > 112 && g > 64 && r > b + 18 && luma > 80) warm[i] = 1;
    }

    /* Label the warm regions. The belly is a large warm component; the beak
       glint is a tiny warm component which touches the dark neutral beak. */
    var labels = new Int32Array(n);
    var comps = [];
    var stack = new Int32Array(n);
    var next = 0;
    for (var start = 0; start < n; start += 1) {
      if (!warm[start] || labels[start]) continue;
      next += 1;
      var sp = 0;
      stack[sp] = start;
      sp += 1;
      labels[start] = next;
      var indices = [];
      var maxLuma = 0;
      while (sp > 0) {
        sp -= 1;
        var cur = stack[sp];
        indices.push(cur);
        var q = cur * 4;
        var l = data[q] * 0.2126 + data[q + 1] * 0.7152 + data[q + 2] * 0.0722;
        if (l > maxLuma) maxLuma = l;
        var cx = cur % w;
        var cy = (cur / w) | 0;
        for (var oy = -1; oy <= 1; oy += 1) {
          for (var ox = -1; ox <= 1; ox += 1) {
            if (!ox && !oy) continue;
            var nx = cx + ox;
            var ny = cy + oy;
            if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
            var ni = ny * w + nx;
            if (!warm[ni] || labels[ni]) continue;
            labels[ni] = next;
            stack[sp] = ni;
            sp += 1;
          }
        }
      }
      comps.push({ label: next, area: indices.length, indices: indices, maxLuma: maxLuma });
    }

    /* The beak is the warm protrusion at the facing side of the silhouette.
       Pick that warm component; the belly and chest are interior components. */
    if (side === 0) return;
    var candidates = [];
    var maxCandidate = Math.max(80, fg * 0.06);
    for (var ci2 = 0; ci2 < comps.length; ci2 += 1) {
      var cp = comps[ci2];
      if (cp.area > maxCandidate || cp.maxLuma < 125) continue;
      var cxs = 0;
      var cys = 0;
      for (var cj = 0; cj < cp.indices.length; cj += 1) {
        cxs += cp.indices[cj] % w;
        cys += ((cp.indices[cj] / w) | 0);
      }
      cp.centerX = cxs / cp.indices.length;
      cp.centerY = cys / cp.indices.length;
      candidates.push(cp);
    }
    if (!candidates.length) return;
    var chosen = null;
    for (var ck = 0; ck < candidates.length; ck += 1) {
      var cand = candidates[ck];
      if (!chosen) { chosen = cand; continue; }
      if (side > 0 ? cand.centerX > chosen.centerX : cand.centerX < chosen.centerX) chosen = cand;
    }
    if (!chosen) return;

    var fgX = 0;
    var fgY = 0;
    for (var fi = 0; fi < n; fi += 1) {
      if (mask[fi] > 8) { fgX += fi % w; fgY += ((fi / w) | 0); }
    }
    fgX /= fg;
    fgY /= fg;
    var axisX = fgX - chosen.centerX;
    var axisY = fgY - chosen.centerY;
    var axisLen = Math.sqrt(axisX * axisX + axisY * axisY) || 1;
    axisX /= axisLen;
    axisY /= axisLen;
    var maxDist = maxLength || Math.max(w, h) * 0.26;
    var tipX = chosen.centerX;
    var tipY = chosen.centerY;
    var farthest = -1;
    for (var ti = 0; ti < chosen.indices.length; ti += 1) {
      var tidx = chosen.indices[ti];
      var tx = tidx % w;
      var ty = (tidx / w) | 0;
      var tdist = Math.sqrt((tx - fgX) * (tx - fgX) + (ty - fgY) * (ty - fgY));
      if (tdist > farthest) {
        farthest = tdist;
        tipX = tx;
        tipY = ty;
      }
    }
    var axisX = fgX - tipX;
    var axisY = fgY - tipY;
    var axisLen = Math.sqrt(axisX * axisX + axisY * axisY) || 1;
    axisX /= axisLen;
    axisY /= axisLen;

    /* Seed from dark beak pixels touching the glow, then flood only the dark
       neutral beak. Do not flood the glow component itself: the glow blob is
       what made the previous tip look like a black ball. */
    var beam = new Uint8Array(n);
    var queue = new Int32Array(n);
    var head = 0;
    var tail = 0;
    var warmSet = {};
    for (var wi = 0; wi < chosen.indices.length; wi += 1) warmSet[chosen.indices[wi]] = 1;
    function trySeed(ni) {
      if (beam[ni] || mask[ni] <= 8 || warm[ni]) return;
      var pp = ni * 4;
      var rr = data[pp];
      var gg = data[pp + 1];
      var bb = data[pp + 2];
      var luma2 = rr * 0.2126 + gg * 0.7152 + bb * 0.0722;
      var chroma2 = Math.max(rr, gg, bb) - Math.min(rr, gg, bb);
      if (chroma2 >= 28 || luma2 >= 112) return;
      var sx = ni % w;
      var sy = (ni / w) | 0;
      var ddx = sx - tipX;
      var ddy = sy - tipY;
      var along = ddx * axisX + ddy * axisY;
      var perp = Math.abs(ddx * axisY - ddy * axisX);
      if (along < -2 || along > maxDist || perp > along * 0.28 + 5) return;
      beam[ni] = 1;
      queue[tail] = ni;
      tail += 1;
    }
    for (var ci2 = 0; ci2 < chosen.indices.length; ci2 += 1) {
      var seedIdx = chosen.indices[ci2];
      var seedX = seedIdx % w;
      var seedY = (seedIdx / w) | 0;
      for (var sy2 = -2; sy2 <= 2; sy2 += 1) {
        for (var sx2 = -2; sx2 <= 2; sx2 += 1) {
          var nx2 = seedX + sx2;
          var ny2 = seedY + sy2;
          if (nx2 < 0 || nx2 >= w || ny2 < 0 || ny2 >= h) continue;
          trySeed(ny2 * w + nx2);
        }
      }
    }
    while (head < tail) {
      var cur3 = queue[head];
      head += 1;
      var cx3 = cur3 % w;
      var cy3 = (cur3 / w) | 0;
      for (var oy3 = -1; oy3 <= 1; oy3 += 1) {
        for (var ox3 = -1; ox3 <= 1; ox3 += 1) {
          if (!ox3 && !oy3) continue;
          var nx3 = cx3 + ox3;
          var ny3 = cy3 + oy3;
          if (nx3 < 0 || nx3 >= w || ny3 < 0 || ny3 >= h) continue;
          var nidx3 = ny3 * w + nx3;
          if (beam[nidx3] || mask[nidx3] <= 8 || warm[nidx3]) continue;
          var p3 = nidx3 * 4;
          var r3 = data[p3];
          var g3 = data[p3 + 1];
          var b3 = data[p3 + 2];
          var luma3 = r3 * 0.2126 + g3 * 0.7152 + b3 * 0.0722;
          var chroma3 = Math.max(r3, g3, b3) - Math.min(r3, g3, b3);
          if (chroma3 >= 28 || luma3 >= 112) continue;
          var ddx3 = nx3 - tipX;
          var ddy3 = ny3 - tipY;
          var along3 = ddx3 * axisX + ddy3 * axisY;
          var perp3 = Math.abs(ddx3 * axisY - ddy3 * axisX);
          if (along3 < -2 || along3 > maxDist || perp3 > along3 * 0.28 + 5) continue;
          beam[nidx3] = 1;
          queue[tail] = nidx3;
          tail += 1;
        }
      }
    }
    if (tail < 80) return;

    /* Erase the golden glow component and its hot core; paint only the
       ordinary tapered dark beak to matte black. */
    var clearRadius = maxDist * 0.6;
    for (var wi2 = 0; wi2 < chosen.indices.length; wi2 += 1) {
      mask[chosen.indices[wi2]] = 0;
    }
    for (var oy4 = 0; oy4 < h; oy4 += 1) {
      for (var ox4 = 0; ox4 < w; ox4 += 1) {
        var ii = oy4 * w + ox4;
        if (mask[ii] <= 8 || beam[ii]) continue;
        var ex = ox4 - tipX;
        var ey = oy4 - tipY;
        if (ex * ex + ey * ey > clearRadius * clearRadius) continue;
        var pp4 = ii * 4;
        var ll = data[pp4] * 0.2126 + data[pp4 + 1] * 0.7152 + data[pp4 + 2] * 0.0722;
        if (warm[ii] || ll > 150) mask[ii] = 0;
      }
    }
    for (var bi2 = 0; bi2 < n; bi2 += 1) {
      if (!beam[bi2]) continue;
      var dp = bi2 * 4;
      data[dp] = target[0];
      data[dp + 1] = target[1];
      data[dp + 2] = target[2];
    }
    return;
  }

  /* Cut one equal-width storyboard cell. For flood mode we flood the dark
     background from the cell border: this keeps dark wing interiors and drops
     the dark rectangular matte. The selected foreground is then component
     labelled so neighbouring-cell fragments and baked notes can be dropped. */
  function cutCell(imageData, spec, frameIndex) {
    var w = imageData.width;
    var h = imageData.height;
    var data = imageData.data;
    var n = w * h;
    var mask;

    if (spec.mode === 'bright') {
      mask = matteBright(data, spec);
    } else {
      var threshold = spec.lumaThreshold == null ? 31 : spec.lumaThreshold;
      var dark = new Uint8Array(n);
      for (var i = 0; i < n; i += 1) {
        dark[i] = lumaAt(data, i * 4) < threshold ? 1 : 0;
      }
      var outside = new Uint8Array(n);
      var queue = new Int32Array(n);
      var head = 0;
      var tail = 0;
      function push(index) {
        if (!outside[index] && dark[index]) {
          outside[index] = 1;
          queue[tail] = index;
          tail += 1;
        }
      }
      var x;
      var y;
      for (x = 0; x < w; x += 1) {
        push(x);
        push((h - 1) * w + x);
      }
      for (y = 0; y < h; y += 1) {
        push(y * w);
        push(y * w + w - 1);
      }
      while (head < tail) {
        var idx = queue[head];
        head += 1;
        var cx = idx % w;
        var cy = (idx / w) | 0;
        if (cx > 0) push(idx - 1);
        if (cx < w - 1) push(idx + 1);
        if (cy > 0) push(idx - w);
        if (cy < h - 1) push(idx + w);
      }

      /* label foreground components (8-connected) */
      var labels = new Int32Array(n);
      var stack = new Int32Array(n);
      var components = [];
      var nextLabel = 0;
      for (var start = 0; start < n; start += 1) {
        if (outside[start] || labels[start]) continue;
        nextLabel += 1;
        var sp = 0;
        stack[sp] = start;
        sp += 1;
        labels[start] = nextLabel;
        var area = 0;
        var bx0 = w;
        var by0 = h;
        var bx1 = 0;
        var by1 = 0;
        while (sp > 0) {
          sp -= 1;
          var cur = stack[sp];
          area += 1;
          var px = cur % w;
          var py = (cur / w) | 0;
          if (px < bx0) bx0 = px;
          if (px > bx1) bx1 = px;
          if (py < by0) by0 = py;
          if (py > by1) by1 = py;
          var ox;
          var oy;
          for (oy = -1; oy <= 1; oy += 1) {
            for (ox = -1; ox <= 1; ox += 1) {
              if (!ox && !oy) continue;
              var nx = px + ox;
              var ny = py + oy;
              if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
              var ni = ny * w + nx;
              if (outside[ni] || labels[ni]) continue;
              labels[ni] = nextLabel;
              stack[sp] = ni;
              sp += 1;
            }
          }
        }
        components.push({ label: nextLabel, area: area, x0: bx0, y0: by0, x1: bx1, y1: by1 });
      }

      var keep = {};
      if (spec.keep === 'all') {
        for (var ci = 0; ci < components.length; ci += 1) keep[components[ci].label] = true;
      } else {
        var largest = null;
        for (var cj = 0; cj < components.length; cj += 1) {
          if (!largest || components[cj].area > largest.area) largest = components[cj];
        }
        if (largest) keep[largest.label] = true;
        var keepBottom = spec.keepBottomFrames && spec.keepBottomFrames.indexOf(frameIndex) >= 0;
        if (keepBottom) {
          for (var ck = 0; ck < components.length; ck += 1) {
            var comp = components[ck];
            if (comp.label === (largest && largest.label)) continue;
            if (comp.area > 120 && comp.y0 > h * 0.55) keep[comp.label] = true;
          }
        }
      }
      mask = new Uint8Array(n);
      for (var mi = 0; mi < n; mi += 1) {
        if (labels[mi] && keep[labels[mi]]) mask[mi] = 255;
      }
    }

    /* remove baked-in fish from the dive catch/rise frames */
    if (spec.erase && spec.erase.length) {
      var boxes = spec.erase;
      for (var bi = 0; bi < boxes.length; bi += 1) {
        var box = boxes[bi];
        var ex0 = Math.max(0, Math.floor(box.x0 * w));
        var ex1 = Math.min(w, Math.ceil(box.x1 * w));
        var ey0 = Math.max(0, Math.floor(box.y0 * h));
        var ey1 = Math.min(h, Math.ceil(box.y1 * h));
        for (var ey = ey0; ey < ey1; ey += 1) {
          for (var ex = ex0; ex < ex1; ex += 1) {
            mask[ey * w + ex] = 0;
          }
        }
      }
    }

    if (spec.beak && mask) {
      paintBeak(data, mask, w, h, spec.beakColor, spec.beakSide, spec.beakLength);
    }

    /* trim to the opaque bbox with a glow-safe pad */
    var pad = spec.pad == null ? 12 : spec.pad;
    var minX = w;
    var minY = h;
    var maxX = -1;
    var maxY = -1;
    for (var yy = 0; yy < h; yy += 1) {
      for (var xx = 0; xx < w; xx += 1) {
        if (mask[yy * w + xx] > 8) {
          if (xx < minX) minX = xx;
          if (xx > maxX) maxX = xx;
          if (yy < minY) minY = yy;
          if (yy > maxY) maxY = yy;
        }
      }
    }
    if (maxX < 0) return null;
    var sx0 = Math.max(0, minX - pad);
    var sy0 = Math.max(0, minY - pad);
    var sx1 = Math.min(w, maxX + 1 + pad);
    var sy1 = Math.min(h, maxY + 1 + pad);
    var cw = sx1 - sx0;
    var ch = sy1 - sy0;
    var canvas = makeCanvas(cw, ch);
    var cctx = canvas.getContext('2d');
    var out = cctx.createImageData(cw, ch);
    var od = out.data;
    for (var ry = 0; ry < ch; ry += 1) {
      for (var rx = 0; rx < cw; rx += 1) {
        var srcIndex = ((sy0 + ry) * w + (sx0 + rx)) * 4;
        var dstIndex = (ry * cw + rx) * 4;
        od[dstIndex] = data[srcIndex];
        od[dstIndex + 1] = data[srcIndex + 1];
        od[dstIndex + 2] = data[srcIndex + 2];
        od[dstIndex + 3] = mask[(sy0 + ry) * w + (sx0 + rx)];
      }
    }
    cctx.putImageData(out, 0, 0);
    return {
      canvas: canvas,
      w: cw,
      h: ch,
      cellW: w,
      cellH: h,
      bx0: sx0,
      by0: sy0,
      bx1: sx1,
      by1: sy1
    };
  }

  function processSheet(image, spec, erase) {
    var cols = Math.max(1, spec.cols || 1);
    var rows = Math.max(1, spec.rows || 1);
    var cropBottom = spec.cropBottom || 0;
    var sourceW = image.naturalWidth || image.width;
    var sourceH = image.naturalHeight || image.height;
    var usableH = Math.max(1, sourceH - cropBottom);
    var cellW = sourceW / cols;
    var cellH = usableH / rows;
    var frames = [];
    var canvas = makeCanvas(sourceW, sourceH);
    var ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, 0);
    for (var i = 0; i < cols * rows; i += 1) {
      var col = i % cols;
      var row = (i / cols) | 0;
      var sx = Math.round(col * cellW);
      var sy = Math.round(row * cellH);
      var sw = Math.max(1, Math.min(sourceW - sx, Math.round((col + 1) * cellW) - sx));
      var sh = Math.max(1, Math.min(usableH - sy, Math.round((row + 1) * cellH) - sy));
      var cell = ctx.getImageData(sx, sy, sw, sh);
      var frameSpec = {
        mode: spec.mode,
        keep: spec.keep,
        lumaThreshold: spec.lumaThreshold,
        lumaLo: spec.lumaLo,
        lumaHi: spec.lumaHi,
        chromaLo: spec.chromaLo,
        chromaHi: spec.chromaHi,
        keepBottomFrames: spec.keepBottomFrames,
        erase: erase && erase[i] ? erase[i] : null,
        beak: spec.beak,
        beakColor: spec.beakColor,
        beakSide: spec.beakSides ? spec.beakSides[i] : spec.beakSide,
        pad: spec.pad
      };
      var frame = cutCell(cell, frameSpec, i);
      if (frame) {
        frame.index = i;
        frames.push(frame);
      }
    }
    return frames;
  }

  function makePetalSheet(image) {
    if (!image) return null;
    return {
      img: image,
      frames: 8,
      cols: 8,
      rows: 1,
      frameWidth: (image.naturalWidth || image.width) / 8,
      frameHeight: image.naturalHeight || image.height
    };
  }

  function KeryxHero(element, options) {
    this.el = element;
    this.config = mergeDeep(DEFAULTS, options || {});
    this.duration = 0;
    this.ready = false;
    this.begun = false;
    this.playing = true;
    this.paused = false;
    this.reduced = false;
    this.userPaused = false;
    this.inView = true;
    this.visible = !doc.hidden;
    this.previewOnly = false;
    this.source = 'render';
    this.time = 0;
    this.lastFrame = 0;
    this.width = 1;
    this.height = 1;
    this.dpr = 1;
    this.narrow = false;
    this.audioCtx = null;
    this._audioMaster = null;
    this._audioUnlocked = false;
    this.focused = true;
    this._waterGain = null;
    this._waterGain2 = null;
    this._waterGain3 = null;
    this._waterLfo = null;
    this._waterLfo2 = null;
    this._waterSources = [];
    this._waterActive = false;
    this._waterNextBubbleAt = 0;
    this.soundOn = this.config.sound === true;
    this.bound = [];
    this.images = {};
    this.sheets = {};
    this.art = {};
    this.petals = [];
    this.fish = [];
    this.notes = [];
    this.ripples = [];
    this.bubbles = [];
    this.splashes = [];
    this.checks = [];
    this.pendingSingle = null;
    this.lastTap = null;
    this.tap = null;
    this.pointer = { x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0, screenX: 0, screenY: 0 };
    this.kerk = null;
    this.idleTimer = 0;
    this.nextIdleAt = 0;
    this.idleAction = null;
    this.nextIdleAt = 0;
    this.home = { x: 0.705, y: 0.255 };
    this.water = null;
    this.sceneRect = { x: 0, y: 0, w: 1, h: 1 };
    this.sceneMaskSample = null;
    this.petalAccum = 0;
    this.lastTimestamp = 0;
    this.frameCount = 0;
    this.state = 'IDLE';
    this.tapSerial = 0;
    this.resizeBound = null;

    this.canvas = element.querySelector('.keryx-hero__canvas');
    this.birdCanvas = element.querySelector('.keryx-hero__bird-canvas');
    this.fxCanvas = element.querySelector('.keryx-hero__fx-canvas');
    this.content = element.querySelector('.keryx-hero__content');
    this.pauseButton = element.querySelector('[data-keryx-pause]');
    this.replayButton = element.querySelector('[data-keryx-replay]');
    this.soundButton = element.querySelector('[data-keryx-sound]');
    this.pauseLabel = element.querySelector('[data-keryx-pause-label]');
    this.soundLabel = element.querySelector('[data-keryx-sound-label]');
    this.ctaLinks = Array.prototype.slice.call(element.querySelectorAll('[data-keryx-cta], [data-keryx-link]'));
    this.ctx = this.canvas ? this.canvas.getContext('2d') : null;
    this.fxCtx = this.fxCanvas ? this.fxCanvas.getContext('2d') : null;
    this.mobileMq = global.matchMedia ? global.matchMedia(MOBILE_MQ) : null;
    this.reducedMq = global.matchMedia ? global.matchMedia(REDUCE_MQ) : null;
    this.narrow = this.mobileMq ? this.mobileMq.matches : false;
    this.reduced = this.config.reducedMotion === 'static' || (this.reducedMq ? this.reducedMq.matches : false);
    this.highDpr = Math.min(global.devicePixelRatio || 1, this.narrow ? this.config.mobileMaxDpr : this.config.maxDpr);
    this.focused = true;
    var storedSound = null;
    try {
      if (global.localStorage) storedSound = global.localStorage.getItem(this.config.audioStorageKey || 'keryx.hero.sound');
    } catch (error) {
      storedSound = null;
    }
    if (storedSound === 'on') this.soundOn = true;
    else if (storedSound === 'off') this.soundOn = false;
    else this.soundOn = this.config.mutedDefault === false;
    if (this.reduced) this.soundOn = false;
    this.state = this.reduced ? 'REDUCED' : 'IDLE';
    this.el.setAttribute('data-keryx-route', '25d');
    this.el.setAttribute('data-keryx-sound', 'off');
    this.el.setAttribute('data-keryx-revealed', 'false');
  }

  KeryxHero.prototype._applyLinks = function () {
    var links = this.config.links;
    if (!links) return;
    for (var i = 0; i < this.ctaLinks.length; i += 1) {
      var link = this.ctaLinks[i];
      var key = link.getAttribute('data-keryx-cta') || link.getAttribute('data-keryx-link');
      if (key && typeof links[key] === 'string' && links[key]) link.setAttribute('href', links[key]);
    }
  };

  KeryxHero.prototype._setRevealed = function (value) {
    this.el.setAttribute('data-keryx-revealed', value ? 'true' : 'false');
  };

  KeryxHero.prototype._setSoundUI = function () {
    var on = this.soundOn;
    this.el.setAttribute('data-keryx-sound', on ? 'on' : 'off');
    if (this.soundButton) {
      this.soundButton.setAttribute('aria-pressed', on ? 'true' : 'false');
      this.soundButton.setAttribute('aria-label', on ? '关闭 Keryx 声音' : '开启 Keryx 声音');
      this.soundButton.setAttribute('title', on ? '关闭 Keryx 声音' : '开启 Keryx 声音');
    }
    if (this.soundLabel) this.soundLabel.textContent = on ? 'Sound' : 'Sound';
  };

  KeryxHero.prototype._setPlayingUI = function () {
    if (!this.el) return;
    this.el.setAttribute('data-keryx-playing', this.playing ? 'true' : 'false');
    if (this.pauseButton) {
      this.pauseButton.setAttribute('aria-label', this.playing ? 'Pause animation' : 'Resume animation');
      this.pauseButton.setAttribute('title', this.playing ? 'Pause animation' : 'Resume animation');
    }
    if (this.pauseLabel) this.pauseLabel.textContent = this.playing ? 'Pause' : 'Resume';
  };

  KeryxHero.prototype._canInteract = function () {
    if (this.config.headOnly) return false;
    return !!(this.ready && !this.paused && !this.reduced && this.inView && this.visible);
  };

  KeryxHero.prototype._listenersActive = function () {
    return this.playing && !this.paused && this.inView && this.visible;
  };

  KeryxHero.prototype._bind = function (target, type, handler, options) {
    target.addEventListener(type, handler, options);
    this.bound.push([target, type, handler, options]);
  };

  KeryxHero.prototype._bindEvents = function () {
    var self = this;
    this._bind(global, 'resize', function () { self._resize(false); }, { passive: true });
    this._bind(doc, 'visibilitychange', function () { self._onVisibility(); }, { passive: true });
    if (typeof global.ResizeObserver === 'function') {
      this.resizeObserver = new global.ResizeObserver(function () { self._resize(false); });
      this.resizeObserver.observe(this.el);
    }
    if (typeof global.IntersectionObserver === 'function') {
      this.intersectionObserver = new global.IntersectionObserver(function (entries) {
        var entry = entries[entries.length - 1];
        self.inView = !!entry.isIntersecting;
        if (!self.inView) self._stopLoop();
        else self._startLoop();
        self._syncAmbience();
      }, { threshold: 0.03 });
      this.intersectionObserver.observe(this.el);
    }
    if (this.mobileMq) {
      if (this.mobileMq.addEventListener) this.mobileMq.addEventListener('change', function () { self._onMediaChange(); });
      else if (this.mobileMq.addListener) this.mobileMq.addListener(function () { self._onMediaChange(); });
    }
    if (this.reducedMq) {
      if (this.reducedMq.addEventListener) this.reducedMq.addEventListener('change', function () { self._onReducedChange(); });
      else if (this.reducedMq.addListener) this.reducedMq.addListener(function () { self._onReducedChange(); });
    }
    if (this.pauseButton) this._bind(this.pauseButton, 'click', function () { self._togglePause(); });
    if (this.replayButton) this._bind(this.replayButton, 'click', function () { self._replay(); });
    if (this.soundButton) this._bind(this.soundButton, 'click', function () { self._toggleSound(); });
    this._bind(this.el, 'pointerdown', function (e) { self._onPointerDown(e); }, { passive: true });
    this._bind(this.el, 'pointermove', function (e) { self._onPointerMove(e); }, { passive: true });
    this._bind(this.el, 'pointerleave', function () { self._onPointerLeave(); }, { passive: true });
    this._bind(this.el, 'pointercancel', function () { self._onPointerCancel(); }, { passive: true });
    this._bind(global, 'pointerup', function (e) { self._onPointerUp(e); }, { passive: true });
    this._bind(global, 'pointerdown', function (e) { self.focused = true; self._unlockAudio(e); }, { passive: true });
    this._bind(global, 'keydown', function (e) { self.focused = true; self._unlockAudio(e); }, { passive: true });
    this._bind(global, 'touchstart', function (e) { self.focused = true; self._unlockAudio(e); }, { passive: true });
    this._bind(global, 'blur', function () { self.focused = false; self._syncAmbience(); }, { passive: true });
    this._bind(global, 'focus', function () { self.focused = true; self._syncAmbience(); }, { passive: true });
  };

  KeryxHero.prototype._isUI = function (target) {
    return !!(target && target.closest && target.closest(
      '.keryx-hero__content, .keryx-hero__controls, a, button, input, select, textarea'
    ));
  };

  KeryxHero.prototype._onMediaChange = function () {
    this.narrow = this.mobileMq ? this.mobileMq.matches : false;
    this._resize(false);
  };

  KeryxHero.prototype._onReducedChange = function () {
    this.reduced = this.config.reducedMotion === 'static' || (this.reducedMq ? this.reducedMq.matches : false);
    if (this.config.headOnly) {
      if (this.reduced) {
        this._setState('REDUCED');
        this._stopLoop();
        this._draw();
        this._syncAmbience();
      } else {
        this._setState('HEAD');
        this.headNextNoteAt = this.time + 1.8;
        this.birdNextAt = this.time + 1.8;
        this._startLoop();
        this._syncAmbience();
      }
      return;
    }
    if (this.reduced) {
      this._setState(this.state === 'IDLE' ? 'REDUCED' : this.state);
      this._stopLoop();
      this._draw();
    } else if (this.state === 'REDUCED') {
      this._resetToIdle();
      this._setState('IDLE');
      this._startLoop();
    }
  };

  KeryxHero.prototype._onVisibility = function () {
    this.visible = !doc.hidden;
    if (!this.visible) {
      this._stopLoop();
    } else {
      this.lastTimestamp = 0;
      this._startLoop();
    }
    this._syncAmbience();
  };

  KeryxHero.prototype._onResize = function () {
    this._resize(false);
  };

  KeryxHero.prototype._eventPoint = function (event) {
    if (!event || typeof event.clientX !== 'number') return null;
    var rect = this.el.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };

  /* ------------------------------------------------------------------------
     Init / assets
     ------------------------------------------------------------------------ */

  KeryxHero.prototype.init = function () {
    if (this.begun) return;
    this.begun = true;
    if (!this.ctx || !this.fxCtx) {
      this.el.setAttribute('data-keryx-canvas', 'false');
      this._setRevealed(true);
      this.el.setAttribute('data-keryx-ready', 'true');
      return;
    }
    this.el.setAttribute('data-keryx-canvas', 'true');
    if (this.birdCanvas) {
      this.birdCanvas.style.display = 'none';
      this.birdCanvas.setAttribute('aria-hidden', 'true');
    }
    this._applyLinks();
    this._setSoundUI();
    this._setPlayingUI();
    this._bindEvents();
    this._resize(true);
    this._loadAssets();
  };

  KeryxHero.prototype._loadAssets = function () {
    var self = this;
    var assets = this.config.assets || {};
    var base = this.config.assetBase || '';
    var keys = this.config.headOnly
      ? ['sceneBackdrop', 'sceneWaterMask', 'petalSprite', 'kerkIcon', 'kerkHead', 'notesSheet']
      : [
          'sceneBackdrop', 'sceneWaterMask', 'petalSprite', 'kerkIcon',
          'kerkHero', 'turnSheet', 'diveSheet', 'idleSheet', 'notesSheet',
          'rippleDing', 'codeFishSheet', 'waterRipplesSheet'
        ];
    var jobs = keys.map(function (key) {
      return loadImage(assets[key], base).then(function (image) {
        self.images[key] = image || null;
        return image;
      });
    });
    Promise.all(jobs).then(function () {
      self._buildArt();
      self._onAssetsReady();
    }).catch(function (error) {
      try { self._buildArt(); self._onAssetsReady(); } catch (err) {
        self._fail(err || error);
      }
    });
  };

  KeryxHero.prototype._buildArt = function () {
    var self = this;
    this.art = {
      scene: this.images.sceneBackdrop || null,
      sceneWaterMask: this.images.sceneWaterMask || null,
      petal: makePetalSheet(this.images.petalSprite) || null,
      kerkIcon: this.images.kerkIcon || null,
      kerkHead: this.images.kerkHead || null
    };

    function build(key, spec, erase) {
      spec = Object.assign({}, spec, { beakColor: self.config.beakColor });
      var image = self.images[key];
      if (!image) return null;
      var frames = processSheet(image, spec, erase);
      if (!frames || !frames.length) return null;
      var sheet = { key: key, frames: frames, spec: spec, scale: 1 };
      if (spec.targetHeight) {
        var ref = frames[Math.min(spec.reference || 0, frames.length - 1)];
        if (ref && ref.h) sheet.scale = spec.targetHeight / ref.h;
      }
      return sheet;
    }

    if (this.config.headOnly) {
      this.sheets = {
        notes: build('notesSheet', SHEET_SPECS.notesSheet, null)
      };
      this.art.kerkHead = this.images.kerkHead || null;
      if (!this.art.petal) this.art.petal = this._buildPetalFallback();
      if (this.art.scene && this.art.sceneWaterMask) {
        try {
          var sw0 = 320;
          var sh0 = 180;
          var maskCanvas0 = makeCanvas(sw0, sh0);
          var mctx0 = maskCanvas0.getContext('2d');
          mctx0.drawImage(this.art.sceneWaterMask, 0, 0, sw0, sh0);
          this.sceneMaskSample = {
            w: sw0,
            h: sh0,
            data: mctx0.getImageData(0, 0, sw0, sh0).data
          };
        } catch (error) {
          this.sceneMaskSample = null;
        }
      } else {
        this.sceneMaskSample = null;
      }
      return;
    }

    this.sheets = {
      hero: build('kerkHero', SHEET_SPECS.kerkHero, null),
      turn: build('turnSheet', SHEET_SPECS.turnSheet, null),
      dive: build('diveSheet', SHEET_SPECS.diveSheet, DIVE_FISH_ERASE),
      idle: build('idleSheet', SHEET_SPECS.idleSheet, null),
      notes: build('notesSheet', SHEET_SPECS.notesSheet, null),
      rippleDing: build('rippleDing', SHEET_SPECS.rippleDing, null),
      fish: build('codeFishSheet', SHEET_SPECS.codeFishSheet, null),
      waterRipples: build('waterRipplesSheet', SHEET_SPECS.waterRipplesSheet, null)
    };

    if (!this.art.petal) this.art.petal = this._buildPetalFallback();

    if (this.art.scene && this.art.sceneWaterMask) {
      try {
        var sw = 320;
        var sh = 180;
        var maskCanvas = makeCanvas(sw, sh);
        var mctx = maskCanvas.getContext('2d');
        mctx.drawImage(this.art.sceneWaterMask, 0, 0, sw, sh);
        this.sceneMaskSample = {
          w: sw,
          h: sh,
          data: mctx.getImageData(0, 0, sw, sh).data
        };
      } catch (error) {
        this.sceneMaskSample = null;
      }
    } else {
      this.sceneMaskSample = null;
    }
  };

  KeryxHero.prototype._onAssetsReady = function () {
    this._resize(true);
    this._initPetals();
    if (this.config.headOnly) {
      this._initHeadMode();
      this.ready = true;
      this.el.setAttribute('data-keryx-ready', 'true');
      this.el.setAttribute('data-keryx-interactive', 'false');
      this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');
      this._setPlayingUI();
      this._draw();
      this._setRevealed(true);
      if (this.reduced) {
        this.playing = false;
        this._setPlayingUI();
        return;
      }
      this._startLoop();
      return;
    }
    this._resetToIdle();
    this._seedInitialFish();
    this.ready = true;
    this.el.setAttribute('data-keryx-ready', 'true');
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
    this.el.setAttribute('data-keryx-state', this.state);
    this.el.setAttribute('data-keryx-motion', this.reduced ? 'reduce' : 'auto');
    this._setPlayingUI();
    this._draw();
    this._setRevealed(true);
    if (this.reduced) {
      this.playing = false;
      this._setPlayingUI();
      return;
    }
    this._startLoop();
  };

  /* ------------------------------------------------------------------------
     Static big-head mode
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._makeHeadLayout = function () {
    if (!this.config.headOnly) return null;
    var w = this.width;
    var h = this.height;
    var narrow = this.narrow;
    var hcfg = this.config.head || {};
    var cfg = narrow ? (hcfg.narrow || hcfg.desktop) : hcfg.desktop;
    if (!cfg) cfg = narrow ? DEFAULTS.head.narrow : DEFAULTS.head.desktop;
    var image = this.art && this.art.kerkHead;
    var iw = image ? (image.naturalWidth || image.width) : 0;
    var ih = image ? (image.naturalHeight || image.height) : 0;
    var aspect = (iw && ih) ? iw / ih : (hcfg.fallbackAspect || 1.62);
    var height = Math.min((w * (cfg.width || 0.48)) / aspect, h * (cfg.maxHeight || 0.72));
    var width = height * aspect;
    var top = h * (cfg.top == null ? 0.15 : cfg.top);
    var right = w * (cfg.right == null ? 0.04 : cfg.right);
    if (narrow) {
      top = Math.max(top, 64);
      var contentTop = h;
      try {
        var er = this.el.getBoundingClientRect();
        var cr = this.content ? this.content.getBoundingClientRect() : null;
        if (cr) contentTop = cr.top - er.top;
      } catch (error) {
        contentTop = h;
      }
      var available = contentTop - top - 18;
      if (available > 80 && height > available) {
        height = available;
        width = height * aspect;
      }
    }
    var x = w - right - width;
    if (!narrow && x < w * 0.46) {
      x = w * 0.46;
      width = w - right - x;
      height = width / aspect;
    }
    return { x: x, y: top, w: width, h: height, aspect: aspect };
  };

  KeryxHero.prototype._headBeakPoint = function () {
    var r = this.headLayout;
    if (!r) return null;
    var b = (this.config.head && this.config.head.beak) || { x: 0.63, y: 0.31 };
    return { x: r.x + r.w * b.x, y: r.y + r.h * b.y };
  };

  KeryxHero.prototype._spawnHeadNoteGroup = function (freeze) {
    if (!this.sheets.notes || !this.sheets.notes.frames.length) return;
    var at = this._headBeakPoint();
    if (!at) return;
    var frames = this.sheets.notes.frames.length;
    var order = [0, 2, 1, 3];
    var burst = Math.max(1, this.config.head && this.config.head.noteBurst ? this.config.head.noteBurst : 2);
    var r = this.headLayout;
    for (var i = 0; i < burst; i += 1) {
      var index = order[(this.headNoteSerial || 0) % order.length];
      this.headNoteSerial = (this.headNoteSerial || 0) + 1;
      this.notes.push({
        x: at.x + (i - (burst - 1) / 2) * r.w * 0.028 + (Math.random() - 0.5) * r.w * 0.012,
        y: at.y + (Math.random() - 0.5) * r.h * 0.022,
        vx: 9 + Math.random() * 13,
        vy: -(22 + Math.random() * 16),
        age: 0,
        life: 2.2 + Math.random() * 0.6,
        frame: Math.min(frames - 1, index),
        rot: (Math.random() - 0.5) * 0.24,
        spin: (Math.random() - 0.5) * 0.55,
        phase: Math.random() * TAU,
        scale: 0.82 + Math.random() * 0.25
      });
    }
    if (this.notes.length > 14) this.notes.splice(0, this.notes.length - 14);
    if (!freeze) this._playBirdCall();
  };

  KeryxHero.prototype._updateHeadNotes = function (dt) {
    if (this.reduced) return;
    if (this.time >= this.headNextNoteAt) {
      this._spawnHeadNoteGroup(false);
      this.headNextNoteAt = this.time + Math.max(1800, (this.config.head && this.config.head.noteInterval) || 4600) / 1000;
    }
  };

  KeryxHero.prototype._updateBirds = function (dt) {
    if (this.reduced) return;
    if (this.time >= this.birdNextAt) {
      this._playBirdCall();
      var interval = (this.config.head && (this.config.head.birdInterval || this.config.head.noteInterval)) || 4600;
      var jitter = interval * 0.35;
      this.birdNextAt = this.time + Math.max(1800, interval + (Math.random() * 2 - 1) * jitter) / 1000;
    }
  };

  KeryxHero.prototype._initHeadMode = function () {
    this.kerk = null;
    this.fish = [];
    this.ripples = [];
    this.bubbles = [];
    this.splashes = [];
    this.checks = [];
    this.goldParticles = [];
    this.notes = [];
    this.pendingSingle = null;
    this.lastTap = null;
    this.tap = null;
    this.headNoteSerial = 0;
    this.headNextNoteAt = this.time + 2.2;
    this.birdNextAt = this.time + 2.2;
    this.state = this.reduced ? 'REDUCED' : 'HEAD';
    this.el.setAttribute('data-keryx-ready', 'false');
    this.el.setAttribute('data-keryx-mode', 'head');
    this.el.setAttribute('data-keryx-interactive', 'false');
    this._setState(this.state);
  };

  KeryxHero.prototype._drawHead = function (ctx) {
    var head = this.art && this.art.kerkHead;
    var r = this.headLayout;
    if (!head || !r) return;
    var cx = r.x + r.w * 0.57;
    var cy = r.y + r.h * 0.42;
    var rad = Math.max(r.w, r.h) * 0.62;
    var glow = ctx.createRadialGradient(cx, cy, rad * 0.05, cx, cy, rad);
    glow.addColorStop(0, 'rgba(34, 211, 238, 0.15)');
    glow.addColorStop(0.45, 'rgba(34, 211, 238, 0.06)');
    glow.addColorStop(1, 'rgba(34, 211, 238, 0)');
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    ctx.fillStyle = glow;
    ctx.fillRect(r.x - r.w * 0.18, r.y - r.h * 0.16, r.w * 1.36, r.h * 1.42);
    var warm = ctx.createRadialGradient(
      r.x + r.w * 0.66, r.y + r.h * 0.31, 0,
      r.x + r.w * 0.66, r.y + r.h * 0.31, r.w * 0.30
    );
    warm.addColorStop(0, 'rgba(245, 185, 66, 0.08)');
    warm.addColorStop(1, 'rgba(245, 185, 66, 0)');
    ctx.fillStyle = warm;
    ctx.fillRect(r.x + r.w * 0.30, r.y, r.w * 0.8, r.h * 0.68);
    ctx.restore();

    ctx.save();
    ctx.shadowColor = 'rgba(1, 8, 11, 0.58)';
    ctx.shadowBlur = 42;
    ctx.shadowOffsetY = 22;
    ctx.globalAlpha = 0.88;
    ctx.drawImage(head, r.x, r.y, r.w, r.h);
    ctx.restore();
    ctx.save();
    ctx.globalAlpha = 0.97;
    ctx.drawImage(head, r.x, r.y, r.w, r.h);
    ctx.restore();
  };

  KeryxHero.prototype._buildPetalFallback = function () {
    var canvas = makeCanvas(512, 64);
    var ctx = canvas.getContext('2d');
    for (var i = 0; i < 8; i += 1) {
      var x = i * 64 + 32;
      var y = 32;
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate((i % 3 - 1) * 0.4);
      ctx.fillStyle = i % 2 ? '#ffd9e0' : '#f4b6c2';
      ctx.beginPath();
      ctx.moveTo(0, -22);
      ctx.bezierCurveTo(18, -18, 18, 10, 0, 24);
      ctx.bezierCurveTo(-18, 10, -18, -18, 0, -22);
      ctx.fill();
      ctx.fillStyle = 'rgba(255,255,255,0.18)';
      ctx.beginPath();
      ctx.ellipse(-3, -5, 4, 10, 0.3, 0, TAU);
      ctx.fill();
      ctx.restore();
    }
    return {
      img: canvas,
      frames: 8,
      cols: 8,
      rows: 1,
      frameWidth: 64,
      frameHeight: 64
    };
  };

  /* ------------------------------------------------------------------------
     Layout / water geometry
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._coverRect = function (image) {
    var w = this.width;
    var h = this.height;
    var iw = image && (image.naturalWidth || image.width);
    var ih = image && (image.naturalHeight || image.height);
    if (!iw || !ih) iw = 16, ih = 9;
    var scale = Math.max(w / iw, h / ih);
    var dw = iw * scale;
    var dh = ih * scale;
    return { x: (w - dw) / 2, y: (h - dh) / 2, w: dw, h: dh };
  };

  KeryxHero.prototype._makeLayout = function () {
    var w = this.width;
    var h = this.height;
    var narrow = this.narrow;
    var scene = this.art && this.art.scene;
    var rect = this._coverRect(scene);
    this.sceneRect = rect;
    var wcfg = this.config.water ? (narrow ? this.config.water.narrow || this.config.water.desktop : this.config.water.desktop) : null;
    if (!wcfg) wcfg = narrow ? DEFAULTS.water.narrow : DEFAULTS.water.desktop;
    var water;
    if (scene) {
      water = {
        cx: rect.x + wcfg.cx * rect.w,
        cy: rect.y + wcfg.cy * rect.h,
        rx: wcfg.rx * rect.w,
        ry: wcfg.ry * rect.h
      };
    } else {
      water = { cx: wcfg.cx * w, cy: wcfg.cy * h, rx: wcfg.rx * w, ry: wcfg.ry * h };
    }
    var homeCfg = this.config.kerkHome ? (narrow ? this.config.kerkHome.narrow : this.config.kerkHome.desktop) : null;
    if (!homeCfg) homeCfg = narrow ? DEFAULTS.kerkHome.narrow : DEFAULTS.kerkHome.desktop;
    var heightCfg = this.config.kerkHeight ? (narrow ? this.config.kerkHeight.narrow : this.config.kerkHeight.desktop) : 220;
    var fishCfg = this.config.fishHeight ? (narrow ? this.config.fishHeight.narrow : this.config.fishHeight.desktop) : 48;
    var noteCfg = this.config.noteHeight ? (narrow ? this.config.noteHeight.narrow : this.config.noteHeight.desktop) : 38;
    this.water = water;
    this.home = { x: homeCfg.x * w, y: homeCfg.y * h };
    this.kerkHeight = heightCfg;
    this.kerkDisplayScale = heightCfg / 400;
    this.fishHeight = fishCfg;
    this.noteHeight = noteCfg;
    this.petalCount = narrow ? 9 : 16;
    this.headLayout = this.config.headOnly ? this._makeHeadLayout() : null;
  };

  KeryxHero.prototype._resize = function (force) {
    var rect = this.el.getBoundingClientRect();
    var w = Math.max(1, Math.round(rect.width));
    var h = Math.max(1, Math.round(rect.height));
    var narrow = this.mobileMq ? this.mobileMq.matches : false;
    if (!force && w === this.width && h === this.height && narrow === this.narrow) return;
    var oldW = this.width;
    var oldH = this.height;
    this.width = w;
    this.height = h;
    this.narrow = narrow;
    this.dpr = Math.min(global.devicePixelRatio || 1, narrow ? this.config.mobileMaxDpr : this.config.maxDpr);
    for (var i = 0; i < 2; i += 1) {
      var canvas = i === 0 ? this.canvas : this.fxCanvas;
      if (!canvas) continue;
      canvas.width = Math.max(1, Math.round(w * this.dpr));
      canvas.height = Math.max(1, Math.round(h * this.dpr));
    }
    this._makeLayout();
    if (this.ready) {
      this._reflowPetals(oldW, oldH);
      if (this.config.headOnly) {
        this._draw();
        return;
      }
      this._clampAllFish();
      if (this.state !== 'IDLE' && this.state !== 'REDUCED') {
        this._resetToIdle();
      } else {
        this.kerk.x = this.home.x;
        this.kerk.y = this.home.y;
      }
      this._draw();
    }
  };

  /* ------------------------------------------------------------------------
     Ambient petals
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._initPetals = function () {
    var w = this.width;
    var h = this.height;
    var rand = Math.random;
    var count = this.petalCount || (this.narrow ? 9 : 16);
    var sheet = this.art.petal;
    var variants = sheet ? sheet.frames : 8;
    this.petals = [];
    for (var i = 0; i < count; i += 1) {
      var depth = 0.3 + rand() * 0.7;
      this.petals.push({
        active: true,
        baseX: rand() * w,
        x: rand() * w,
        y: rand() * h,
        depth: depth,
        size: (this.narrow ? 38 : 54) + rand() * (this.narrow ? 12 : 18),
        variant: Math.floor(rand() * variants) % variants,
        rotation: rand() * TAU,
        spin: (rand() - 0.5) * 0.6,
        sway: 4 + rand() * (this.narrow ? 8 : 14),
        swayFreq: 0.3 + rand() * 0.4,
        phase: rand() * TAU,
        speed: 12 + depth * 20,
        drift: (rand() - 0.5) * 10,
        age: rand() * 6
      });
    }
  };

  KeryxHero.prototype._reflowPetals = function (oldW, oldH) {
    if (!oldW || !oldH) return;
    var sx = this.width / oldW;
    var sy = this.height / oldH;
    for (var i = 0; i < this.petals.length; i += 1) {
      this.petals[i].x *= sx;
      this.petals[i].y *= sy;
      this.petals[i].baseX *= sx;
    }
  };

  function drawPetal(ctx, sheet, x, y, size, frame, rotation, alpha) {
    if (!sheet || !sheet.img) return;
    var f = ((Math.floor(frame) % sheet.frames) + sheet.frames) % sheet.frames;
    var sx = (f % sheet.cols) * sheet.frameWidth;
    var sy = Math.floor(f / sheet.cols) * sheet.frameHeight;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rotation);
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(sheet.img, sx, sy, sheet.frameWidth, sheet.frameHeight, -size / 2, -size / 2, size, size);
    ctx.restore();
  }

  KeryxHero.prototype._updatePetals = function (dt) {
    var w = this.width;
    var h = this.height;
    for (var i = 0; i < this.petals.length; i += 1) {
      var p = this.petals[i];
      p.age += dt;
      p.baseX += p.drift * dt;
      p.y += p.speed * dt;
      p.rotation += p.spin * dt;
      p.x = p.baseX + Math.sin(p.age * p.swayFreq + p.phase) * p.sway;
      if (p.baseX > w + 80) p.baseX -= w + 160;
      if (p.baseX < -80) p.baseX += w + 160;
      if (p.y > h + p.size) {
        p.y = -p.size - Math.random() * h * 0.16;
        p.baseX = Math.random() * w;
      }
    }
  };

  KeryxHero.prototype._drawPetals = function () {
    var ctx = this.ctx;
    if (!this.art.petal) return;
    for (var i = 0; i < this.petals.length; i += 1) {
      var p = this.petals[i];
      var ox = this.pointer.x * p.depth * (this.narrow ? 16 : 28);
      var oy = this.pointer.y * p.depth * (this.narrow ? 8 : 12);
      var alpha = 0.32 + p.depth * 0.22;
      drawPetal(ctx, this.art.petal, p.x + ox, p.y + oy, p.size, p.variant, p.rotation, alpha);
    }
  };

  /* ------------------------------------------------------------------------
     Canvas visibility / loop
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._showCanvases = function () {
    if (this.birdCanvas) this.birdCanvas.style.display = 'none';
    if (this.fxCanvas) this.fxCanvas.style.display = 'block';
  };

  KeryxHero.prototype._startLoop = function () {
    if (this._raf || this.reduced || this.paused || !this.ready) return;
    if (!this._listenersActive()) return;
    var self = this;
    this.lastTimestamp = 0;
    this._raf = global.requestAnimationFrame(function (ts) { self._tick(ts); });
  };

  KeryxHero.prototype._stopLoop = function () {
    if (this._raf) {
      global.cancelAnimationFrame(this._raf);
      this._raf = 0;
    }
  };

  KeryxHero.prototype._tick = function (timestamp) {
    this._raf = 0;
    if (!this.ready || this.reduced || this.paused || !this._listenersActive()) return;
    if (this.narrow && this.lastTimestamp && timestamp - this.lastTimestamp < 28) {
      var self = this;
      this._raf = global.requestAnimationFrame(function (ts) { self._tick(ts); });
      return;
    }
    var dt = this.lastTimestamp ? (timestamp - this.lastTimestamp) / 1000 : 0.016;
    this.lastTimestamp = timestamp;
    dt = clamp(dt, 0, 0.05);
    this._update(dt);
    this._draw();
    var again = this;
    this._raf = global.requestAnimationFrame(function (ts) { again._tick(ts); });
  };

  KeryxHero.prototype._update = function (dt) {
    if (!this.ready) return;
    this.time += dt;
    this.idleTimer += dt;
    this.frameCount += 1;
    var sp = this.config.pointer;
    this.pointer.vx += (this.pointer.tx - this.pointer.x) * sp.stiffness * dt;
    this.pointer.vy += (this.pointer.ty - this.pointer.y) * sp.stiffness * dt;
    this.pointer.vx *= Math.exp(-sp.damping * dt);
    this.pointer.vy *= Math.exp(-sp.damping * dt);
    this.pointer.x += this.pointer.vx * dt;
    this.pointer.y += this.pointer.vy * dt;
    this.pointer.x = clamp(this.pointer.x, -1, 1);
    this.pointer.y = clamp(this.pointer.y, -1, 1);

    this._updatePetals(dt);
    if (this.config.headOnly) {
      this._updateWaterBubbles();
      return;
    }
    this._updateFish(dt);
    this._updateKerk(dt);
    this._updateNotes(dt);
    this._updateEffects(dt);
  };

  KeryxHero.prototype._fail = function (error) {
    this.el.setAttribute('data-keryx-canvas', 'false');
    this.el.setAttribute('data-keryx-ready', 'true');
    this.el.setAttribute('data-keryx-revealed', 'true');
    this._setPlayingUI();
    if (global.console && global.console.error) global.console.error('[KeryxHero Route A]', error);
  };

  function cubicPoint(p0, c1, c2, p1, t) {
    var u = 1 - t;
    return {
      x: u * u * u * p0.x + 3 * u * u * t * c1.x + 3 * u * t * t * c2.x + t * t * t * p1.x,
      y: u * u * u * p0.y + 3 * u * u * t * c1.y + 3 * u * t * t * c2.y + t * t * t * p1.y
    };
  }

  function randomRange(min, max) {
    return min + Math.random() * (max - min);
  }

  KeryxHero.prototype._setState = function (state) {
    this.state = state;
    this.el.setAttribute('data-keryx-state', state);
    if (this.kerk) this.kerk.state = state;
  };

  KeryxHero.prototype._resetToIdle = function () {
    this.kerk = {
      state: 'IDLE',
      x: this.home.x,
      y: this.home.y,
      dir: 1,
      stateTime: 0,
      fade: 0,
      fadePrev: null,
      draw: null,
      lastKey: '',
      cut: null,
      target: null,
      targetLeft: false,
      targetFish: null,
      caughtColor: 0,
      caught: false,
      action: null,
      idleNextAt: 0,
      dive: null
    };
    this.notes = [];
    this.pendingSingle = null;
    this.lastTap = null;
    this.tap = null;
    this.idleAction = null;
    this.idleTimer = 0;
    this.nextIdleAt = this.time + (this.config.idleDelay || 6500) / 1000;
    this._setState(this.reduced ? 'REDUCED' : 'IDLE');
    if (this.pointer) {
      this.pointer.screenX = this.water ? this.water.cx : this.width * 0.54;
      this.pointer.screenY = this.water ? this.water.cy : this.height * 0.67;
    }
    this._commitKerkDraw('hero', 0, { x: this.home.x, y: this.home.y, mirror: false, alpha: 1 });
  };

  KeryxHero.prototype._noteActivity = function () {
    this.idleTimer = 0;
    this.nextIdleAt = this.time + (this.config.idleDelay || 6500) / 1000;
    if (this.idleAction) this._cancelIdleAction();
  };

  KeryxHero.prototype._clearPendingSingle = function () {
    if (this.pendingSingle && this.pendingSingle.timer) {
      global.clearTimeout(this.pendingSingle.timer);
    }
    this.pendingSingle = null;
  };

  KeryxHero.prototype._idleActionNames = function () {
    return ['sing', 'wing', 'tilt', 'groom'];
  };

  KeryxHero.prototype._startIdleAction = function () {
    if (this.state !== 'IDLE' || !this._canInteract()) return;
    var names = this._idleActionNames();
    var pool = [];
    var last = this.kerk.lastIdleName || '';
    for (var i = 0; i < names.length; i += 1) {
      if (names[i] !== last) pool.push(names[i]);
    }
    var name = pool[Math.floor(Math.random() * pool.length)] || 'sing';
    var frameBy = { sing: 0, wing: 1, tilt: 2, groom: 3 };
    var durationBy = { sing: 2.2, wing: 1.8, tilt: 1.9, groom: 2.1 };
    var action = {
      name: name,
      frame: frameBy[name] || 0,
      start: this.time,
      duration: durationBy[name] || 1.9,
      notes: name === 'sing' ? [0.12, 0.52, 0.92] : [],
      noteSent: 0,
      glint: 0
    };
    this.kerk.lastIdleName = name;
    this.idleAction = action;
    this.nextIdleAt = Infinity;
    this._setState('IDLE_' + name.toUpperCase());
    if (name === 'sing') this._playBirdCall();
  };

  KeryxHero.prototype._cancelIdleAction = function () {
    if (!this.idleAction) return;
    this.idleAction = null;
    this.nextIdleAt = this.time + (this.config.idleDelay || 6500) / 1000;
    if (this.state.indexOf('IDLE_') === 0) this._setState('IDLE');
  };

  KeryxHero.prototype._endIdleAction = function () {
    this.idleAction = null;
    this._setState('IDLE');
    this.nextIdleAt = this.time + randomRange(this.config.idleIntervalMin, this.config.idleIntervalMax) / 1000;
  };

  KeryxHero.prototype._getKerkFrame = function (key, index) {
    var order = [key, 'hero', 'turn', 'idle'];
    for (var i = 0; i < order.length; i += 1) {
      var sheet = this.sheets[order[i]];
      if (sheet && sheet.frames && sheet.frames.length) {
        var idx = Math.min(sheet.frames.length - 1, Math.max(0, index || 0));
        return { sheet: sheet, sheetKey: order[i], frame: sheet.frames[idx], index: idx };
      }
    }
    return null;
  };

  KeryxHero.prototype._commitKerkDraw = function (key, index, opts) {
    var found = this._getKerkFrame(key, index);
    var draw = {
      sheetKey: found ? found.sheetKey : 'icon',
      index: found ? found.index : 0,
      frame: found ? found.frame : null,
      sheet: found ? found.sheet : null,
      x: opts.x,
      y: opts.y,
      mirror: !!opts.mirror,
      alpha: opts.alpha == null ? 1 : opts.alpha,
      rotate: opts.rotate || 0,
      shearX: opts.shearX || 0,
      scaleX: opts.scaleX == null ? 1 : opts.scaleX,
      scaleY: opts.scaleY == null ? 1 : opts.scaleY,
      bob: opts.bob || 0,
      scale: found ? found.sheet.scale * this.kerkDisplayScale : this.kerkHeight / 120
    };
    var frameKey = draw.sheetKey + ':' + draw.index + ':' + (draw.mirror ? '1' : '0');
    if (this.kerk.lastKey && frameKey !== this.kerk.lastKey) {
      this.kerk.fadePrev = this.kerk.draw;
      this.kerk.fade = 0;
    }
    this.kerk.draw = draw;
    this.kerk.lastKey = frameKey;
  };

  KeryxHero.prototype._frameCellPoint = function (draw, nx, ny) {
    if (!draw || !draw.frame) return { x: draw.x, y: draw.y };
    var f = draw.frame;
    var sx = nx * f.cellW;
    var sy = ny * f.cellH;
    var lx = sx - (f.bx0 + f.w / 2);
    var ly = sy - (f.by0 + f.h / 2);
    var px = lx * draw.scale * (draw.mirror ? -1 : 1);
    return { x: draw.x + px, y: draw.y + ly * draw.scale };
  };

  KeryxHero.prototype._updateKerk = function (dt) {
    var k = this.kerk;
    if (!k) return;
    k.stateTime += dt;
    k.fade += dt;
    if (this.reduced) {
      this._setState('REDUCED');
      this._commitKerkDraw('hero', 0, { x: this.home.x, y: this.home.y, mirror: false, alpha: 1 });
      return;
    }
    if (this.state === 'IDLE') {
      if (this.time >= this.nextIdleAt && !this.pendingSingle && this._canInteract()) {
        this._startIdleAction();
      }
      var bob = Math.sin(this.time * 1.35) * 2;
      var px = this.pointer.x;
      var py = this.pointer.y;
      this._commitKerkDraw('hero', 0, {
        x: this.home.x + px * 6,
        y: this.home.y + py * 4 + bob,
        mirror: false,
        rotate: py * 0.028 + px * 0.012,
        shearX: px * 0.07,
        scaleX: 1 - Math.abs(px) * 0.035,
        scaleY: 1 - Math.abs(py) * 0.022
      });
      return;
    }
    if (this.idleAction && this.state.indexOf('IDLE_') === 0) {
      var action = this.idleAction;
      var ap = (this.time - action.start) / action.duration;
      var fade = clamp(ap / 0.18, 0, 1) * clamp((1 - ap) / 0.18, 0, 1);
      var abob = action.name === 'wing' ? -Math.abs(Math.sin(ap * Math.PI * 2)) * 6 : Math.sin(this.time * 1.35) * 1.5;
      var ax = this.home.x + this.pointer.x * 5;
      var ay = this.home.y + this.pointer.y * 3 + abob;
      this._commitKerkDraw('idle', action.frame, {
        x: ax,
        y: ay,
        mirror: true,
        alpha: 0.35 + 0.65 * fade,
        rotate: this.pointer.y * 0.02,
        shearX: this.pointer.x * 0.05,
        scaleX: 1 - Math.abs(this.pointer.x) * 0.025,
        scaleY: 1 - Math.abs(this.pointer.y) * 0.02
      });
      if (action.name === 'sing') {
        while (action.noteSent < action.notes.length && this.time - action.start >= action.notes[action.noteSent]) {
          this._spawnNote();
          action.noteSent += 1;
        }
      }
      if (ap >= 1) this._endIdleAction();
      return;
    }
    if (this.state === 'TURN_TO_TARGET') {
      this._updateTurn(dt);
      return;
    }
    if (this.state === 'DIVE_PREP') {
      this._updateDivePrep(dt);
      return;
    }
    if (this.state === 'DIVE_TAP') {
      this._updateDiveTap(dt);
      return;
    }
    if (this.state === 'CATCH_FISH') {
      this._updateCatch(dt);
      return;
    }
    if (this.state === 'RISE_BACK') {
      this._updateRise(dt);
      return;
    }
    if (this.state === 'IDLE_RETURN') {
      this._updateReturn(dt);
      return;
    }
  };

  KeryxHero.prototype._turnEndPoint = function () {
    var k = this.kerk;
    var left = k.targetLeft;
    return {
      x: this.home.x + (left ? -0.018 * this.width : 0.012 * this.width),
      y: this.home.y - 0.02 * this.height
    };
  };

  KeryxHero.prototype._diveGeometry = function () {
    var k = this.kerk;
    var target = k.target || { x: this.water.cx, y: this.water.cy };
    var dive = this.sheets.dive;
    var frame1 = dive && dive.frames.length ? dive.frames[Math.min(1, dive.frames.length - 1)] : null;
    var frame2 = dive && dive.frames.length ? dive.frames[Math.min(2, dive.frames.length - 1)] : null;
    var s = dive ? dive.scale * this.kerkDisplayScale : this.kerkHeight / 150;
    var h1 = (frame1 ? frame1.h : 700) * s;
    var h2 = (frame2 ? frame2.h : 700) * s;
    var left = k.targetLeft;
    var turnEnd = this._turnEndPoint();
    var prep = { x: target.x + (left ? 0.045 * this.width : -0.045 * this.width), y: target.y - 0.27 * this.height };
    var tapCenter = { x: target.x, y: target.y - h1 / 2 + 0.015 * this.height };
    var catchCenter = { x: target.x, y: target.y - h2 / 2 + 0.01 * this.height };
    return {
      target: target,
      turnEnd: turnEnd,
      prep: prep,
      tapCenter: tapCenter,
      catchCenter: catchCenter,
      s: s
    };
  };

  KeryxHero.prototype._updateTurn = function () {
    var k = this.kerk;
    var p = clamp(k.stateTime / this.config.turnDuration, 0, 1);
    var left = k.targetLeft;
    var turnEnd = this._turnEndPoint();
    var x = lerp(this.home.x, turnEnd.x, easeInOut(p));
    var y = lerp(this.home.y, turnEnd.y, easeInOut(p));
    if (left) {
      var idx = Math.min(3, Math.floor(p * 4));
      this._commitKerkDraw('turn', idx, { x: x, y: y, mirror: false });
    } else {
      this._commitKerkDraw('turn', 0, { x: x, y: y, mirror: false, scaleX: 0.98, scaleY: 1.02 });
    }
    if (p >= 1) {
      this._setState('DIVE_PREP');
      k.stateTime = 0;
    }
  };

  KeryxHero.prototype._updateDivePrep = function () {
    var k = this.kerk;
    var g = this._diveGeometry();
    var p = clamp(k.stateTime / this.config.prepDuration, 0, 1);
    var left = k.targetLeft;
    var c1 = { x: g.turnEnd.x - 0.02 * this.width, y: g.turnEnd.y + 0.12 * this.height };
    var c2 = { x: g.prep.x + 0.12 * this.width, y: g.prep.y - 0.05 * this.height };
    var pt = cubicPoint(g.turnEnd, c1, c2, g.prep, easeInOut(p));
    this._commitKerkDraw('dive', 0, { x: pt.x, y: pt.y, mirror: !left });
    if (p >= 1) {
      k.stateTime = 0;
      this._setState('DIVE_TAP');
    }
  };

  KeryxHero.prototype._updateDiveTap = function () {
    var k = this.kerk;
    var g = this._diveGeometry();
    var p = clamp(k.stateTime / this.config.tapDuration, 0, 1);
    var pt = { x: lerp(g.prep.x, g.tapCenter.x, easeOut(p)), y: lerp(g.prep.y, g.tapCenter.y, easeOut(p)) };
    this._commitKerkDraw('dive', 1, { x: pt.x, y: pt.y, mirror: !k.targetLeft });
    if (p >= 1) {
      k.stateTime = 0;
      this._enterCatch();
      this._setState('CATCH_FISH');
    }
  };

  KeryxHero.prototype._enterCatch = function () {
    var k = this.kerk;
    if (k.caught) return;
    k.caught = true;
    var g = this._diveGeometry();
    var target = g.target;
    if (k.targetFish) {
      k.caughtColor = k.targetFish.color || 0;
      this.fish = this.fish.filter(function (f) { return f !== k.targetFish; });
      k.targetFish = null;
    }
    k.caughtAt = { x: target.x, y: target.y };
    this._addRipple('ding', target.x, target.y);
    this._addRipple('wave', target.x, target.y, 0);
    this._addRipple('wave', target.x, target.y, 1);
    this._spawnSplash(target.x, target.y, 14);
    this._spawnGold(target.x, target.y, 14);
    this._playTone('ding');
    this._noteActivity();
  };

  KeryxHero.prototype._updateCatch = function () {
    var k = this.kerk;
    var g = this._diveGeometry();
    var p = clamp(k.stateTime / this.config.catchDuration, 0, 1);
    this._commitKerkDraw('dive', 2, { x: g.catchCenter.x, y: g.catchCenter.y, mirror: !k.targetLeft });
    if (p >= 1) {
      k.stateTime = 0;
      this._setState('RISE_BACK');
    }
  };

  KeryxHero.prototype._updateRise = function () {
    var k = this.kerk;
    var g = this._diveGeometry();
    var p = clamp(k.stateTime / this.config.riseDuration, 0, 1);
    var left = k.targetLeft;
    var c1 = { x: g.target.x + (left ? 0.10 * this.width : -0.10 * this.width), y: g.target.y - 0.16 * this.height };
    var c2 = { x: this.home.x - 0.03 * this.width, y: this.home.y + 0.10 * this.height };
    var pt = cubicPoint(g.catchCenter, c1, c2, this.home, easeInOut(p));
    this._commitKerkDraw('dive', 3, { x: pt.x, y: pt.y, mirror: !left });
    if (p >= 1) {
      k.stateTime = 0;
      this._spawnCheck(this.home.x, this.home.y);
      this._spawnGold(this.home.x, this.home.y, 10);
      this._setState('IDLE_RETURN');
    }
  };

  KeryxHero.prototype._updateReturn = function () {
    var k = this.kerk;
    var p = clamp(k.stateTime / this.config.returnDuration, 0, 1);
    if (k.targetLeft) {
      var idx = Math.max(0, 3 - Math.floor(p * 4));
      this._commitKerkDraw('turn', idx, { x: this.home.x, y: this.home.y, mirror: false });
    } else {
      this._commitKerkDraw('hero', 0, { x: this.home.x, y: this.home.y, mirror: false });
    }
    if (p >= 1) this._finishDive();
  };

  KeryxHero.prototype._finishDive = function () {
    this.kerk.target = null;
    this.kerk.targetFish = null;
    this.kerk.caught = false;
    this.kerk.caughtAt = null;
    this._setState('IDLE');
    this.idleTimer = 0;
    this.nextIdleAt = this.time + (this.config.idleDelay || 6500) / 1000;
    this._commitKerkDraw('hero', 0, { x: this.home.x, y: this.home.y, mirror: false });
  };

  KeryxHero.prototype._startDive = function (point, fish) {
    if (!point || this.reduced) return false;
    if (this.state !== 'IDLE' && this.state.indexOf('IDLE_') !== 0) return false;
    this._cancelIdleAction();
    this._clearPendingSingle();
    this.lastTap = null;
    this.notes = [];
    this._noteActivity();
    this.nextIdleAt = Infinity;
    if (fish) {
      fish.follow = false;
      fish.frozen = true;
      point = { x: fish.x, y: fish.y };
    }
    this.kerk.target = { x: point.x, y: point.y };
    this.kerk.targetLeft = point.x < this.home.x;
    this.kerk.targetFish = fish || null;
    this.kerk.caught = false;
    this.kerk.caughtColor = fish ? fish.color || 0 : 0;
    this.kerk.stateTime = 0;
    this.kerk.fade = 0;
    this.kerk.fadePrev = null;
    this._setState('TURN_TO_TARGET');
    return true;
  };

  /* ------------------------------------------------------------------------
     Water math / fish
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._maskAlphaAt = function (x, y) {
    var sample = this.sceneMaskSample;
    if (!sample) return 255;
    var rect = this.sceneRect;
    if (!rect || !rect.w || !rect.h) return 0;
    var u = (x - rect.x) / rect.w;
    var v = (y - rect.y) / rect.h;
    if (u < 0 || u > 1 || v < 0 || v > 1) return 0;
    var ix = Math.min(sample.w - 1, Math.max(0, Math.floor(u * sample.w)));
    var iy = Math.min(sample.h - 1, Math.max(0, Math.floor(v * sample.h)));
    return sample.data[(iy * sample.w + ix) * 4 + 3];
  };

  KeryxHero.prototype._isWater = function (x, y) {
    if (!this.water) return false;
    if (!pointInEllipse(x, y, this.water)) return false;
    if (this.sceneMaskSample) return this._maskAlphaAt(x, y) > 58;
    return true;
  };

  KeryxHero.prototype._clampWater = function (x, y) {
    var water = this.water;
    if (!water) return { x: x, y: y };
    var dx = (x - water.cx) / (water.rx * 0.84);
    var dy = (y - water.cy) / (water.ry * 0.84);
    var d = dx * dx + dy * dy;
    if (d > 1) {
      var inv = 1 / Math.sqrt(d);
      dx *= inv;
      dy *= inv;
    }
    var cx = water.cx + dx * water.rx * 0.84;
    var cy = water.cy + dy * water.ry * 0.84;
    if (this.sceneMaskSample) {
      var tries = 0;
      while (!this._isWater(cx, cy) && tries < 22) {
        cx = lerp(cx, water.cx, 0.16);
        cy = lerp(cy, water.cy, 0.16);
        tries += 1;
      }
    }
    return { x: cx, y: cy };
  };

  KeryxHero.prototype._defaultWaterPoint = function () {
    var water = this.water;
    var x = water.cx + water.rx * 0.18;
    var y = water.cy + water.ry * 0.05;
    var p = this._clampWater(x, y);
    if (!this._isWater(p.x, p.y)) p = this._clampWater(water.cx, water.cy);
    return p;
  };

  KeryxHero.prototype._fishAt = function (x, y, radius) {
    var best = null;
    var bestD = radius * radius;
    for (var i = 0; i < this.fish.length; i += 1) {
      var f = this.fish[i];
      var dx = f.x - x;
      var dy = f.y - y;
      var d = dx * dx + dy * dy;
      if (d <= bestD) {
        bestD = d;
        best = f;
      }
    }
    return best;
  };

  KeryxHero.prototype._makeFish = function (x, y, color, options) {
    options = options || {};
    return {
      x: x,
      y: y,
      vx: 0,
      vy: 0,
      tx: x,
      ty: y,
      color: color == null ? 0 : color,
      age: 0,
      phase: Math.random() * TAU,
      dir: 1,
      follow: options.follow !== false,
      frozen: !!options.frozen,
      bubbleAt: 0,
      shiny: Math.random() * 0.16,
      scale: 1
    };
  };

  KeryxHero.prototype._spawnFishAt = function (x, y, options) {
    options = options || {};
    if (!this._isWater(x, y)) return null;
    var point = this._clampWater(x, y);
    if (!options.quiet) this._noteActivity();
    if (this.fish.length >= (this.config.maxFish || 4)) {
      this.fish.shift();
    }
    var color = options.color;
    if (color == null) {
      color = (this.fishColorNext || 0) % 3;
      this.fishColorNext = (this.fishColorNext || 1) + 1;
    }
    var fish = this._makeFish(point.x, point.y, color, options);
    if (this.reduced) fish.age = 1;
    this.fish.push(fish);
    if (!options.quiet) this._addRipple('wave', point.x, point.y, 0, 0.65, 0.28);
    return fish;
  };

  KeryxHero.prototype._seedInitialFish = function () {
    this.fish = [];
    if (!this.water) return;
    var count = this.config.initialFish == null ? 1 : this.config.initialFish;
    for (var i = 0; i < count; i += 1) {
      var p = this._defaultWaterPoint();
      var fish = this._makeFish(p.x, p.y, 0);
      fish.follow = true;
      if (this.reduced) fish.age = 1;
      fish.bubbleAt = Math.random() * 2;
      this.fish.push(fish);
    }
  };

  KeryxHero.prototype._clampAllFish = function () {
    for (var i = 0; i < this.fish.length; i += 1) {
      var f = this.fish[i];
      var p = this._clampWater(f.x, f.y);
      f.x = p.x;
      f.y = p.y;
    }
  };

  KeryxHero.prototype._updateFish = function (dt) {
    if (this.reduced) return;
    var follow = this.config.fishFollow;
    var pointer = this.pointer;
    var baseX = this._isWater(pointer.screenX, pointer.screenY)
      ? pointer.screenX
      : this._clampWater(pointer.screenX, pointer.screenY).x;
    var baseY = this._isWater(pointer.screenX, pointer.screenY)
      ? pointer.screenY
      : this._clampWater(pointer.screenX, pointer.screenY).y;
    for (var i = 0; i < this.fish.length; i += 1) {
      var f = this.fish[i];
      f.age += dt;
      if (f.frozen || !f.follow) continue;
      var ox = Math.cos(i * 2.2 + f.phase) * follow.spacingX;
      var oy = Math.sin(i * 1.8 + f.phase) * follow.spacingY;
      var want = this._clampWater(baseX + ox, baseY + oy);
      f.vx += (want.x - f.x) * follow.stiffness * dt;
      f.vy += (want.y - f.y) * follow.stiffness * dt;
      f.vx *= Math.exp(-follow.damping * dt);
      f.vy *= Math.exp(-follow.damping * dt);
      f.x += f.vx * dt;
      f.y += f.vy * dt;
      var safe = this._clampWater(f.x, f.y);
      f.x = safe.x;
      f.y = safe.y;
      if (f.vx > 8) f.dir = 1;
      else if (f.vx < -8) f.dir = -1;
      var speed = Math.sqrt(f.vx * f.vx + f.vy * f.vy);
      if (speed > 16 && this.bubbles.length < 34) {
        f.bubbleAt -= dt;
        if (f.bubbleAt <= 0) {
          f.bubbleAt = 0.28 + Math.random() * 0.42;
          this.bubbles.push({
            x: f.x - f.dir * this.fishHeight * 0.28 + (Math.random() - 0.5) * 6,
            y: f.y + (Math.random() - 0.5) * 5,
            vx: -f.dir * (3 + Math.random() * 5),
            vy: -(5 + Math.random() * 7),
            age: 0,
            life: 0.8 + Math.random() * 0.5,
            size: 1.2 + Math.random() * 2.1,
            phase: Math.random() * TAU
          });
        }
      }
    }
  };

  /* ------------------------------------------------------------------------
     Notes / ripples / particles
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._spawnNote = function () {
    var k = this.kerk;
    if (!this.sheets.notes || !this.sheets.notes.frames.length) return;
    var w = this.kerkHeight * 0.35;
    var frames = this.sheets.notes.frames.length;
    var order = [0, 2, 1, 3];
    var index = order[(this.noteSerial || 0) % order.length];
    this.noteSerial = (this.noteSerial || 0) + 1;
    var x = (k.draw ? k.draw.x : this.home.x) + w + this.kerkHeight * 0.16;
    var y = (k.draw ? k.draw.y : this.home.y) - this.kerkHeight * 0.14;
    this.notes.push({
      x: x,
      y: y,
      vx: 10 + Math.random() * 18,
      vy: -(20 + Math.random() * 16),
      age: 0,
      life: 1.9 + Math.random() * 0.5,
      frame: Math.min(frames - 1, index),
      rot: (Math.random() - 0.5) * 0.3,
      spin: (Math.random() - 0.5) * 0.7,
      phase: Math.random() * TAU,
      scale: 0.86 + Math.random() * 0.24
    });
  };

  KeryxHero.prototype._updateNotes = function (dt) {
    for (var i = this.notes.length - 1; i >= 0; i -= 1) {
      var n = this.notes[i];
      n.age += dt;
      n.x += n.vx * dt;
      n.y += n.vy * dt;
      n.rot += n.spin * dt;
      if (n.age >= n.life) this.notes.splice(i, 1);
    }
  };

  KeryxHero.prototype._addRipple = function (kind, x, y, frame, lifeFactor, alpha) {
    var water = this.water;
    var size = kind === 'ding'
      ? Math.min(this.width * 0.34, water.rx * 1.55)
      : Math.min(this.width * 0.22, water.rx * 0.86);
    this.ripples.push({
      kind: kind,
      x: x,
      y: y,
      age: 0,
      life: (kind === 'ding' ? 1.25 : 1.0) * (lifeFactor || 1),
      frame: frame || 0,
      size: size,
      alpha: alpha == null ? (kind === 'ding' ? 0.86 : 0.48) : alpha
    });
    if (this.ripples.length > 9) this.ripples.shift();
  };

  KeryxHero.prototype._spawnSplash = function (x, y, count) {
    for (var i = 0; i < count; i += 1) {
      var a = Math.random() * TAU;
      var speed = this.width * (0.012 + Math.random() * 0.018);
      this.splashes.push({
        x: x + (Math.random() - 0.5) * 12,
        y: y + (Math.random() - 0.5) * 4,
        vx: Math.cos(a) * speed,
        vy: -Math.abs(Math.sin(a)) * speed * 0.5 - 4,
        age: 0,
        life: 0.45 + Math.random() * 0.45,
        size: 1.2 + Math.random() * 2.2,
        color: Math.random() < 0.55 ? '#9ff7ff' : '#f5b942'
      });
    }
    if (this.splashes.length > 40) this.splashes.splice(0, this.splashes.length - 40);
  };

  KeryxHero.prototype._spawnGold = function (x, y, count) {
    if (!this.goldParticles) this.goldParticles = [];
    for (var i = 0; i < count; i += 1) {
      var a = Math.random() * TAU;
      var speed = this.width * (0.008 + Math.random() * 0.02);
      this.goldParticles.push({
        x: x + (Math.random() - 0.5) * 10,
        y: y + (Math.random() - 0.5) * 10,
        vx: Math.cos(a) * speed,
        vy: -Math.abs(Math.sin(a)) * speed * 0.5 - 6,
        age: 0,
        life: 0.7 + Math.random() * 0.6,
        size: 1.2 + Math.random() * 2.1,
        color: Math.random() < 0.3 ? '#7ef8ff' : '#ffd525'
      });
    }
    if (this.goldParticles.length > 60) this.goldParticles.splice(0, this.goldParticles.length - 60);
  };

  KeryxHero.prototype._spawnCheck = function (x, y) {
    this.checks.push({ x: x, y: y, age: 0, life: 1.25 });
    if (this.checks.length > 4) this.checks.shift();
  };

  KeryxHero.prototype._updateEffects = function (dt) {
    var i;
    for (i = this.ripples.length - 1; i >= 0; i -= 1) {
      this.ripples[i].age += dt;
      if (this.ripples[i].age >= this.ripples[i].life) this.ripples.splice(i, 1);
    }
    for (i = this.bubbles.length - 1; i >= 0; i -= 1) {
      var b = this.bubbles[i];
      b.age += dt;
      b.x += b.vx * dt;
      b.y += b.vy * dt;
      if (b.age >= b.life) this.bubbles.splice(i, 1);
    }
    for (i = this.splashes.length - 1; i >= 0; i -= 1) {
      var sp = this.splashes[i];
      sp.age += dt;
      sp.x += sp.vx * dt;
      sp.y += sp.vy * dt;
      sp.vy += 24 * dt;
      if (sp.age >= sp.life) this.splashes.splice(i, 1);
    }
    if (this.goldParticles) {
      for (i = this.goldParticles.length - 1; i >= 0; i -= 1) {
        var gp = this.goldParticles[i];
        gp.age += dt;
        gp.x += gp.vx * dt;
        gp.y += gp.vy * dt;
        gp.vy += 14 * dt;
        if (gp.age >= gp.life) this.goldParticles.splice(i, 1);
      }
    }
    for (i = this.checks.length - 1; i >= 0; i -= 1) {
      this.checks[i].age += dt;
      if (this.checks[i].age >= this.checks[i].life) this.checks.splice(i, 1);
    }
  };

  /* ------------------------------------------------------------------------
     Rendering
     ------------------------------------------------------------------------ */

  function drawCover(ctx, image, width, height) {
    var iw = image.naturalWidth || image.width;
    var ih = image.naturalHeight || image.height;
    if (!iw || !ih) return;
    var scale = Math.max(width / iw, height / ih);
    var dw = iw * scale;
    var dh = ih * scale;
    ctx.drawImage(image, (width - dw) / 2, (height - dh) / 2, dw, dh);
  }

  KeryxHero.prototype._draw = function () {
    if (!this.ready || !this.ctx || !this.fxCtx) return;
    if (!this.config.headOnly && !this.kerk) return;
    var w = this.width;
    var h = this.height;
    var dpr = this.dpr;
    var ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
    ctx.clearRect(0, 0, w, h);
    if (this.art.scene) {
      ctx.fillStyle = this.palette ? this.palette.bg : '#06131A';
      ctx.fillRect(0, 0, w, h);
      drawCover(ctx, this.art.scene, w, h);
    } else {
      var bg = ctx.createLinearGradient(0, 0, 0, h);
      bg.addColorStop(0, '#06131A');
      bg.addColorStop(0.55, '#0a2025');
      bg.addColorStop(1, '#041016');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);
    }
    this._drawPetals();

    var fx = this.fxCtx;
    fx.setTransform(dpr, 0, 0, dpr, 0, 0);
    fx.globalAlpha = 1;
    fx.globalCompositeOperation = 'source-over';
    fx.clearRect(0, 0, w, h);
    this._drawWaterLayer(fx);
    if (this.config.headOnly) {
      this._drawHead(fx);
      return;
    }
    this._drawKerk(fx);
    this._drawNotes(fx);
    this._drawChecks(fx);
    this._drawGold(fx);
  };

  KeryxHero.prototype._drawWaterLayer = function (fx) {
    var w = this.width;
    var h = this.height;
    var dpr = this.dpr;
    var pad = this.waterCanvas && this.waterCanvas.width === this.canvas ? null : null;
    if (!this.waterCanvas || this.waterCanvas.width !== this.canvas.width || this.waterCanvas.height !== this.canvas.height) {
      this.waterCanvas = makeCanvas(this.canvas.width, this.canvas.height);
      this.waterCtx = this.waterCanvas.getContext('2d');
    }
    var water = this.waterCtx;
    water.setTransform(1, 0, 0, 1, 0, 0);
    water.globalCompositeOperation = 'source-over';
    water.globalAlpha = 1;
    water.clearRect(0, 0, this.waterCanvas.width, this.waterCanvas.height);
    water.setTransform(dpr, 0, 0, dpr, 0, 0);

    if (this.art.sceneWaterMask) {
      this._drawWaterContents(water, false);
    } else {
      water.save();
      water.beginPath();
      water.ellipse(this.water.cx, this.water.cy, this.water.rx, this.water.ry, 0, 0, TAU);
      water.clip();
      this._drawWaterContents(water, false);
      water.restore();
    }

    if (this.art.sceneWaterMask) {
      water.setTransform(1, 0, 0, 1, 0, 0);
      water.globalCompositeOperation = 'destination-in';
      water.imageSmoothingEnabled = true;
      var rect = this.sceneRect;
      water.drawImage(this.art.sceneWaterMask, rect.x * dpr, rect.y * dpr, rect.w * dpr, rect.h * dpr);
      water.globalCompositeOperation = 'source-over';
    }
    fx.save();
    fx.setTransform(1, 0, 0, 1, 0, 0);
    fx.drawImage(this.waterCanvas, 0, 0);
    fx.restore();
    fx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };

  KeryxHero.prototype._drawWaterContents = function (ctx, clipped) {
    var water = this.water;
    var t = this.time;
    /* soft cyan shimmer */
    var gx = water.cx + Math.sin(t * 0.23) * water.rx * 0.1;
    var gy = water.cy - water.ry * 0.28;
    var g = ctx.createRadialGradient(gx, gy, 0, gx, gy, water.rx * 0.62);
    g.addColorStop(0, 'rgba(34, 211, 238, 0.10)');
    g.addColorStop(0.45, 'rgba(34, 211, 238, 0.025)');
    g.addColorStop(1, 'rgba(34, 211, 238, 0)');
    ctx.save();
    ctx.fillStyle = g;
    ctx.fillRect(water.cx - water.rx, water.cy - water.ry * 1.2, water.rx * 2, water.ry * 2.4);
    ctx.restore();

    this._drawKerkReflection(ctx);
    this._drawFish(ctx);
    this._drawRipples(ctx);
    this._drawSplashes(ctx);
    this._drawBubbles(ctx);
  };

  KeryxHero.prototype._drawKerkReflection = function (ctx) {
    var draw = this.kerk && this.kerk.draw;
    if (!draw) return;
    if (this.state !== 'IDLE' && this.state.indexOf('IDLE_') !== 0 && this.state !== 'TURN_TO_TARGET') return;
    var frame = draw.frame;
    if (!frame) return;
    var water = this.water;
    var alpha = this.reduced ? 0.07 : 0.10;
    var scale = draw.scale * 0.82;
    var x = clamp(draw.x, water.cx - water.rx * 0.6, water.cx + water.rx * 0.6);
    var y = water.cy + water.ry * 0.28;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(x, y);
    ctx.scale(1, -1);
    ctx.scale(draw.mirror ? -1 : 1, 1);
    ctx.translate(0, 0);
    ctx.drawImage(frame.canvas, -frame.w / 2 * scale, -frame.h / 2 * scale, frame.w * scale, frame.h * scale);
    ctx.restore();
  };

  KeryxHero.prototype._fishFrame = function (fish) {
    var sheet = this.sheets.fish;
    if (!sheet || !sheet.frames || !sheet.frames.length) return null;
    var idx = Math.min(sheet.frames.length - 1, Math.max(0, fish.color || 0));
    return sheet.frames[idx];
  };

  KeryxHero.prototype._drawFishSprite = function (ctx, frame, x, y, height, dir, alpha, angle) {
    if (!frame) {
      /* tiny coded fish fallback: not a voxel, just a glowing seed */
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(dir, 1);
      ctx.fillStyle = '#ffd525';
      ctx.beginPath();
      ctx.ellipse(0, 0, height * 0.48, height * 0.28, 0, 0, TAU);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(-height * 0.4, 0);
      ctx.lineTo(-height * 0.75, -height * 0.28);
      ctx.lineTo(-height * 0.75, height * 0.28);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
      return;
    }
    var scale = height / frame.h;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(x, y);
    ctx.rotate(angle || 0);
    ctx.scale(dir * scale, scale * 0.82);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(frame.canvas, -frame.w / 2, -frame.h / 2);
    ctx.restore();
  };

  KeryxHero.prototype._drawFish = function (ctx) {
    var height = this.fishHeight;
    for (var i = 0; i < this.fish.length; i += 1) {
      var f = this.fish[i];
      var frame = this._fishFrame(f);
      var alpha = clamp(f.age / 0.3, 0, 1);
      var bob = Math.sin(f.age * 3.1 + f.phase) * 1.4;
      var angle = Math.sin(f.age * 2.7 + f.phase) * 0.045 + clamp(f.vy * 0.002, -0.08, 0.08);
      ctx.save();
      ctx.globalAlpha = 0.26 * alpha;
      ctx.fillStyle = '#021015';
      ctx.beginPath();
      ctx.ellipse(f.x, f.y + height * 0.34, height * 0.58, height * 0.17, 0, 0, TAU);
      ctx.fill();
      ctx.restore();
      this._drawFishSprite(ctx, frame, f.x, f.y + bob, height, f.dir, alpha, angle);
    }
  };

  KeryxHero.prototype._drawRipples = function (ctx) {
    for (var i = 0; i < this.ripples.length; i += 1) {
      var r = this.ripples[i];
      var t = clamp(r.age / r.life, 0, 1);
      var alpha = r.alpha * Math.sin(Math.min(1, t * 1.15) * Math.PI);
      var sheet = r.kind === 'ding' ? this.sheets.rippleDing : this.sheets.waterRipples;
      if (!sheet || !sheet.frames.length) continue;
      var frame = sheet.frames[Math.min(sheet.frames.length - 1, r.frame || 0)];
      if (!frame) continue;
      var width = r.size * (0.78 + 0.45 * t);
      var height = width * (frame.h / frame.w) * (r.kind === 'ding' ? 0.65 : 0.58);
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = alpha;
      ctx.translate(r.x, r.y);
      ctx.scale(1, 0.74);
      ctx.drawImage(frame.canvas, -width / 2, -height / 2, width, height);
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawSplashes = function (ctx) {
    for (var i = 0; i < this.splashes.length; i += 1) {
      var s = this.splashes[i];
      var t = clamp(s.age / s.life, 0, 1);
      var alpha = (1 - t) * 0.72;
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = alpha;
      ctx.fillStyle = s.color;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.size * (1 - t * 0.35), 0, TAU);
      ctx.fill();
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawBubbles = function (ctx) {
    for (var i = 0; i < this.bubbles.length; i += 1) {
      var b = this.bubbles[i];
      var t = clamp(b.age / b.life, 0, 1);
      var alpha = Math.sin(Math.min(1, t * 1.2) * Math.PI) * 0.42;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = '#9ff7ff';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(b.x, b.y, b.size, 0, TAU);
      ctx.stroke();
      ctx.fillStyle = 'rgba(159,247,255,0.18)';
      ctx.fill();
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawKerkFrame = function (ctx, draw, alpha, iconFallback) {
    if (!draw) return;
    if (!draw.frame) {
      if (this.art.kerkIcon) {
        var ih = this.kerkHeight;
        var iw = ih * (this.art.kerkIcon.naturalWidth || this.art.kerkIcon.width) /
          (this.art.kerkIcon.naturalHeight || this.art.kerkIcon.height);
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.translate(draw.x, draw.y);
        ctx.scale(draw.mirror ? -1 : 1, 1);
        ctx.drawImage(this.art.kerkIcon, -iw / 2, -ih / 2, iw, ih);
        ctx.restore();
      }
      return;
    }
    var f = draw.frame;
    var s = draw.scale;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(draw.x, draw.y + (draw.bob || 0));
    ctx.rotate(draw.rotate || 0);
    if (draw.shearX) ctx.transform(1, 0, draw.shearX, 1, 0, 0);
    ctx.scale((draw.mirror ? -1 : 1) * s * (draw.scaleX == null ? 1 : draw.scaleX), s * (draw.scaleY == null ? 1 : draw.scaleY));
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(f.canvas, -f.w / 2, -f.h / 2);
    ctx.restore();
  };

  KeryxHero.prototype._drawKerk = function (ctx) {
    var k = this.kerk;
    if (!k || !k.draw) return;
    if (k.fadePrev && k.fade < this.config.frameFade) {
      var pa = 1 - clamp(k.fade / this.config.frameFade, 0, 1);
      this._drawKerkFrame(ctx, k.fadePrev, pa);
    }
    this._drawKerkFrame(ctx, k.draw, k.draw.alpha == null ? 1 : k.draw.alpha);

    if (this.state === 'IDLE_TILT' && this.idleAction) {
      var t = clamp((this.time - this.idleAction.start) / this.idleAction.duration, 0, 1);
      var gl = Math.sin(Math.min(1, t * 1.4) * Math.PI);
      var gx = k.draw.x + this.kerkHeight * 0.14;
      var gy = k.draw.y - this.kerkHeight * 0.16;
      var grad = ctx.createRadialGradient(gx, gy, 0, gx, gy, this.kerkHeight * 0.09);
      grad.addColorStop(0, 'rgba(255,244,190,' + (0.85 * gl) + ')');
      grad.addColorStop(0.35, 'rgba(255,213,37,' + (0.35 * gl) + ')');
      grad.addColorStop(1, 'rgba(255,213,37,0)');
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(gx, gy, this.kerkHeight * 0.1, 0, TAU);
      ctx.fill();
      ctx.restore();
    }

    if (this.state === 'CATCH_FISH' || this.state === 'RISE_BACK') {
      this._drawCaughtCodeFish(ctx);
    }
  };

  KeryxHero.prototype._drawCaughtCodeFish = function (ctx) {
    var draw = this.kerk && this.kerk.draw;
    if (!draw || !draw.frame) return;
    var anchor = DIVE_FISH[draw.index];
    if (!anchor) return;
    var p = this._frameCellPoint(draw, anchor.x, anchor.y);
    var frame = this.sheets.fish && this.sheets.fish.frames.length
      ? this.sheets.fish.frames[Math.min(this.sheets.fish.frames.length - 1, this.kerk.caughtColor || 0)]
      : null;
    this._drawFishSprite(ctx, frame, p.x, p.y, this.fishHeight * 0.96, this.kerk.targetLeft ? -1 : 1, 0.98, 0);
  };

  KeryxHero.prototype._drawNotes = function (ctx) {
    var sheet = this.sheets.notes;
    if (!sheet || !sheet.frames.length) return;
    for (var i = 0; i < this.notes.length; i += 1) {
      var n = this.notes[i];
      var frame = sheet.frames[Math.min(sheet.frames.length - 1, n.frame || 0)];
      if (!frame) continue;
      var t = clamp(n.age / n.life, 0, 1);
      var alpha = clamp(n.age / 0.26, 0, 1) * (1 - clamp((t - 0.68) / 0.32, 0, 1));
      if (alpha <= 0.01) continue;
      var scale = (this.noteHeight / frame.h) * n.scale;
      var x = n.x + Math.sin(n.age * 1.7 + n.phase) * (this.narrow ? 3 : 6);
      var y = n.y + Math.sin(n.age * 2.1 + n.phase) * 2;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.translate(x, y);
      ctx.rotate(n.rot + Math.sin(n.age * 1.7 + n.phase) * 0.08);
      ctx.scale(scale, scale);
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(frame.canvas, -frame.w / 2, -frame.h / 2);
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawChecks = function (ctx) {
    for (var i = 0; i < this.checks.length; i += 1) {
      var c = this.checks[i];
      var t = clamp(c.age / c.life, 0, 1);
      var alpha = clamp(c.age / 0.12, 0, 1) * (1 - clamp((t - 0.65) / 0.35, 0, 1));
      var size = this.narrow ? 20 : 28;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = '#ffd525';
      ctx.lineWidth = 2.6;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.shadowColor = 'rgba(255,213,37,0.55)';
      ctx.shadowBlur = 12;
      ctx.beginPath();
      ctx.moveTo(c.x - size * 0.36, c.y);
      ctx.lineTo(c.x - size * 0.06, c.y + size * 0.3);
      ctx.lineTo(c.x + size * 0.48, c.y - size * 0.34);
      ctx.stroke();
      ctx.restore();
    }
  };

  KeryxHero.prototype._drawGold = function (ctx) {
    if (!this.goldParticles) return;
    var i;
    for (i = 0; i < this.goldParticles.length; i += 1) {
      var g = this.goldParticles[i];
      var t = clamp(g.age / g.life, 0, 1);
      ctx.save();
      ctx.globalAlpha = (1 - t) * 0.9;
      ctx.fillStyle = g.color;
      ctx.fillRect(g.x - g.size / 2, g.y - g.size / 2, g.size, g.size);
      ctx.restore();
    }
  };

  /* ------------------------------------------------------------------------
     Input
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._clearLastTap = function () {
    if (this.lastTapClear) {
      global.clearTimeout(this.lastTapClear);
      this.lastTapClear = null;
    }
    this.lastTap = null;
  };

  KeryxHero.prototype._setPointerFromPoint = function (pt) {
    if (!pt) return;
    this.pointer.screenX = pt.x;
    this.pointer.screenY = pt.y;
    this.pointer.tx = clamp((pt.x / this.width) * 2 - 1, -1, 1);
    this.pointer.ty = clamp((pt.y / this.height) * 2 - 1, -1, 1);
  };

  KeryxHero.prototype._onPointerDown = function (event) {
    if (this.config.headOnly) return;
    if (!this.ready) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    var pt = this._eventPoint(event);
    if (!pt) return;
    this._setPointerFromPoint(pt);
    if (this.reduced) {
      if (this._isUI(event.target)) return;
      this.tap = { id: event.pointerId, x: pt.x, y: pt.y, time: nowMs(), moved: false };
      return;
    }
    if (!this._canInteract()) return;
    if (this._isUI(event.target)) return;
    this._noteActivity();
    this.tap = { id: event.pointerId, x: pt.x, y: pt.y, time: nowMs(), moved: false };
  };

  KeryxHero.prototype._onPointerMove = function (event) {
    if (!this.ready) return;
    var pt = this._eventPoint(event);
    if (!pt) return;
    this._setPointerFromPoint(pt);
    if (this.config.headOnly) return;
    if (this.tap && this.tap.id === event.pointerId) {
      var dx = pt.x - this.tap.x;
      var dy = pt.y - this.tap.y;
      if (Math.sqrt(dx * dx + dy * dy) > this.config.tapMoveTolerance) this.tap.moved = true;
    }
    if (!this.reduced) {
      var last = this.lastActivityPoint;
      if (!last) {
        this.lastActivityPoint = { x: pt.x, y: pt.y };
      } else {
        var ddx = pt.x - last.x;
        var ddy = pt.y - last.y;
        if (ddx * ddx + ddy * ddy > 196) {
          this.lastActivityPoint = { x: pt.x, y: pt.y };
          this._noteActivity();
        }
      }
    }
  };

  KeryxHero.prototype._onPointerLeave = function () {
    if (!this.ready) return;
    this.pointer.tx = 0;
    this.pointer.ty = 0;
    if (this.water) {
      this.pointer.screenX = this.water.cx;
      this.pointer.screenY = this.water.cy;
    }
    if (this.tap) this.tap.moved = true;
  };

  KeryxHero.prototype._onPointerCancel = function () {
    this.tap = null;
  };

  KeryxHero.prototype._clearLastTapTimer = function () {
    if (this.lastTapClear) {
      global.clearTimeout(this.lastTapClear);
      this.lastTapClear = null;
    }
  };

  KeryxHero.prototype._armLastTap = function (pt) {
    var self = this;
    this._clearLastTapTimer();
    this.lastTap = { time: nowMs(), x: pt.x, y: pt.y };
    this.lastTapClear = global.setTimeout(function () { self.lastTap = null; self.lastTapClear = null; }, this.config.doubleClickMs + 60);
  };

  KeryxHero.prototype._isDoubleTap = function (pt) {
    if (!this.lastTap) return false;
    var dt = nowMs() - this.lastTap.time;
    var dx = pt.x - this.lastTap.x;
    var dy = pt.y - this.lastTap.y;
    return dt <= this.config.doubleClickMs && Math.sqrt(dx * dx + dy * dy) <= this.config.doubleClickDistance;
  };

  KeryxHero.prototype._scheduleSingle = function (pt, hit) {
    var self = this;
    var token = {};
    this._clearPendingSingle();
    this.pendingSingle = {
      token: token,
      timer: global.setTimeout(function () {
        if (!self.pendingSingle || self.pendingSingle.token !== token) return;
        self.pendingSingle = null;
        if (!self.ready || self.reduced || self.paused) return;
        if (self.state !== 'IDLE' && self.state.indexOf('IDLE_') !== 0) return;
        if (!self._isWater(pt.x, pt.y)) return;
        self._noteActivity();
        var f = self._fishAt(pt.x, pt.y, self.config.fishHitRadius) || hit || null;
        if (f) {
          self._addRipple('wave', pt.x, pt.y, 0, 0.72, 0.34);
        } else {
          self._spawnFishAt(pt.x, pt.y, { quiet: false });
        }
      }, this.config.singleClickDelay)
    };
  };

  KeryxHero.prototype._handleTap = function (pt, hit) {
    if (this.state !== 'IDLE' && this.state.indexOf('IDLE_') !== 0) return;
    if (!this._isWater(pt.x, pt.y)) return;
    if (!hit) hit = this._fishAt(pt.x, pt.y, this.config.fishHitRadius);
    if (this._isDoubleTap(pt)) {
      this._clearPendingSingle();
      this._clearLastTap();
      this._noteActivity();
      var target = hit;
      if (!target) target = this._spawnFishAt(pt.x, pt.y, { color: 0, frozen: true, quiet: true });
      if (!target) return;
      target.follow = false;
      target.frozen = true;
      this._startDive({ x: target.x, y: target.y }, target);
      return;
    }
    this._armLastTap(pt);
    this._scheduleSingle(pt, hit);
  };

  KeryxHero.prototype._freezeReducedFeedback = function () {
    for (var i = 0; i < this.fish.length; i += 1) this.fish[i].age = Math.max(this.fish[i].age, 1);
    for (var j = 0; j < this.ripples.length; j += 1) {
      if (this.ripples[j].age <= 0) this.ripples[j].age = this.ripples[j].life * 0.25;
    }
    for (var k = 0; k < this.checks.length; k += 1) {
      if (this.checks[k].age <= 0) this.checks[k].age = this.checks[k].life * 0.25;
    }
  };

  KeryxHero.prototype._handleReducedTap = function (pt) {
    if (!this._isWater(pt.x, pt.y)) return;
    var hit = this._fishAt(pt.x, pt.y, this.config.fishHitRadius);
    if (this._isDoubleTap(pt)) {
      this._clearLastTap();
      this._addRipple('ding', pt.x, pt.y);
      this._addRipple('wave', pt.x, pt.y, hit ? 1 : 0);
      this._spawnCheck(pt.x, pt.y);
      this._freezeReducedFeedback();
      this._draw();
      return;
    }
    this._armLastTap(pt);
    if (!hit) this._spawnFishAt(pt.x, pt.y, { color: (this.fishColorNext || 0) % 3, quiet: true });
    this._addRipple('wave', pt.x, pt.y, 0, 0.7, 0.32);
    this._freezeReducedFeedback();
    this._draw();
  };

  KeryxHero.prototype._onPointerUp = function (event) {
    if (this.config.headOnly) return;
    if (!this.ready) return;
    var down = this.tap;
    if (!down) return;
    if (event && down.id !== event.pointerId) return;
    this.tap = null;
    var pt = this._eventPoint(event);
    if (!pt) return;
    var dx = pt.x - down.x;
    var dy = pt.y - down.y;
    if (down.moved || Math.sqrt(dx * dx + dy * dy) > this.config.tapMoveTolerance) return;
    if (nowMs() - down.time > 720) return;
    if (this._isUI(event.target)) return;
    if (!this._isWater(pt.x, pt.y)) return;
    if (this.reduced) {
      this._handleReducedTap(pt);
      return;
    }
    if (!this._canInteract()) return;
    this._handleTap(pt, this._fishAt(pt.x, pt.y, this.config.fishHitRadius));
  };

  /* ------------------------------------------------------------------------
     Controls / sound
     ------------------------------------------------------------------------ */

  KeryxHero.prototype._audioGateOn = function () {
    return !!(this.soundOn && this._audioUnlocked && !this.reduced && !this.paused && this.inView && this.visible && this.focused);
  };

  KeryxHero.prototype._updateAudioGate = function () {
    if (!this._audioMaster || !this.audioCtx) return;
    try {
      this._audioMaster.gain.value = this._audioGateOn() ? 1 : 0;
    } catch (error) {}
  };

  KeryxHero.prototype._saveSoundPref = function () {
    try {
      if (global.localStorage) global.localStorage.setItem(this.config.audioStorageKey || 'keryx.hero.sound', this.soundOn ? 'on' : 'off');
    } catch (error) {}
  };

  KeryxHero.prototype._ensureAudio = function () {
    if (this.audioCtx) return this.audioCtx;
    var AC = global.AudioContext || global.webkitAudioContext;
    if (!AC) return null;
    try {
      this.audioCtx = new AC();
      var bus = this.audioCtx.createGain();
      bus.gain.value = this._audioGateOn() ? 1 : 0;
      bus.connect(this.audioCtx.destination);
      this._audioMaster = bus;
    } catch (error) {
      this.audioCtx = null;
      this._audioMaster = null;
    }
    return this.audioCtx;
  };

  KeryxHero.prototype._playTone = function (kind) {
    if (!this.soundOn) return;
    var ac = this._ensureAudio();
    if (!ac) return;
    try {
      if (ac.state === 'suspended') {
        ac.resume();
        return;
      }
      var t = ac.currentTime;
      var master = ac.createGain();
      master.gain.value = Math.max(0, Math.min(1, this.config.volume == null ? 0.12 : this.config.volume));
      master.connect(this._audioMaster || ac.destination);
      if (kind === 'ding') {
        var o1 = ac.createOscillator();
        var o2 = ac.createOscillator();
        var g1 = ac.createGain();
        o1.type = 'sine';
        o2.type = 'triangle';
        o1.frequency.setValueAtTime(880, t);
        o2.frequency.setValueAtTime(1320, t);
        g1.gain.setValueAtTime(0.12, t);
        g1.gain.exponentialRampToValueAtTime(0.001, t + 0.38);
        o1.connect(g1);
        o2.connect(g1);
        g1.connect(master);
        o1.start(t);
        o2.start(t);
        o1.stop(t + 0.4);
        o2.stop(t + 0.4);
      } else {
        var o = ac.createOscillator();
        var g = ac.createGain();
        o.type = 'sine';
        o.frequency.setValueAtTime(1280, t);
        o.frequency.exponentialRampToValueAtTime(1960, t + 0.11);
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(0.06, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
        o.connect(g);
        g.connect(master);
        o.start(t);
        o.stop(t + 0.18);
      }
    } catch (error) {
      /* audio is optional */
    }
  };

  KeryxHero.prototype._ensureWater = function () {
    var ac = this._ensureAudio();
    if (!ac) return null;
    if (this._waterGain) return ac;
    try {
      var sr = ac.sampleRate;
      var length = Math.floor(sr * 4.0);
      var buffer = ac.createBuffer(2, length, sr);
      var b0 = 0;
      var b1 = 0;
      var b2 = 0;
      var b3 = 0;
      var b4 = 0;
      var b5 = 0;
      var b6 = 0;
      for (var ch = 0; ch < 2; ch += 1) {
        var data = buffer.getChannelData(ch);
        for (var i = 0; i < length; i += 1) {
          var white = Math.random() * 2 - 1;
          b0 = 0.99886 * b0 + white * 0.0555179;
          b1 = 0.99332 * b1 + white * 0.0750759;
          b2 = 0.96900 * b2 + white * 0.1538520;
          b3 = 0.86650 * b3 + white * 0.3104856;
          b4 = 0.55000 * b4 + white * 0.5329522;
          b5 = -0.7616 * b5 - white * 0.0168980;
          data[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.11;
          b6 = white * 0.115926;
        }
      }
      var source = ac.createBufferSource();
      source.buffer = buffer;
      source.loop = true;
      var hp = ac.createBiquadFilter();
      hp.type = 'highpass';
      hp.frequency.value = 480;
      hp.Q.value = 0.5;
      var lp = ac.createBiquadFilter();
      lp.type = 'lowpass';
      lp.frequency.value = 3800;
      lp.Q.value = 0.35;
      var gain = ac.createGain();
      gain.gain.value = 0.0001;
      source.connect(hp);
      hp.connect(lp);
      lp.connect(gain);
      gain.connect(this._audioMaster || ac.destination);

      var source2 = ac.createBufferSource();
      source2.buffer = buffer;
      source2.loop = true;
      source2.playbackRate.value = 1.09;
      var bp2 = ac.createBiquadFilter();
      bp2.type = 'bandpass';
      bp2.frequency.value = 1250;
      bp2.Q.value = 0.85;
      var gain2 = ac.createGain();
      gain2.gain.value = 0.0001;
      source2.connect(bp2);
      bp2.connect(gain2);
      gain2.connect(this._audioMaster || ac.destination);

      var source3 = ac.createBufferSource();
      source3.buffer = buffer;
      source3.loop = true;
      source3.playbackRate.value = 1.17;
      var bp3 = ac.createBiquadFilter();
      bp3.type = 'bandpass';
      bp3.frequency.value = 3100;
      bp3.Q.value = 1.05;
      var gain3 = ac.createGain();
      gain3.gain.value = 0.0001;
      source3.connect(bp3);
      bp3.connect(gain3);
      gain3.connect(this._audioMaster || ac.destination);

      var lfo = ac.createOscillator();
      var lfoGain = ac.createGain();
      lfo.frequency.value = 0.09;
      lfoGain.gain.value = 0.005;
      lfo.connect(lfoGain);
      lfoGain.connect(gain.gain);
      lfo.start();

      var lfo2 = ac.createOscillator();
      var lfo2Gain = ac.createGain();
      lfo2.frequency.value = 0.21;
      lfo2Gain.gain.value = 0.0035;
      lfo2.connect(lfo2Gain);
      lfo2Gain.connect(gain2.gain);
      lfo2Gain.connect(gain3.gain);
      lfo2.start();

      source.start();
      source2.start();
      source3.start();
      this._waterGain = gain;
      this._waterGain2 = gain2;
      this._waterGain3 = gain3;
      this._waterLfo = lfo;
      this._waterLfo2 = lfo2;
      this._waterSources = [source, source2, source3];
    } catch (error) {
      this._waterGain = null;
      this._waterGain2 = null;
      this._waterGain3 = null;
      this._waterLfo = null;
      this._waterLfo2 = null;
      this._waterSources = [];
    }
    return ac;
  };

  KeryxHero.prototype._startWater = function () {
    if (!this.soundOn || this.reduced || this.paused || !this.inView || !this.visible || !this.focused) return;
    var ac = this._ensureAudio();
    if (!ac) return;
    if (ac.state === 'suspended') {
      try { ac.resume(); } catch (error) {}
      return;
    }
    if (!this._audioUnlocked) return;
    ac = this._ensureWater();
    if (!ac || !this._waterGain) return;
    var base = Math.max(0, Math.min(1, this.config.masterVolume == null ? (this.config.volume == null ? 0.34 : this.config.volume) : this.config.masterVolume));
    var target = base * Math.max(0, Math.min(1, this.config.waterVolume == null ? 0.12 : this.config.waterVolume));
    var t = ac.currentTime;
    try {
      this._waterGain.gain.cancelScheduledValues(t);
      this._waterGain.gain.setTargetAtTime(target * 0.42, t, 0.9);
      this._waterGain2.gain.cancelScheduledValues(t);
      this._waterGain2.gain.setTargetAtTime(target * 0.28, t, 0.9);
      if (this._waterGain3) {
        this._waterGain3.gain.cancelScheduledValues(t);
        this._waterGain3.gain.setTargetAtTime(target * 0.14, t, 0.9);
      }
      this._waterActive = true;
      if (!this._waterNextBubbleAt || this._waterNextBubbleAt < this.time) {
        this._waterNextBubbleAt = this.time + 0.25 + Math.random() * 0.35;
      }
    } catch (error) {}
  };

  KeryxHero.prototype._stopWater = function () {
    this._waterActive = false;
    if (!this._waterGain || !this.audioCtx) return;
    var t = this.audioCtx.currentTime;
    try {
      this._waterGain.gain.cancelScheduledValues(t);
      this._waterGain.gain.setTargetAtTime(0.0001, t, 0.35);
      if (this._waterGain2) {
        this._waterGain2.gain.cancelScheduledValues(t);
        this._waterGain2.gain.setTargetAtTime(0.0001, t, 0.35);
      }
      if (this._waterGain3) {
        this._waterGain3.gain.cancelScheduledValues(t);
        this._waterGain3.gain.setTargetAtTime(0.0001, t, 0.35);
      }
    } catch (error) {}
  };

  KeryxHero.prototype._updateWaterBubbles = function () {
    if (!this._waterActive || !this._audioUnlocked) return;
    if (this.time < this._waterNextBubbleAt) return;
    this._spawnWaterBubble();
    if (Math.random() < 0.16) this._spawnWaterBubble();
    this._waterNextBubbleAt = this.time + 0.10 + Math.random() * 0.34;
  };

  KeryxHero.prototype._spawnWaterBubble = function () {
    if (!this.soundOn || !this._waterActive) return;
    var ac = this._ensureAudio();
    if (!ac || ac.state !== 'running') return;
    try {
      var base = Math.max(0, Math.min(1, this.config.masterVolume == null ? (this.config.volume == null ? 0.34 : this.config.volume) : this.config.masterVolume)) *
        Math.max(0, Math.min(1, this.config.waterVolume == null ? 0.12 : this.config.waterVolume));
      var t = ac.currentTime + 0.01;
      var dur = 0.028 + Math.random() * 0.055;
      var f0 = 780 + Math.random() * 1500;
      var f1 = f0 * (1.12 + Math.random() * 0.62);
      var o = ac.createOscillator();
      var g = ac.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(f0, t);
      o.frequency.exponentialRampToValueAtTime(f1, t + dur);
      var peak = base * (0.30 + Math.random() * 0.38);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(peak, t + 0.008);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g);
      if (ac.createStereoPanner) {
        var pan = ac.createStereoPanner();
        pan.pan.value = (Math.random() - 0.5) * 0.9;
        g.connect(pan);
        pan.connect(this._audioMaster || ac.destination);
      } else {
        g.connect(this._audioMaster || ac.destination);
      }
      o.start(t);
      o.stop(t + dur + 0.02);
    } catch (error) {}
  };

  KeryxHero.prototype._syncAmbience = function () {
    if (this.soundOn && this._audioUnlocked && !this.reduced && !this.paused && this.inView && this.visible && this.focused) {
      this._startWater();
    } else {
      this._stopWater();
    }
    this._updateAudioGate();
  };

  KeryxHero.prototype._playBirdCall = function () {
    if (!this.soundOn) return;
    var ac = this._ensureAudio();
    if (!ac) return;
    if (ac.state === 'suspended') {
      try { ac.resume(); } catch (error) {}
      return;
    }
    this._audioUnlocked = true;
    this._syncAmbience();
    try {
      var self = this;
      var base = Math.max(0, Math.min(1, this.config.volume == null ? 0.34 : this.config.volume));
      var now = ac.currentTime;
      var patterns = [
        [{ f0: 2500, f1: 3200, dur: 0.10, gap: 0.11, gain: 0.070 }, { f0: 3000, f1: 2400, dur: 0.16, gap: 0, gain: 0.058 }],
        [{ f0: 2800, f1: 3350, dur: 0.08, gap: 0.09, gain: 0.065 }, { f0: 2800, f1: 3350, dur: 0.08, gap: 0.09, gain: 0.060 }, { f0: 3100, f1: 2700, dur: 0.13, gap: 0, gain: 0.052 }],
        [{ f0: 3300, f1: 3700, dur: 0.07, gap: 0.07, gain: 0.058 }, { f0: 3400, f1: 3800, dur: 0.07, gap: 0.07, gain: 0.055 }, { f0: 3500, f1: 3900, dur: 0.07, gap: 0.07, gain: 0.052 }, { f0: 3300, f1: 2800, dur: 0.12, gap: 0, gain: 0.048 }],
        [{ f0: 2200, f1: 2700, dur: 0.12, gap: 0.13, gain: 0.072 }, { f0: 2800, f1: 3200, dur: 0.12, gap: 0, gain: 0.058 }],
        [{ f0: 3000, f1: 2500, dur: 0.15, gap: 0.10, gain: 0.065 }, { f0: 2600, f1: 3000, dur: 0.10, gap: 0.08, gain: 0.060 }, { f0: 3000, f1: 3600, dur: 0.12, gap: 0, gain: 0.055 }]
      ];
      var phrases = Math.random() < 0.30 ? 2 : 1;
      for (var p = 0; p < phrases; p += 1) {
        var phraseStart = now + 0.05 + p * (0.36 + Math.random() * 0.32);
        var master = ac.createGain();
        master.gain.value = base * (p ? 0.55 : 1);
        var pan = null;
        if (ac.createStereoPanner) {
          pan = ac.createStereoPanner();
          pan.pan.value = (Math.random() - 0.5) * 0.8;
          master.connect(pan);
          pan.connect(this._audioMaster || ac.destination);
        } else {
          master.connect(this._audioMaster || ac.destination);
        }
        var pattern = patterns[Math.floor(Math.random() * patterns.length)];
        var when = phraseStart;
        for (var i = 0; i < pattern.length; i += 1) {
          var syl = pattern[i];
          var o1 = ac.createOscillator();
          var o2 = ac.createOscillator();
          var g = ac.createGain();
          var h = ac.createGain();
          o1.type = 'sine';
          o2.type = 'triangle';
          o1.frequency.setValueAtTime(syl.f0, when);
          o1.frequency.exponentialRampToValueAtTime(syl.f1, when + syl.dur);
          o2.frequency.setValueAtTime(syl.f0 * 1.5, when);
          o2.frequency.exponentialRampToValueAtTime(syl.f1 * 1.5, when + syl.dur);
          h.gain.value = 0.08;
          g.gain.setValueAtTime(0.0001, when);
          g.gain.exponentialRampToValueAtTime(syl.gain, when + 0.012);
          g.gain.exponentialRampToValueAtTime(0.0001, when + syl.dur);
          var lfo = ac.createOscillator();
          var lfoGain = ac.createGain();
          lfo.frequency.value = 28 + Math.random() * 34;
          lfoGain.gain.value = (syl.f1 - syl.f0) * 0.015 + 24;
          lfo.connect(lfoGain);
          lfoGain.connect(o1.frequency);
          lfoGain.connect(o2.frequency);
          o1.connect(g);
          o2.connect(h);
          h.connect(g);
          g.connect(master);
          o1.start(when);
          o2.start(when);
          lfo.start(when);
          o1.stop(when + syl.dur + 0.03);
          o2.stop(when + syl.dur + 0.03);
          lfo.stop(when + syl.dur + 0.03);
          when += syl.dur + syl.gap;
        }
      }
    } catch (error) {
      /* audio is optional */
    }
  };

  KeryxHero.prototype._unlockAudio = function (event) {
    if (this._audioUnlocked) return;
    if (event && event.target && event.target.closest && event.target.closest('[data-keryx-sound]')) return;
    var ac = this._ensureAudio();
    if (!ac) return;
    var self = this;
    if (ac.state === 'suspended') {
      try {
        ac.resume().then(function () {
          self._audioUnlocked = true;
          self._updateAudioGate();
          self._syncAmbience();
        }).catch(function () {});
      } catch (error) {}
    } else {
      this._audioUnlocked = true;
      this._updateAudioGate();
      this._syncAmbience();
    }
  };

  KeryxHero.prototype._toggleSound = function () {
    this.focused = true;
    /* After a reload the stored state may be "on" while the browser still
       blocks audio. The first click on an already-on button must unlock and
       keep sound on, not mute it. */
    if (this.soundOn && !this._audioUnlocked) {
      this._unlockAudio();
      return;
    }
    this.soundOn = !this.soundOn;
    this._saveSoundPref();
    this._setSoundUI();
    if (!this.soundOn) {
      this._stopWater();
      this._updateAudioGate();
      return;
    }
    var self = this;
    var ac = this._ensureAudio();
    if (ac && ac.state === 'suspended') {
      try {
        ac.resume().then(function () {
          self._audioUnlocked = true;
          self._updateAudioGate();
          self._syncAmbience();
        }).catch(function () {});
      } catch (error) {}
    } else if (ac) {
      this._audioUnlocked = true;
      this._updateAudioGate();
    }
    this._syncAmbience();
  };

  KeryxHero.prototype._togglePause = function () {
    if (!this.ready || this.reduced) return;
    this.paused = !this.paused;
    this.playing = !this.paused;
    this._setPlayingUI();
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
    if (this.paused) {
      this._stopLoop();
      this._draw();
    } else {
      this.lastTimestamp = 0;
      this._startLoop();
    }
    this._syncAmbience();
  };

  KeryxHero.prototype._replay = function () {
    if (!this.ready || this.reduced) return;
    if (this.config.headOnly) {
      this.notes = [];
      this.paused = false;
      this.playing = true;
      this.time = 0;
      this.lastTimestamp = 0;
      this.headNoteSerial = 0;
      this.headNextNoteAt = this.time + 2.2;
      this.birdNextAt = this.time + 2.2;
      this.el.setAttribute('data-keryx-interactive', 'false');
      this._setPlayingUI();
      this._draw();
      this._startLoop();
      this._syncAmbience();
      return;
    }
    this._clearPendingSingle();
    this._clearLastTap();
    this.notes = [];
    this.ripples = [];
    this.bubbles = [];
    this.splashes = [];
    this.checks = [];
    this.goldParticles = [];
    this.checked = false;
    this.paused = false;
    this.playing = true;
    this.time = 0;
    this.lastTimestamp = 0;
    this._resetToIdle();
    this._seedInitialFish();
    this.el.setAttribute('data-keryx-interactive', this._canInteract() ? 'true' : 'false');
    this._setPlayingUI();
    this._draw();
    this._startLoop();
  };

  KeryxHero.prototype.replay = function () { this._replay(); };

  KeryxHero.prototype.getState = function () { return this.state; };

  KeryxHero.prototype.getFish = function () { return this.fish.length; };

  KeryxHero.prototype.triggerWaterTap = function (x, y) {
    if (this.config.headOnly) return false;
    if (!this.ready) return false;
    var pt = { x: x, y: y };
    if (!this._isWater(x, y)) return false;
    if (this.reduced) {
      this._handleReducedTap(pt);
      return true;
    }
    if (!this._canInteract()) return false;
    this._handleTap(pt, this._fishAt(x, y, this.config.fishHitRadius));
    return true;
  };

  KeryxHero.prototype._onResize = function () {
    this._resize(false);
  };

  /* ------------------------------------------------------------------------
     Public mount
     ------------------------------------------------------------------------ */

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
      if (!instances.has(sections[i])) mount(sections[i], config);
    }
  }

  var instances = new WeakMap();

  global.KeryxHero = {
    version: VERSION,
    mount: mount,
    getInstance: getInstance,
    defaults: DEFAULTS,
    assets: DEFAULTS.assets
  };

  if (doc.readyState === 'loading') {
    doc.addEventListener('DOMContentLoaded', autoMount);
  } else {
    autoMount();
  }
})(window);





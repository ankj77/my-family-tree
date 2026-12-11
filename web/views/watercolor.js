FT.views.watercolor = Object.assign(Object.create(FT.views.living), {
  id: 'watercolor',
  label: 'Watercolour',
  PALETTE: {
    male: ['#9db48a', '#8aa676', '#b3c69d', '#7f9a6b', '#a8bd92'],
    female: ['#9db48a', '#8aa676', '#b3c69d', '#7f9a6b', '#a8bd92'],
    deceased: ['#c8b28c', '#b9a079', '#d6c4a0']
  },
  PETAL: 'M0,0 C-5,-4 -5,-11 0,-13 C5,-11 5,-4 0,0 Z',
  SWIRL: 'M-34,0 C-28,-7 -20,-7 -16,-2 C-13,2 -18,5 -20,1 M-16,-2 C-8,3 8,3 16,-2 M16,-2 C20,-7 28,-7 34,0 M16,-2 C13,2 18,5 20,1',

  layout: function (root) {
    FT.views.living.layout.call(this, root);
    var tips = 0;
    (function count(n) {
      if (!n.livingKids.length) tips++;
      n.livingKids.forEach(count);
    })(root);
    this.crowded = tips > 24;
    this.spreadLabels(root);
  },

  labelBox: function (n, ctx) {
    var root = n.depth === 0;
    var sp = FT.spouseOf(n);
    var text = this.shortName(n) + (sp ? ' & ' + this.shortName(sp) : '');
    ctx.font = (root ? 30 : 17) + 'px Georgia, serif';
    var w = ctx.measureText(text).width + this.labelPad * (root ? 1.5 : 1);
    var h = root ? 52 : 34;
    var tip = !n.livingKids.length && !root;
    var stem = n.livingKids.length && !root ? 44 : 0;
    return { x: n.x - w / 2, y: n.y + (tip ? -36 : -14) - stem, w: w, h: h + stem };
  },

  labelPad: 24,

  spreadLabels: function (root) {
    var ctx = document.createElement('canvas').getContext('2d');
    var placed = [];
    var hit = function (a, b) {
      return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    };
    var free = function (box) { return !placed.some(function (p) { return hit(p, box); }); };
    var queue = [{ n: root, floor: -Infinity }];
    while (queue.length) {
      var item = queue.shift(), n = item.n;
      var rotated = this.crowded && !n.livingKids.length && n.depth > 0;
      if (!rotated) {
        var base = n.ring, ceil = Math.min.apply(null, n.livingKids.map(function (c) { return c.ring - 60; }).concat([Infinity]));
        var step = 34, box = this.labelBox(n, ctx);
        for (var k = 0; k <= 10; k++) {
          var ring = base + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * step;
          if (n.depth === 0 || ring <= item.floor + 60 || ring >= ceil) continue;
          var p = this.pos(n.ang, ring);
          var moved = { x: p.x - box.w / 2, y: p.y + (box.y - n.y), w: box.w, h: box.h };
          if (free(moved)) { n.ring = ring; n.x = p.x; n.y = p.y; box = moved; break; }
        }
        placed.push(box);
      }
      n.livingKids.forEach(function (c) { queue.push({ n: c, floor: n.ring }); });
    }
  },

  leafCluster: function (parent, n) {
    FT.views.living.leafCluster.call(this, parent, n);
    if (n.hidden || FT.isDeceased(n)) return;
    var cluster = parent.lastChild;
    var blooms = n.livingKids.length ? 1 : 2;
    for (var i = 0; i < blooms; i++) {
      var r = function (k) { return FT.hash01(n.id + 'bloom' + i + k); };
      var p = this.pos(n.ang + (r('a') - 0.5) * 2.2, (18 + r('d') * 22) * this.leafScale);
      this.blossom(cluster, p.x, p.y, (0.8 + r('s') * 0.5) * this.leafScale, r('r') * 72);
    }
  },

  blossom: function (parent, x, y, scale, rot) {
    var g = FT.el('g', { 'class': 'wc-blossom',
      transform: 'translate(' + x.toFixed(1) + ',' + y.toFixed(1) + ') rotate(' + rot.toFixed(0) + ') scale(' + scale.toFixed(2) + ')' }, parent);
    for (var k = 0; k < 5; k++) FT.el('path', { d: this.PETAL, transform: 'rotate(' + k * 72 + ')' }, g);
    FT.el('circle', { 'class': 'wc-heart', r: 2.4 }, g);
  },

  ornament: function (g, label, root, tip) {
    FT.el('path', { 'class': 'wc-swirl', d: this.SWIRL,
      transform: 'translate(0,' + (tip ? -8 : 16) + ') scale(' + (root ? 1.6 : 1) + ')' }, g);
  },

  drawNode: function (parent, n) {
    var el = FT.el;
    var root = n.depth === 0;
    var sp = FT.spouseOf(n);
    var g = el('g', {
      'class': 'card living-node wc-node' + (FT.isDeceased(n) ? ' deceased' : '') + (root ? ' root' : ''),
      'data-id': n.id, transform: 'translate(' + n.x + ',' + n.y + ')'
    }, parent);
    var tip = !n.livingKids.length && !root;
    var rotate = tip && this.crowded;
    var deg = (n.ang || 0) * 180 / Math.PI;
    var right = (n.ang || 0) >= 0;
    var tag = g;
    var label = el('text', rotate
      ? { 'class': 'wc-label', dy: '0.32em', x: right ? 14 : -14, 'text-anchor': right ? 'start' : 'end',
          transform: 'rotate(' + (right ? deg - 90 : deg + 90) + ')' }
      : { 'class': 'wc-label', 'text-anchor': 'middle', y: tip ? -16 : 6 }, tag);
    el('tspan', { 'class': 'nm' }, label).textContent = this.shortName(n);
    if (sp) {
      el('tspan', { 'class': 'amp' }, label).textContent = ' & ';
      el('tspan', { 'class': 'nm spouse' }, label).textContent = this.shortName(sp);
      label.lastChild.addEventListener('click', function (ev) {
        ev.stopPropagation();
        FT.select(sp.id, n);
      });
    }
    if (!rotate) this.ornament(tag, label, root, tip);
    el('title', {}, g).textContent = FT.label(n)[0];
    g.addEventListener('click', function () { FT.select(n.id, n); });
    var hasKids = (n.children || []).length > 0 && !FT.state.place;
    if (hasKids) {
      var knob = this.pos(n.ang || 0, 30);
      FT.knob(g, n, knob.x, knob.y - 14);
    }
    return g;
  }
});

FT.views.poster = {
  id: 'poster',
  label: 'Tree (organic)',
  nodeShape: 'box',
  cardStyle: 'parents',
  maxDepth: 4,
  extentPad: { minX: -300, maxX: 300, minY: -60, maxY: 320 },
  rowTop: function (depth) {
    if (this.plain) return -depth * 360;
    return depth === 0 ? 210 : -470 - (depth - 1) * 360;
  },
  layout: function (root) {
    var view = this;
    var cursor = 0;
    this.plain = root !== FT.nodes[0] || !!root.hidden;
    function shiftRight(n, depth, dx) {
      n.x += dx;
      FT.kidsAt(n, depth).forEach(function (c) { shiftRight(c, depth + 1, dx); });
    }
    var top = Infinity, partnerOf = {}, placed = {};
    (FT.linkEdges && FT.linkBridges || []).forEach(function (b) { partnerOf[b[0]] = b[1]; partnerOf[b[1]] = b[0]; });
    (function place(n, depth) {
      n.depth = depth;
      n.y = view.rowTop(depth);
      if (!n.hidden) top = Math.min(top, n.y);
      var kids = FT.kidsAt(n, depth);
      var start = cursor;
      if (!kids.length) {
        if (placed[partnerOf[n.id]]) cursor += 120;
        placed[n.id] = true;
        n.x = cursor;
        cursor += FT.nodeW(n) + FT.H_GAP;
        return;
      }
      kids.forEach(function (c) { place(c, depth + 1); });
      var first = kids[0], last = kids[kids.length - 1];
      n.x = (first.x + FT.jointX(first) + last.x + FT.jointX(last)) / 2 - FT.jointX(n);
      if (n.x < start) {
        kids.forEach(function (c) { shiftRight(c, depth + 1, start - n.x); });
        n.x = start;
      }
      cursor = Math.max(cursor, n.x + FT.nodeW(n) + FT.H_GAP);
    })(root, 0);
    var lift = FT.linkLift(root);
    Object.keys(lift).forEach(function (id) {
      var n = FT.byId[id];
      if (n && lift[id]) { n.y = view.rowTop(n.depth + lift[id]); top = Math.min(top, n.y); }
    });
    this.cx = root.x + FT.jointX(root);
    this.legendY = top - 120;
    this.extentPad = {
      minX: -140,
      maxX: cursor + 140,
      minY: Math.min(-80, this.legendY - 40),
      maxY: this.plain ? FT.nodeH(root) + 200 : 360
    };
  },
  drawEdges: function (g, root) {
    var cx = this.cx;
    var GROUND = 70;
    var TRUNK_TOP = GROUND - FT.ROOT_ART_LEN;
    var view = this;

    var trunk = !this.plain;
    if (trunk) FT.rootArt(g, 'translate(' + cx + ',' + GROUND + ')');

    function branch(x1, y1, x2, y2, weight, id, kind) {
      var bow = (x2 - x1) * 0.42 + (FT.hash01(id) - 0.5) * 70;
      var mx = x1 + bow;
      var my = y1 + (y2 - y1) * 0.62;
      var p = FT.edge(g, 'M' + x1 + ',' + y1 + ' Q' + mx + ',' + my + ' ' + x2 + ',' + y2, id);
      p.setAttribute('class', 'edge poster-branch ' + kind);
      p.style.strokeWidth = weight + 'px';
      var at = FT.quadAt(x1, y1, mx, my, x2, y2);
      if (kind === 'daughter') view.blossoms(g, at, id);
      else FT.leaves(g, id, at, 7, 1.15);
    }

    var chips = [];
    (function walk(n, depth) {
      FT.kidsAt(n, depth).forEach(function (c) {
        if (n.hidden) { walk(c, depth + 1); return; }
        var fromTrunk = trunk && depth === 0;
        var x1 = fromTrunk ? cx : n.x + FT.jointX(n);
        var y1 = fromTrunk ? TRUNK_TOP + 10 : n.y;
        var thickness = fromTrunk ? 2.6 : 2;
        var kind = c.gender === 'female' ? 'daughter' : 'son';
        branch(x1, y1, c.x + FT.jointX(c), c.y + FT.nodeH(c),
          Math.max(fromTrunk ? 7 : 5, Math.sqrt(FT.leafCount(c)) * thickness), c.id, kind);
        chips.push([c.x + FT.jointX(c), c.y + FT.nodeH(c) + 62, kind]);
        walk(c, depth + 1);
      });
    })(root, 0);
    chips.forEach(function (c) { view.chip(g, c[0], c[1], c[2]); });
    this.legend(g, (this.extentPad.minX + this.extentPad.maxX) / 2, this.legendY);
  },

  WORDS: { son: '\ud83c\udf3f Son \u00b7 \u092a\u0941\u0924\u094d\u0930', daughter: '\ud83c\udf38 Daughter \u00b7 \u092a\u0941\u0924\u094d\u0930\u0940' },

  cap: function (s) { return s.charAt(0).toUpperCase() + s.slice(1); },

  LEGEND: [['\ud83c\udf3f Green leafy branch = Son (\u092a\u0941\u0924\u094d\u0930)', 'son'],
    ['   \u2022   ', ''],
    ['\ud83c\udf38 Pink blossom branch = Daughter (\u092a\u0941\u0924\u094d\u0930\u0940)', 'daughter'],
    ['   \u2022   ', ''],
    ['\ud83d\udc8d Gold rings = Married', 'wed']],

  legend: function (g, x, y, parts) {
    var box = FT.el('g', { 'class': 'bc-legend' }, g);
    var t = FT.el('text', { x: x, y: y, 'text-anchor': 'middle' }, box);
    (parts || this.LEGEND).forEach(function (part) {
      FT.el('tspan', { 'class': part[1] }, t).textContent = part[0];
    });
    var b = t.getBBox();
    box.insertBefore(FT.el('rect', { x: b.x - 22, y: b.y - 12, width: b.width + 44, height: b.height + 24, rx: 18 }, box), t);
  },

  chip: function (g, x, y, kind) {
    var c = FT.el('g', { 'class': 'bc-chip ' + kind }, g);
    var t = FT.el('text', { x: x, y: y + 5, 'text-anchor': 'middle' }, c);
    t.textContent = this.WORDS[kind];
    var b = t.getBBox();
    c.insertBefore(FT.el('rect', { x: b.x - 12, y: b.y - 5, width: b.width + 24, height: b.height + 10, rx: 8 }, c), t);
  },

  blossoms: function (g, at, id) {
    for (var k = 0; k < 6; k++) {
      var h = FT.hash01(id + 'bloom' + k);
      var p = at(0.16 + k * 0.13 + h * 0.05);
      var side = k % 2 ? 1 : -1;
      var x = p.x + side * (14 + h * 12), y = p.y + (h - 0.5) * 18;
      var f = FT.el('g', { 'class': 'bc-bloom', transform: 'translate(' + x.toFixed(1) + ',' + y.toFixed(1) + ') rotate(' + (h * 72).toFixed(0) + ') scale(' + (0.8 + h * 0.5).toFixed(2) + ')' }, g);
      for (var i = 0; i < 5; i++) FT.el('ellipse', { cx: 0, cy: -6, rx: 4.6, ry: 6.2, transform: 'rotate(' + i * 72 + ')' }, f);
      FT.el('circle', { 'class': 'bc-bloom-heart', r: 2.6 }, f);
      if (k % 2) FT.el('ellipse', { 'class': 'bc-bud', cx: p.x - side * 12, cy: p.y - 8, rx: 3.2, ry: 4.6 }, g);
    }
  },

  personName: function (p) { return FT.label(p)[0] || p.name || ''; },

  facts: function (n, relation) {
    var life = FT.isDeceased(n) ? 'Deceased' : n.life === 'living' ? 'Living' : '';
    var village = (n.origin || {}).village;
    return [relation, life, village ? 'From ' + village : ''].filter(Boolean).join(' \u00b7 ');
  },

  face: function (g, p, H, lines, onClick) {
    var el = FT.el, W = FT.CARD_W, mid = W / 2;
    var tone = FT.isDeceased(p) ? 'gone' : p.gender || 'none';
    el('rect', { 'class': 'bc-shadow', x: 2, y: 5, width: W, height: H, rx: 14 }, g);
    el('rect', { 'class': 'card-bg bc-bg ' + tone, width: W, height: H, rx: 14 }, g);
    el('rect', { 'class': 'bc-inner', x: 6, y: 6, width: W - 12, height: H - 12, rx: 10 }, g);
    var name = el('text', { 'class': 'bc-name', x: mid, y: 40, 'text-anchor': 'middle' }, g);
    name.textContent = FT.shownName(p);
    FT.fitText(name, W - 30);
    lines.filter(Boolean).forEach(function (line, i) {
      var t = el('text', { 'class': 'bc-line', x: mid, y: 64 + i * 19, 'text-anchor': 'middle' }, g);
      t.textContent = line;
      FT.fitText(t, W - 24);
    });
    if (p.gender) {
      var badge = el('g', { 'class': 'bc-badge ' + tone }, g);
      var bt = el('text', { x: mid, y: H + 5, 'text-anchor': 'middle' }, badge);
      bt.textContent = p.gender === 'female' ? '\u092e\u0939\u093f\u0932\u093e \u00b7 Female' : '\u092a\u0941\u0930\u0941\u0937 \u00b7 Male';
      var bb = bt.getBBox();
      badge.insertBefore(el('rect', { x: bb.x - 10, y: bb.y - 4, width: bb.width + 20, height: bb.height + 8, rx: 8 }, badge), bt);
      g.badge = badge;
    }
    g.addEventListener('click', onClick);
  },

  drawNode: function (parent, n) {
    var el = FT.el, W = FT.CARD_W, H = FT.nodeH(n), view = this;
    var g = el('g', { 'class': 'card badge-card', 'data-id': n.id,
      transform: 'translate(' + n.x + ',' + n.y + ')' }, parent);
    var up = FT.parentOf[n.id];
    var parentLine = up ? (up.gender === 'female' ? 'Mother: ' : 'Father: ') + FT.label(up)[0]
      : n.father ? 'Father: ' + n.father : n.mother ? 'Mother: ' + n.mother : '';
    var relation = up ? this.cap(FT.childWord(n)) : '';
    var face = el('g', {}, g);
    this.face(face, n, H, [this.facts(n, relation), parentLine], function () { FT.select(n.id, n); });
    var sp = FT.spouseOf(n);
    if (sp) {
      var mid = W + FT.COUPLE_GAP / 2, y = H / 2;
      el('line', { 'class': 'bc-tie', x1: W, y1: y, x2: W + FT.COUPLE_GAP, y2: y }, g);
      el('circle', { 'class': 'bc-ring', cx: mid - 7, cy: y, r: 10 }, g);
      el('circle', { 'class': 'bc-ring', cx: mid + 7, cy: y, r: 10 }, g);
      el('text', { 'class': 'bc-married', x: mid, y: y + 32, 'text-anchor': 'middle' }, g).textContent = 'Married';
      var sg = el('g', { 'class': 'spouse-card', transform: 'translate(' + (W + FT.COUPLE_GAP) + ',0)' }, g);
      var word = sp.gender === 'female' ? 'Wife \u00b7 Daughter-in-law (\u092c\u0939\u0942)' : 'Husband \u00b7 Son-in-law (\u0926\u093e\u092e\u093e\u0926)';
      var of = (sp.gender === 'female' ? 'Wife' : 'Husband') + ' of ' + FT.shownName(n);
      this.face(sg, sp, H, [word, this.facts(sp, of)], function (ev) { ev.stopPropagation(); FT.select(sp.id, n); });
      if (FT.isDeceased(sp)) FT.garland(sg, 0, H, null);
      if (sg.badge) sg.appendChild(sg.badge);
    }
    var at = { x: FT.jointX(n), y: -14 };
    if (FT.isDeceased(n)) FT.garland(g, 0, H, at);
    if (face.badge) g.appendChild(face.badge);
    if ((n.children || []).length && !FT.state.place) FT.knob(g, n, at.x, at.y);
    return g;
  },

  leaves: function (g, x1, y1, mx, my, x2, y2, id) {
    FT.leaves(g, id, FT.quadAt(x1, y1, mx, my, x2, y2), 7, 1);
  }
};

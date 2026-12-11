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
    (function place(n, depth) {
      n.depth = depth;
      n.y = view.rowTop(depth);
      var kids = FT.kidsAt(n, depth);
      var start = cursor;
      if (!kids.length) {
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
    this.cx = root.x + FT.jointX(root);
    this.extentPad = {
      minX: -140,
      maxX: cursor + 140,
      minY: -80,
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

    function branch(x1, y1, x2, y2, weight, id) {
      var bow = (x2 - x1) * 0.42 + (FT.hash01(id) - 0.5) * 70;
      var mx = x1 + bow;
      var my = y1 + (y2 - y1) * 0.62;
      var p = FT.edge(g, 'M' + x1 + ',' + y1 + ' Q' + mx + ',' + my + ' ' + x2 + ',' + y2, id);
      p.setAttribute('class', 'edge poster-branch');
      p.style.strokeWidth = weight + 'px';
      view.leaves(g, x1, y1, mx, my, x2, y2, id);
    }

    (function walk(n, depth) {
      FT.kidsAt(n, depth).forEach(function (c) {
        if (n.hidden) { walk(c, depth + 1); return; }
        var fromTrunk = trunk && depth === 0;
        var x1 = fromTrunk ? cx : n.x + FT.jointX(n);
        var y1 = fromTrunk ? TRUNK_TOP + 10 : n.y;
        var thickness = fromTrunk ? 2.4 : 1.7;
        branch(x1, y1, c.x + FT.jointX(c), c.y + FT.nodeH(c),
          Math.max(fromTrunk ? 6 : 3.5, Math.sqrt(FT.leafCount(c)) * thickness), c.id);
        view.chip(g, c.x + FT.jointX(c), c.y + FT.nodeH(c) + 56, view.cap(FT.childWord(c)));
        walk(c, depth + 1);
      });
    })(root, 0);
  },
  cap: function (s) { return s.charAt(0).toUpperCase() + s.slice(1); },

  chip: function (g, x, y, text) {
    var c = FT.el('g', { 'class': 'bc-chip' }, g);
    var t = FT.el('text', { x: x, y: y + 5, 'text-anchor': 'middle' }, c);
    t.textContent = text;
    var b = t.getBBox();
    c.insertBefore(FT.el('rect', { x: b.x - 12, y: b.y - 5, width: b.width + 24, height: b.height + 10, rx: 7 }, c), t);
  },

  personName: function (p) { return FT.label(p)[0] || p.name || ''; },

  facts: function (n, relation) {
    var life = FT.isDeceased(n) ? 'Deceased' : n.life === 'living' ? 'Living' : '';
    var village = (n.origin || {}).village;
    return [relation, life, village ? 'From ' + village : ''].filter(Boolean).join(' \u00b7 ');
  },

  face: function (g, p, H, lines, onClick) {
    var el = FT.el, W = FT.CARD_W, cy = H / 2;
    var tone = FT.isDeceased(p) ? 'gone' : p.gender || 'none';
    el('rect', { 'class': 'bc-shadow', x: 2, y: 5, width: W, height: H, rx: 14 }, g);
    el('rect', { 'class': 'card-bg bc-bg ' + tone, width: W, height: H, rx: 14 }, g);
    el('circle', { 'class': 'bc-ava ' + tone, cx: 40, cy: cy, r: 25 }, g);
    if (tone === 'gone') {
      el('text', { 'class': 'bc-pray', x: 40, y: cy + 8, 'text-anchor': 'middle' }, g).textContent = '\ud83d\ude4f';
    } else {
      el('circle', { 'class': 'bc-bust ' + tone, cx: 40, cy: cy - 6, r: 8.5 }, g);
      el('path', { 'class': 'bc-bust ' + tone,
        d: 'M24,' + (cy + 19) + ' Q24,' + (cy + 5) + ' 40,' + (cy + 5) + ' Q56,' + (cy + 5) + ' 56,' + (cy + 19) + ' Z' }, g);
    }
    if (p.gender) {
      var badge = el('g', { 'class': 'bc-badge' }, g);
      var bt = el('text', { x: W - 14, y: 21, 'text-anchor': 'end' }, badge);
      bt.textContent = p.gender === 'female' ? '\u092e\u0939\u093f\u0932\u093e \u00b7 Female' : '\u092a\u0941\u0930\u0941\u0937 \u00b7 Male';
      var bb = bt.getBBox();
      badge.insertBefore(el('rect', { x: bb.x - 8, y: bb.y - 3, width: bb.width + 16, height: bb.height + 6, rx: 9 }, badge), bt);
    }
    var name = el('text', { 'class': 'bc-name', x: 76, y: cy + (lines[1] ? -4 : 4) }, g);
    name.textContent = FT.shownName(p);
    FT.fitText(name, W - 90);
    lines.forEach(function (line, i) {
      if (!line) return;
      var t = el('text', { 'class': 'bc-line', x: 76, y: cy + (lines[1] ? 16 : 24) + i * 18 }, g);
      t.textContent = line;
      FT.fitText(t, W - 88);
    });
    g.addEventListener('click', onClick);
  },

  drawNode: function (parent, n) {
    var el = FT.el, W = FT.CARD_W, H = FT.nodeH(n), view = this;
    var g = el('g', { 'class': 'card badge-card', 'data-id': n.id,
      transform: 'translate(' + n.x + ',' + n.y + ')' }, parent);
    var pr = FT.parentsOf(n);
    var up = pr.father ? 'Father: ' + this.personName(pr.father) : pr.mother ? 'Mother: ' + this.personName(pr.mother) : '';
    var relation = FT.parentOf[n.id] ? this.cap(FT.childWord(n)) : '';
    this.face(el('g', {}, g), n, H, [this.facts(n, relation), up], function () { FT.select(n.id, n); });
    var sp = FT.spouseOf(n);
    if (sp) {
      var mid = W + FT.COUPLE_GAP / 2, y = H / 2;
      el('line', { 'class': 'bc-tie', x1: W, y1: y, x2: W + FT.COUPLE_GAP, y2: y }, g);
      el('circle', { 'class': 'bc-ring', cx: mid - 7, cy: y, r: 10 }, g);
      el('circle', { 'class': 'bc-ring', cx: mid + 7, cy: y, r: 10 }, g);
      el('text', { 'class': 'bc-married', x: mid, y: y + 32, 'text-anchor': 'middle' }, g).textContent = 'Married';
      var sg = el('g', { 'class': 'spouse-card', transform: 'translate(' + (W + FT.COUPLE_GAP) + ',0)' }, g);
      var word = sp.gender === 'female' ? 'Wife' : sp.gender === 'male' ? 'Husband' : 'Spouse';
      this.face(sg, sp, H, [this.facts(sp, word + ' of ' + FT.shownName(n)), sp.father ? 'Father: ' + sp.father : ''],
        function (ev) { ev.stopPropagation(); FT.select(sp.id, n); });
      if (FT.isDeceased(sp)) FT.garland(sg, 0, H, null);
    }
    var at = { x: FT.jointX(n), y: -14 };
    if (FT.isDeceased(n)) FT.garland(g, 0, H, at);
    if ((n.children || []).length && !FT.state.place) FT.knob(g, n, at.x, at.y);
    return g;
  },

  leaves: function (g, x1, y1, mx, my, x2, y2, id) {
    FT.leaves(g, id, FT.quadAt(x1, y1, mx, my, x2, y2), 7, 1);
  }
};

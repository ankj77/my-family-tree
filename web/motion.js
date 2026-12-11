(function () {
  var GROW_STEP = 450;

  function byGender(gender, male, female) { return gender === 'female' ? female : male; }

  function relations(owner, personId, parent, spouse) {
    var out = [];
    var isSpouse = spouse && spouse.id === personId && owner.id !== personId;
    if (isSpouse) {
      out.push({ node: owner, spouse: true, key: 'self' });
      out.push({ node: owner, spouse: false, key: byGender(owner.gender, 'husband', 'wife') });
    } else {
      out.push({ node: owner, spouse: false, key: 'self' });
      if (spouse) out.push({ node: owner, spouse: true, key: byGender(spouse.gender, 'husband', 'wife') });
      if (parent) {
        out.push({ node: parent, spouse: false, key: byGender(parent.gender, 'father', 'mother') });
        var ps = (parent.spouses || [])[0];
        if (ps) out.push({ node: parent, spouse: true, key: byGender(ps.gender, 'father', 'mother') });
      }
    }
    (owner.children || []).forEach(function (c) {
      out.push({ node: c, spouse: false, key: byGender(c.gender, 'son', 'daughter') });
    });
    return out;
  }

  function hoverText(node, spouse, parent, lang) {
    var name = function (p) { return lang === 'hi' ? (p.name_hi || p.name || p.id) : (p.name || p.name_hi || p.id); };
    if (spouse) {
      if (lang === 'hi') return name(spouse) + ' — ' + name(node) + byGender(spouse.gender, ' के पति', ' की पत्नी');
      return name(spouse) + ' — ' + byGender(spouse.gender, 'husband', 'wife') + ' of ' + name(node);
    }
    if (!parent) return null;
    var ps = (parent.spouses || [])[0];
    var both = name(parent) + (ps ? (lang === 'hi' ? ' व ' : ' & ') + name(ps) : '');
    if (lang === 'hi') return name(node) + ' — ' + both + byGender(node.gender, ' के पुत्र', ' की पुत्री');
    return name(node) + ' — ' + byGender(node.gender, 'son', 'daughter') + ' of ' + both;
  }

  var api = { relations: relations, hoverText: hoverText };
  if (typeof module !== 'undefined') { module.exports = api; return; }

  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var canHover = window.matchMedia && matchMedia('(hover: hover)').matches;

  function vp() { return document.getElementById('viewport'); }
  function stage() { return document.getElementById('stage'); }
  function cardOf(id) { return vp().querySelector('.card[data-id="' + CSS.escape(id) + '"]'); }
  function edgeOf(id) { return vp().querySelector('.edge[data-edge="' + CSS.escape(id) + '"]'); }
  function spouseX() { return FT.CARD_W + FT.COUPLE_GAP; }

  var glideFrame = null;
  function glide(target) {
    if (glideFrame) cancelAnimationFrame(glideFrame);
    if (reduce) { FT.setCamera(target); return; }
    var from = FT.camera(), start = performance.now(), ms = 750;
    (function step(now) {
      var k = Math.min(1, (now - start) / ms);
      var e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      FT.setCamera({
        tx: from.tx + (target.tx - from.tx) * e,
        ty: from.ty + (target.ty - from.ty) * e,
        scale: from.scale + (target.scale - from.scale) * e
      });
      glideFrame = k < 1 ? requestAnimationFrame(step) : null;
    })(start);
  }

  function fitBox(box) {
    var r = stage().getBoundingClientRect();
    r = { left: r.left, top: r.top, width: r.width, height: r.height };
    var sheet = document.getElementById('sheet');
    if (sheet && !sheet.classList.contains('hidden')) {
      var s = sheet.getBoundingClientRect();
      if (s.left > r.left + r.width / 2) r.width = s.left - r.left;
      else if (s.top > r.top + r.height / 2) r.height = s.top - r.top;
    }
    var pad = r.width < 768 ? 16 : 50;
    var w = Math.max(1, box.x1 - box.x0), h = Math.max(1, box.y1 - box.y0);
    var scale = Math.min((r.width - 2 * pad) / w, (r.height - 2 * pad) / h, 1);
    scale = Math.max(scale, Math.min(FT.camera().scale, 0.35));
    return {
      scale: scale,
      tx: r.width / 2 - scale * (box.x0 + box.x1) / 2,
      ty: r.height / 2 - scale * (box.y0 + box.y1) / 2
    };
  }

  function drawn(rel) {
    if (!cardOf(rel.node.id)) return false;
    return !rel.spouse || (!!FT.spouseOf(rel.node) && !FT.dotSize());
  }

  function focus(id, owner) {
    owner = owner || FT.ownerOf(id);
    if (!owner || !cardOf(owner.id)) return;
    var rels = relations(owner, id, FT.parentOf[owner.id], FT.spouseOf(owner)).filter(drawn);
    var box = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
    rels.forEach(function (rel) {
      var n = rel.node;
      var x = n.x + (rel.spouse ? spouseX() : 0), y = n.y;
      box.x0 = Math.min(box.x0, x); box.x1 = Math.max(box.x1, x + FT.CARD_W);
      box.y0 = Math.min(box.y0, y - 30); box.y1 = Math.max(box.y1, y + FT.nodeH(n));
    });
    glide(fitBox(box));
  }
  function grow() {
    if (reduce || !vp()) return;
    var top = FT.top();
    var base = FT.depthOf(top.id);
    var depth = function (id) { return FT.byId[id] ? FT.depthOf(id) - base : 0; };
    Array.prototype.forEach.call(vp().querySelectorAll('.root-art'), function (e) {
      e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 400, fill: 'backwards' });
    });
    Array.prototype.forEach.call(vp().querySelectorAll('.card[data-id]'), function (e) {
      var d = depth(e.getAttribute('data-id'));
      e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 450, delay: 150 + d * GROW_STEP, fill: 'backwards' });
    });
    var current = 0;
    Array.prototype.forEach.call(vp().querySelectorAll('.edge, .poster-leaf'), function (e) {
      if (e.classList.contains('poster-leaf')) {
        e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 400, delay: 150 + current * GROW_STEP, fill: 'backwards' });
        return;
      }
      var child = e.getAttribute('data-edge');
      if (!child || !e.getTotalLength) return;
      current = depth(child);
      var L = e.getTotalLength();
      e.style.strokeDasharray = L;
      var a = e.animate([{ strokeDashoffset: L }, { strokeDashoffset: 0 }],
        { duration: GROW_STEP, delay: 150 + (current - 1) * GROW_STEP, easing: 'ease-out', fill: 'backwards' });
      a.onfinish = a.oncancel = function () { e.style.strokeDasharray = ''; };
    });
  }

  var tip = null;
  function onHover(ev) {
    if (!tip) return;
    var spouseCard = ev.target.closest && ev.target.closest('.spouse-card');
    var card = ev.target.closest && ev.target.closest('.card[data-id]');
    Array.prototype.forEach.call(vp().querySelectorAll('.edge.ft-hover'), function (e) { e.classList.remove('ft-hover'); });
    var node = card && FT.byId[card.getAttribute('data-id')];
    var text = node && hoverText(node, spouseCard ? FT.spouseOf(node) : null, FT.parentOf[node.id], FT.state.lang);
    if (!text) { tip.hidden = true; return; }
    if (!spouseCard) {
      var e = edgeOf(node.id);
      if (e) e.classList.add('ft-hover');
    }
    var r = stage().getBoundingClientRect();
    tip.textContent = text;
    tip.style.left = (ev.clientX - r.left) + 'px';
    tip.style.top = (ev.clientY - r.top) + 'px';
    tip.hidden = false;
  }

  function attach() {
    var select = FT.select;
    FT.select = function (id, owner) {
      select.apply(this, arguments);
      focus(id, owner && !owner.url ? owner : null);
    };
    var s = stage();
    if (canHover && s && !s.querySelector('.ft-tip')) {
      tip = document.createElement('div');
      tip.className = 'ft-tip';
      tip.hidden = true;
      s.appendChild(tip);
      vp().addEventListener('mousemove', onHover);
      vp().addEventListener('mouseleave', function () {
        tip.hidden = true;
        Array.prototype.forEach.call(vp().querySelectorAll('.edge.ft-hover'), function (e) { e.classList.remove('ft-hover'); });
      });
    }
  }

  api.attach = attach;
  api.grow = grow;
  FT.motion = api;
})();

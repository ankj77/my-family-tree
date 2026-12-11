FT.views.gilded = Object.assign(Object.create(FT.views.watercolor), {
  id: 'gilded',
  label: 'Gilded',
  SPRIG_LEAF: 'M0,0 C2,-3 6,-3 8,0 C6,3 2,3 0,0 Z',

  leafCluster: FT.views.living.leafCluster,
  labelPad: 80,
  tagH: 0,
  drawEdges: FT.views.living.drawEdges,

  sprig: function (g, x, y, flip, scale) {
    var s = FT.el('g', { 'class': 'gd-sprig',
      transform: 'translate(' + x.toFixed(1) + ',' + y.toFixed(1) + ') scale(' + (flip ? -scale : scale) + ',' + scale + ')' }, g);
    FT.el('path', { d: 'M4,12 C-4,6 -7,-3 -3,-13' }, s);
    [[-1, 9, 200], [-4, 3, 215], [-5, -4, 235], [-3, -11, 255], [1, 7, 140], [-1, 0, 120], [-1, -7, 100]].forEach(function (l) {
      FT.el('path', { d: FT.views.gilded.SPRIG_LEAF, transform: 'translate(' + l[0] + ',' + l[1] + ') rotate(' + l[2] + ')' }, s);
    });
  },

  ornament: function (g, label, root, tip) {
    var b = label.getBBox();
    var x0 = b.x - 12, x1 = b.x + b.width + 12, top = b.y - 3, bot = b.y + b.height + 4;
    g.insertBefore(FT.el('rect', { 'class': 'gd-plate', x: x0, y: top, width: x1 - x0, height: bot - top, rx: 6 }, g), label);
    FT.el('path', { 'class': 'gd-banner',
      d: 'M' + (x0 + 10) + ',' + top + ' H' + (x1 - 10) +
        ' M' + x0 + ',' + (bot - 8) + ' Q' + x0 + ',' + bot + ' ' + (x0 + 8) + ',' + bot +
        ' H' + (x1 - 8) + ' Q' + x1 + ',' + bot + ' ' + x1 + ',' + (bot - 8) }, g);
    var mid = (top + bot) / 2, scale = root ? 1.5 : 1;
    this.sprig(g, x0 - 6 * scale, mid, false, scale);
    this.sprig(g, x1 + 6 * scale, mid, true, scale);
  }
});

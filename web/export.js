(function () {
  var NS = 'http://www.w3.org/2000/svg';
  var PAPER = { living: '#EEF5F2', watercolor: '#F6F0E2', gilded: '#25412F', poster: '#F7F4EE', chart: '#F7F4EE' };
  var HIDE = '#stage{font-family:var(--font)}.toggle,.toggle-hit,.toggle-sign,.branch-btn,.ft-pulse{display:none!important}';
  var MAX_SIDE = 16000, MAX_AREA = 180e6, PDF_MAX_PT = 14400;

  function viewId() { return document.getElementById('stage').getAttribute('data-view') || 'living'; }

  function treeSvg() {
    var live = document.querySelector('#stage svg');
    var box = document.getElementById('viewport').getBBox();
    var pad = 40;
    var w = Math.ceil(box.width + 2 * pad), h = Math.ceil(box.height + 2 * pad);
    var svg = live.cloneNode(true);
    svg.setAttribute('xmlns', NS);
    svg.setAttribute('id', 'stage');
    svg.setAttribute('data-view', viewId());
    svg.setAttribute('viewBox', [box.x - pad, box.y - pad, w, h].join(' '));
    svg.setAttribute('width', w);
    svg.setAttribute('height', h);
    svg.removeAttribute('style');
    svg.querySelector('#viewport').removeAttribute('transform');
    var style = document.createElementNS(NS, 'style');
    style.textContent = document.querySelector('style').textContent + HIDE;
    svg.insertBefore(style, svg.firstChild);
    var bg = document.createElementNS(NS, 'rect');
    bg.setAttribute('x', box.x - pad); bg.setAttribute('y', box.y - pad);
    bg.setAttribute('width', w); bg.setAttribute('height', h);
    bg.setAttribute('fill', PAPER[viewId()] || '#FFFFFF');
    svg.insertBefore(bg, svg.querySelector('#viewport'));
    if (viewId() === 'gilded') {
      var frame = bg.cloneNode();
      frame.setAttribute('x', box.x - pad + 12); frame.setAttribute('y', box.y - pad + 12);
      frame.setAttribute('width', w - 24); frame.setAttribute('height', h - 24);
      frame.setAttribute('fill', 'none'); frame.setAttribute('stroke', '#C9A55A'); frame.setAttribute('stroke-width', 1.5);
      svg.insertBefore(frame, svg.querySelector('#viewport'));
    }
    return { text: new XMLSerializer().serializeToString(svg), w: w, h: h };
  }

  function scaleFor(w, h) {
    return Math.max(0.25, Math.min(3, MAX_SIDE / Math.max(w, h), Math.sqrt(MAX_AREA / (w * h))));
  }

  function toCanvas(tree) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      var url = URL.createObjectURL(new Blob([tree.text], { type: 'image/svg+xml;charset=utf-8' }));
      img.onload = function () {
        var k = scaleFor(tree.w, tree.h);
        var c = document.createElement('canvas');
        c.width = Math.round(tree.w * k);
        c.height = Math.round(tree.h * k);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        resolve(c);
      };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('Could not draw the tree')); };
      img.src = url;
    });
  }

  function save(blob, name) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
  }

  var STYLE = { living: 'Living tree', watercolor: 'Watercolour', gilded: 'Gilded', poster: 'Cards', chart: 'Chart' };

  function familyTitle() {
    var api = FT.api || {}, found = null;
    (api.villages || []).forEach(function (v) {
      (v.families || []).forEach(function (f) { if (f.id === api.familyId) found = f; });
    });
    return found ? found.name : 'Family';
  }

  function nameOf(id) {
    var n = FT.byId[id];
    return n ? FT.label(n)[0] : id;
  }

  FT.exportTitle = function () {
    var ends = FT.state.ends;
    var what = FT.linkEdges && ends
      ? 'How ' + nameOf(ends[0]) + ' is linked to ' + nameOf(ends[1])
      : familyTitle() + ' family tree' + (FT.state.branch ? ' - ' + nameOf(FT.state.branch) + ' branch' : '');
    var day = new Date().toISOString().slice(0, 10);
    return [what, STYLE[viewId()] || viewId(), day].join(' - ').replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim();
  };

  function fileName(ext) {
    return FT.exportTitle() + '.' + ext;
  }

  function pdfFromJpeg(jpeg, px, py) {
    var k = Math.min(0.75, PDF_MAX_PT / Math.max(px, py));
    var W = (px * k).toFixed(2), H = (py * k).toFixed(2);
    var enc = new TextEncoder();
    var parts = [], offsets = [], length = 0;
    function put(x) {
      var bytes = typeof x === 'string' ? enc.encode(x) : x;
      parts.push(bytes);
      length += bytes.length;
    }
    function obj(n, body) { offsets[n] = length; put(n + ' 0 obj\n' + body + '\nendobj\n'); }
    var draw = 'q ' + W + ' 0 0 ' + H + ' 0 0 cm /Im0 Do Q';
    put('%PDF-1.4\n');
    obj(1, '<</Type/Catalog/Pages 2 0 R>>');
    obj(2, '<</Type/Pages/Kids[3 0 R]/Count 1>>');
    obj(3, '<</Type/Page/Parent 2 0 R/MediaBox[0 0 ' + W + ' ' + H + ']/Resources<</XObject<</Im0 4 0 R>>>>/Contents 5 0 R>>');
    offsets[4] = length;
    put('4 0 obj\n<</Type/XObject/Subtype/Image/Width ' + px + '/Height ' + py +
      '/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ' + jpeg.length + '>>\nstream\n');
    put(jpeg);
    put('\nendstream\nendobj\n');
    obj(5, '<</Length ' + draw.length + '>>\nstream\n' + draw + '\nendstream');
    var xref = length;
    var table = 'xref\n0 6\n0000000000 65535 f \n';
    for (var i = 1; i <= 5; i++) table += String(offsets[i]).padStart(10, '0') + ' 00000 n \n';
    put(table + 'trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n' + xref + '\n%%EOF\n');
    return new Blob(parts, { type: 'application/pdf' });
  }

  function busy(button, on) {
    button.disabled = on;
    button.classList.toggle('busy', on);
  }

  function run(button, make) {
    busy(button, true);
    setTimeout(function () {
      toCanvas(treeSvg()).then(make).catch(function (err) {
        alert('Download failed: ' + err.message);
      }).then(function () { busy(button, false); });
    }, 30);
  }

  FT.exportImage = function (button) {
    run(button, function (c) {
      return new Promise(function (resolve) {
        c.toBlob(function (blob) { save(blob, fileName('png')); resolve(); }, 'image/png');
      });
    });
  };

  FT.exportPdf = function (button) {
    run(button, function (c) {
      return new Promise(function (resolve) {
        c.toBlob(function (blob) {
          blob.arrayBuffer().then(function (buf) {
            save(pdfFromJpeg(new Uint8Array(buf), c.width, c.height), fileName('pdf'));
            resolve();
          });
        }, 'image/jpeg', 0.92);
      });
    });
  };

  FT.exportSvg = treeSvg;
  FT.pdfFromJpeg = pdfFromJpeg;
})();

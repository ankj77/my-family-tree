(function (edit) {
  var LABELS = {
    name: 'Name', name_hi: 'Hindi name', gender: 'Gender', life: 'Living or deceased',
    born: 'Born date', died: 'Died date', status: 'Name status', sort_order: 'Order among brothers and sisters',
    address_line: 'Address', address_locality: 'Locality', address_city: 'City',
    address_state: 'State', address_country: 'Living in India?', address_abroad: 'Address outside India (with country)', origin_village_id: 'Origin Village (Family Village name)',
    father_name: 'Father (name only)',
    mother_name: 'Mother (name only)', note: 'Note', family_id: 'Born in family',
    father_id: 'Father', mother_id: 'Mother'
  };
  var CHOICES = {
    gender: [['', 'Choose…'], ['male', 'Male'], ['female', 'Female']],
    life: [['', 'Choose…'], ['living', 'Living'], ['deceased', 'Deceased']],
    address_country: [['', '—'], ['India', 'Yes, in India'], ['Outside India', 'No, outside India']],
    address_state: [['', '—']].concat(['Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa',
      'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra',
      'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu',
      'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal', 'Andaman and Nicobar Islands',
      'Chandigarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Jammu and Kashmir', 'Ladakh',
      'Lakshadweep', 'Puducherry'].map(function (s) { return [s, s]; })),
    status: [['', '—'], ['uncertain', 'Name uncertain'], ['needs-parent', 'Parent not known'], ['gap', 'Unknown generation']]
  };
  var EDIT_MOVE = ['father_id', 'mother_id', 'family_id'];
  var EDIT_ALL = ['name', 'gender', 'origin_village_id', 'life', 'address_country',
    'address_line', 'address_locality', 'address_city', 'address_state', 'address_abroad', 'born', 'died', 'note'];
  var INDIA_ADDRESS = ['address_line', 'address_locality', 'address_city', 'address_state'];
  var NEW_CHILD = EDIT_ALL.filter(function (n) { return n !== 'origin_village_id'; });
  var NEW_SPOUSE = EDIT_ALL.concat(['family_id']);
  var NEW_FATHER = NEW_CHILD.filter(function (n) { return n !== 'gender'; });

  edit.formFields = function (kind) {
    return { child: NEW_CHILD, father: NEW_FATHER, spouse: NEW_SPOUSE }[kind];
  };

  edit.editNames = function (canMove) {
    return canMove ? EDIT_ALL.concat(EDIT_MOVE) : EDIT_ALL.slice();
  };

  function esc(s) {
    return String(s === null || s === undefined ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  edit.esc = esc;

  edit.actionsFor = function (p, hasSpouse) {
    var out = [];
    if (p.can_edit) {
      out.push('edit', 'child');
      if (!hasSpouse) out.push('spouse');
    }
    if (p.can_add_father) out.push('father');
    if (p.delete_pending) out.push('pending');
    else if (p.can_delete === 'direct') out.push('delete');
    else if (p.can_delete === 'request') out.push('request');
    else if (p.can_edit && p.delete_reason) out.push('blocked');
    return out;
  };

  edit.payload = function (pairs) {
    var out = {};
    pairs.forEach(function (pair) {
      var value = String(pair[1]).trim();
      if (pair[0] === 'sort_order') out[pair[0]] = value === '' ? null : Number(value);
      else out[pair[0]] = value === '' ? null : value;
    });
    return out;
  };

  edit.changes = function (original, values) {
    var out = {};
    Object.keys(values).forEach(function (k) {
      var before = original[k] === undefined ? null : original[k];
      if (before !== values[k]) out[k] = values[k];
    });
    return out;
  };

  function nameOf(p) { return p.name || p.name_hi || p.id; }

  function spouseLabel(p) {
    return p.gender === 'female' ? 'Add husband' : p.gender === 'male' ? 'Add wife' : 'Add spouse';
  }

  function field(name, value, options) {
    var v = value === null || value === undefined ? '' : value;
    var choices = options[name] || CHOICES[name];
    if (choices && v !== '' && !choices.some(function (c) { return String(c[0]) === String(v); })) {
      choices = choices.concat([[v, v]]);
    }
    var label = '<label>' + esc(LABELS[name] || name);
    if (choices) {
      var must = name === 'gender' || name === 'life' ? ' required' : '';
      return label + '<select name="' + name + '"' + must + '>' + choices.map(function (c) {
        return '<option value="' + esc(c[0]) + '"' + (String(c[0]) === String(v) ? ' selected' : '') + '>' +
          esc(c[1]) + '</option>';
      }).join('') + '</select></label>';
    }
    if (name === 'note' || name === 'address_abroad') {
      return label + '<textarea name="' + name + '" rows="3">' + esc(v) + '</textarea></label>';
    }
    return label + '<input type="' + (name === 'sort_order' ? 'number' : 'text') + '" name="' + name +
      '" value="' + esc(v) + '"></label>';
  }

  function formHtml(title, names, values, options, submit) {
    return '<h3>' + esc(title) + '</h3><form class="edit-form">' +
      names.map(function (n) {
        var html = field(n, values[n], options);
        if (n === 'origin_village_id') {
          html += field('new_village_name', '', {}) + field('new_village_district', '', {}) +
            field('new_village_state', '', { new_village_state: CHOICES.address_state });
        }
        return html;
      }).join('') +
      '<div class="form-buttons"><button type="submit">' + esc(submit) + '</button>' +
      '<button type="button" data-cancel>Cancel</button></div><p class="form-msg" role="alert"></p></form>';
  }

  function readForm(form) {
    var pairs = [];
    Array.prototype.forEach.call(form.elements, function (el) { if (el.name) pairs.push([el.name, el.value]); });
    return edit.payload(pairs);
  }

  edit.withHindi = function (values, before, hindi) {
    var unchanged = values.name === (before.name || null) && before.name_hi;
    if (!values.name || unchanged) return Promise.resolve(values);
    return hindi(values.name).then(function (text) {
      if (text) values.name_hi = text;
      return values;
    });
  };

  function clear(values, names) {
    names.forEach(function (n) { if (n in values) values[n] = null; });
  }

  edit.tidy = function (values) {
    if (values.life === 'living') clear(values, ['died']);
    if (values.address_country === 'India') clear(values, ['address_abroad']);
    if (values.address_country === 'Outside India') clear(values, INDIA_ADDRESS);
    return values;
  };

  function showWhen(form, controller, wanted, names) {
    var control = form.elements[controller];
    if (!control) return;
    var sync = function () {
      names.forEach(function (n) {
        if (form.elements[n]) form.elements[n].closest('label').hidden = control.value !== wanted;
      });
    };
    control.addEventListener('change', sync);
    sync();
  }

  function openForm(body, html, onSubmit, onCancel, before) {
    body.innerHTML = html;
    var form = body.querySelector('form');
    showWhen(form, 'life', 'deceased', ['died']);
    showWhen(form, 'address_country', 'India', INDIA_ADDRESS);
    showWhen(form, 'address_country', 'Outside India', ['address_abroad']);
    showWhen(form, 'origin_village_id', NEW_VILLAGE, NEW_VILLAGE_FIELDS);
    form.querySelector('[data-cancel]').addEventListener('click', onCancel);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var msg = form.querySelector('.form-msg');
      var submit = form.querySelector('button[type=submit]');
      msg.textContent = 'Saving…';
      submit.disabled = true;
      edit.withNewVillage(edit.tidy(readForm(form)), FT.api.call).then(function (values) {
        return edit.withHindi(values, before || {}, FT.api.hindi);
      }).then(onSubmit).catch(function (err) {
        submit.disabled = false;
        msg.textContent = err.message;
      });
    });
    var first = form.querySelector('input,select,textarea');
    if (first) first.focus();
  }

  function familyOptions() {
    var out = [['', 'Not recorded']];
    (FT.api.villages || []).forEach(function (v) {
      v.families.forEach(function (f) { out.push([f.id, f.name + ' (' + v.name + ')']); });
    });
    return out;
  }

  var NEW_VILLAGE = '__new';
  var NEW_VILLAGE_FIELDS = ['new_village_name', 'new_village_district', 'new_village_state'];
  LABELS.new_village_name = 'New village name';
  LABELS.new_village_district = 'District (optional)';
  LABELS.new_village_state = 'State';

  edit.villageOptions = function (villages) {
    return [['', 'Choose village']].concat(villages.map(function (v) {
      var where = [v.district, v.state].filter(Boolean).join(', ');
      return [v.id, where ? v.name + ' (' + where + ')' : v.name];
    }).sort(function (a, b) { return a[1].localeCompare(b[1]); }), [[NEW_VILLAGE, '+ Add a new village']]);
  };

  edit.withNewVillage = function (values, call) {
    var wanted = values.origin_village_id === NEW_VILLAGE;
    var place = { name: values.new_village_name, district: values.new_village_district, state: values.new_village_state };
    NEW_VILLAGE_FIELDS.forEach(function (n) { delete values[n]; });
    if (!wanted) return Promise.resolve(values);
    if (!place.name) return Promise.reject(new Error('Enter the new village name'));
    if (!place.state) return Promise.reject(new Error('Choose the state of the new village'));
    return call('POST', '/villages', place).then(function (r) {
      values.origin_village_id = r.id;
      if (FT.api.villages && !FT.api.villages.some(function (v) { return v.id === r.id; })) {
        FT.api.villages.push({ id: r.id, name: place.name, district: place.district, state: place.state, families: [] });
      }
      return values;
    });
  };

  function peopleOptions(people, skip) {
    return [['', '—']].concat(people.filter(function (p) { return p.id !== skip; }).map(function (p) {
      return [p.id, nameOf(p)];
    }).sort(function (a, b) { return a[1].localeCompare(b[1]); }));
  }

  function confirmBox(body, text, yesLabel, onYes) {
    var box = body.querySelector('.sheet-actions');
    box.innerHTML = '<p class="sheet-why">' + esc(text) + '</p>' +
      '<button type="button" data-yes>' + esc(yesLabel) + '</button>' +
      '<button type="button" data-no>Cancel</button><p class="form-msg" role="alert"></p>';
    box.querySelector('[data-yes]').addEventListener('click', function () {
      var yes = this;
      yes.disabled = true;
      onYes().catch(function (err) {
        yes.disabled = false;
        box.querySelector('.form-msg').textContent = err.message;
      });
    });
    return box.querySelector('[data-no]');
  }

  function act(kind, person, node, body) {
    var api = FT.api;
    var back = function () { FT.select(person.id, node); };
    var path = '/people/' + encodeURIComponent(person.id);
    if (kind === 'edit') {
      var load = person.can_move ? api.call('GET', '/people') : Promise.resolve(null);
      load.then(function (people) {
        var names = edit.editNames(!!people);
        var options = { origin_village_id: edit.villageOptions(api.villages || []) };
        if (people) {
          options.father_id = options.mother_id = peopleOptions(people, person.id);
          options.family_id = familyOptions();
        }
        openForm(body, formHtml('Edit ' + nameOf(person), names, person.edit || {}, options, 'Save'), function (values) {
          var diff = edit.changes(person.edit || {}, values);
          if (!Object.keys(diff).length) { back(); return Promise.resolve(); }
          return api.call('PATCH', path, diff).then(function () { api.reloadAt(person.id); });
        }, back, person.edit || {});
      }, function (err) { body.insertAdjacentHTML('beforeend', '<p class="form-msg">' + esc(err.message) + '</p>'); });
    } else if (kind === 'child') {
      openForm(body, formHtml('Add a child of ' + nameOf(person), NEW_CHILD, {}, {}, 'Add'), function (values) {
        return api.call('POST', '/people', Object.assign({ as: 'child', parent_id: person.id }, values))
          .then(function (r) { api.reloadAt(r.id); });
      }, back);
    } else if (kind === 'spouse') {
      var gender = person.gender === 'male' ? 'female' : person.gender === 'female' ? 'male' : '';
      openForm(body, formHtml(spouseLabel(person) + ' for ' + nameOf(person), NEW_SPOUSE,
        { gender: gender }, { family_id: familyOptions(), origin_village_id: edit.villageOptions(api.villages || []) }, 'Add'), function (values) {
        return api.call('POST', '/people', Object.assign({ as: 'spouse', spouse_id: person.id }, values))
          .then(function (r) { api.reloadAt(r.id); });
      }, back);
    } else if (kind === 'father') {
      openForm(body, formHtml('Add the father of ' + nameOf(person), NEW_FATHER, {}, {}, 'Add'), function (values) {
        return api.call('POST', path + '/father', values).then(function (r) {
          location.assign(location.pathname + api.urlFor(r.family_id, person.id));
        });
      }, back);
    } else if (kind === 'delete' || kind === 'request') {
      var stay = person === node ? (FT.parentOf[node.id] || {}).id : node.id;
      var text = kind === 'delete' ? 'Delete ' + nameOf(person) + '? This cannot be undone.'
        : 'Ask an admin to delete ' + nameOf(person) + '?';
      var no = confirmBox(body, text, kind === 'delete' ? 'Yes, delete' : 'Send request', function () {
        return api.call('DELETE', path).then(function (r) {
          api.reloadAt(r.status === 'requested' ? person.id : stay);
        });
      });
      no.addEventListener('click', back);
    }
  }

  function buttonHtml(kind, person) {
    if (kind === 'pending') return '<button type="button" disabled>Deletion pending</button>';
    if (kind === 'blocked') {
      return '<button type="button" class="act-delete" disabled title="' + esc(person.delete_reason) + '">\ud83d\uddd1 Delete</button>' +
        '<p class="sheet-why">\u24d8 ' + esc(person.delete_reason) + '</p>';
    }
    var labels = { edit: '\u270e Edit', child: '+ Add child', spouse: '+ ' + spouseLabel(person), father: '+ Add father',
      'delete': '\ud83d\uddd1 Delete', request: '\ud83d\uddd1 Request delete' };
    return '<button type="button" class="act-' + kind + '" data-act="' + kind + '">' + esc(labels[kind]) + '</button>';
  }

  edit.treeTitle = function (text) {
    var born = /^Born in (.+) family$/.exec(text), married = /^Married into (.+) family$/.exec(text);
    if (born) return 'View ' + born[1] + ' birth family tree';
    if (married) return 'View ' + married[1] + ' family tree';
    return text;
  };

  edit.treeHint = function (text, name) {
    if (/^Born in /.test(text)) return 'Switch to ' + name + '\u2019s birth family lineage';
    if (/^Married into /.test(text)) return name + ' married into this family';
    return 'Open that family tree';
  };

  edit.onSheet = function (person, node, body) {
    var hasSpouse = person !== node || (node.spouses || []).length > 0;
    var html = '';
    var links = (person.links || []).filter(function (l) { return l.family_id !== FT.api.familyId; });
    if (links.length) {
      html += '<div class="sheet-links">' + links.map(function (l) {
        return '<a class="sheet-tree" href="' + esc(FT.api.urlFor(l.family_id, person.id)) + '"><span class="sheet-tree-icon">\ud83c\udf33</span>' +
          '<span><b>' + esc(edit.treeTitle(l.text)) + ' \u2192</b><small>' + esc(edit.treeHint(l.text, nameOf(person))) + '</small></span></a>';
      }).join('') + '</div>';
    }
    var actions = edit.actionsFor(person, hasSpouse);
    if (actions.length) {
      html += '<div class="sheet-actions">' + actions.map(function (a) { return buttonHtml(a, person); }).join('') + '</div>';
    }
    if (!html) return;
    body.insertAdjacentHTML('beforeend', html);
    Array.prototype.forEach.call(body.querySelectorAll('[data-act]'), function (b) {
      b.addEventListener('click', function () { act(b.getAttribute('data-act'), person, node, body); });
    });
  };

  if (typeof FT !== 'undefined') FT.onSheet = edit.onSheet;
})(typeof FT !== 'undefined' ? (FT.edit = {}) : module.exports);

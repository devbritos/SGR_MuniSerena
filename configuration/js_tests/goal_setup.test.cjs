const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {runInNewContext} = require('node:vm');

const source = readFileSync(join(__dirname, '../../templates/configuration/_goal_setup.js.html'), 'utf8');

class Element {
    constructor(text = '') {
        this.children = []; this.text = text; this.dataset = {}; this.style = {};
        this.listeners = {}; this.attributes = {}; this.value = '';
    }
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(' '); }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren() { this.children = []; this.text = ''; }
    addEventListener(event, callback) { (this.listeners[event] ??= []).push(callback); }
    fire(event) { for (const callback of this.listeners[event] || []) callback(); }
    dispatchEvent(event) { this.fire(event.type); }
    setAttribute(name, value) { this.attributes[name] = value; }
    removeAttribute(name) { delete this.attributes[name]; }
}

function boot({modal = false, assigned = '85.50', names = ['Cargo uno', 'Cargo dos']} = {}) {
    const inputs = names.map((name, index) => {
        const input = new Element(); input.value = String(index + 1); input.checked = index === 0;
        input.closest = () => new Element(name); return input;
    });
    const fields = Object.fromEntries(['measuring', 'unity', 'target_value', 'weight', 'period', 'validity'].map(name => [name, new Element()]));
    fields.measuring.options = [{value: '1', dataset: {source: 'ACTIVITIES', countsWeight: '1'}}];
    fields.measuring.selectedIndex = 0;
    fields.period.value = '1'; fields.period.selectedIndex = 0;
    fields.period.options = [new Element('Primer período'), new Element('Segundo período')];
    fields.weight.value = '20'; fields.validity.checked = true;
    const allocation = new Element(), options = new Element();
    const rows = inputs.map(input => {
        const row = new Element(), label = input.closest();
        row.querySelector = selector => selector === 'label' ? label : input;
        return row;
    });
    options.querySelectorAll = selector => selector === '.form-check' ? rows : inputs.filter(input => input.checked);
    const data = new Element(JSON.stringify([
        {position: 1, period: 1, weight: assigned, name: 'Visitas', url: '/goals/1/edit/'},
        {position: 2, period: 1, weight: '50', name: 'Informes', url: '/goals/2/edit/'},
        {position: 1, period: 2, weight: '10', name: 'Otra fecha', url: '/goals/3/edit/'},
    ]));
    const nodes = {'[data-position-search]': new Element(), '[data-position-options]': options,
        '[data-position-count]': new Element(), '[data-source-explanation]': new Element(),
        '[data-weight-allocation]': allocation, '#goal-weight-data': data,
        '[data-weight-scope]': new Element(), '[data-weight-limit]': new Element(),
        '[data-use-available]': new Element(), '[data-position-more]': new Element(),
        '[data-position-empty]': new Element()};
    for (const [name, field] of Object.entries(fields)) nodes[`[name=${name}]`] = field;
    const form = new Element(); form.querySelector = selector => nodes[selector];
    const document = new Element(); document.querySelectorAll = () => modal ? [] : [form];
    document.createElement = () => new Element(); document.createTextNode = text => new Element(text);
    const window = {}; runInNewContext(source, {window, document, Intl, Event: class {constructor(type) {this.type = type;}}});
    const scope = {querySelectorAll: () => [form]};
    if (modal) window.sgrInitializeGoalForms(scope);
    return {fields, inputs, options, allocation, window, scope, rows, nodes};
}

test('shows the precise excess, available percentage and existing goals before submitting', () => {
    const {allocation, fields} = boot();
    assert.match(allocation.textContent, /Disponible para esta meta: 14,5%/);
    assert.match(allocation.textContent, /105,5%.*5,5 puntos porcentuales/);
    assert.match(allocation.textContent, /Visitas: 85,5%/);
    fields.weight.value = '14.50'; fields.weight.fire('input');
    assert.match(allocation.textContent, /Total: 100%. La distribución está completa/);
    assert.doesNotMatch(allocation.textContent, /supera el límite/);
});

test('changing period and selecting multiple positions recalculates each allocation', () => {
    const {allocation, fields, inputs, options} = boot();
    inputs[1].checked = true; options.fire('change');
    assert.match(allocation.textContent, /Cargo dos.*Total con esta meta: 70%/);
    fields.period.value = '2'; fields.period.selectedIndex = 1; fields.period.fire('change');
    assert.match(allocation.textContent, /Total con esta meta: 30%/);
    assert.doesNotMatch(allocation.textContent, /Visitas|supera el límite/);
});

test('inactive goals and inactive indicators do not consume the available allocation', () => {
    const {allocation, fields} = boot();
    fields.validity.checked = false; fields.validity.fire('change');
    assert.match(allocation.textContent, /Total asignado: 85,5%/);
    assert.doesNotMatch(allocation.textContent, /supera el límite/);
    fields.validity.checked = true;
    fields.measuring.options[0].dataset.countsWeight = '0'; fields.measuring.fire('change');
    assert.match(allocation.textContent, /Total asignado: 85,5%/);
});

test('initializes forms loaded in the dashboard modal once and handles missing selections', () => {
    const {allocation, window, scope, fields, inputs, options} = boot({modal: true});
    assert.match(allocation.textContent, /105,5%/);
    window.sgrInitializeGoalForms(scope);
    assert.equal(fields.weight.listeners.input.length, 1);
    inputs[0].checked = false; options.fire('change');
    assert.match(allocation.textContent, /Selecciona el período y al menos un cargo/);
});

test('shows the available allocation next to each cargo and keeps selected cargos visible when searching', () => {
    const {rows, nodes} = boot();
    assert.match(rows[0].textContent, /Disponible: 14,5%/);
    assert.match(rows[1].textContent, /Disponible: 50%/);
    nodes['[data-position-search]'].value = 'nadie';
    nodes['[data-position-search]'].fire('input');
    assert.equal(rows[0].hidden, false);
    assert.equal(rows[1].hidden, true);
    assert.match(nodes['[data-position-count]'].textContent, /1 cargo.*Cargo uno/);
});

test('assigns the lowest available percentage to every selected cargo only after a click', () => {
    const {nodes, inputs, options, fields, allocation} = boot();
    inputs[1].checked = true; options.fire('change');
    assert.equal(fields.weight.value, '20');
    assert.match(nodes['[data-weight-scope]'].textContent, /Cargo uno, Cargo dos/);
    assert.match(nodes['[data-weight-limit]'].textContent, /Máximo para todos.*14,5%.*Cargo uno/);
    const button = nodes['[data-use-available]'];
    assert.equal(button.disabled, false); button.fire('click');
    assert.equal(fields.weight.value, '14.5');
    assert.match(allocation.textContent, /Cargo uno.*Esta meta 14,5%.*Total: 100%/);
    assert.match(allocation.textContent, /Cargo dos.*Esta meta 14,5%.*Total con esta meta: 64,5%/);
    assert.doesNotMatch(allocation.textContent, /supera el límite/);
});

test('does not suggest an allocation for inactive goals or when no cargos are selected', () => {
    const {nodes, fields, inputs, options} = boot();
    const button = nodes['[data-use-available]'];
    fields.validity.checked = false; fields.validity.fire('change');
    assert.equal(button.disabled, true);
    inputs[0].checked = false; options.fire('change');
    assert.equal(button.disabled, true);
    assert.match(nodes['[data-weight-scope]'].textContent, /Elige los cargos/);
});

test('explains when a cargo has already distributed its full 100%', () => {
    const {nodes, rows, fields, allocation} = boot({assigned: '100'});
    assert.match(rows[0].textContent, /Disponible: 0%/);
    assert.equal(nodes['[data-use-available]'].disabled, true);
    assert.match(nodes['[data-weight-limit]'].textContent, /ajusta primero las otras metas/);
    assert.match(allocation.textContent, /120%.*20 puntos porcentuales/);
    assert.equal(fields.weight.value, '20');
});

test('keeps a short cargo list, expands on request and preserves selected cargos when collapsed', () => {
    const {rows, nodes, inputs, options} = boot({names: ['Uno', 'Dos', 'Tres', 'Cuatro', 'Cinco', 'Seis']});
    const more = nodes['[data-position-more]'];
    assert.equal(rows.filter(row => !row.hidden).length, 4);
    assert.equal(more.hidden, false);
    more.fire('click');
    assert.equal(rows.filter(row => !row.hidden).length, 6);
    assert.equal(more.attributes['aria-expanded'], 'true');
    inputs[5].checked = true; options.fire('change'); more.fire('click');
    assert.equal(rows[5].hidden, false);
    assert.equal(rows[4].hidden, true);
    const search = nodes['[data-position-search]'];
    search.value = 'Cinco'; search.fire('input');
    assert.equal(rows[4].hidden, false);
    assert.equal(rows[5].hidden, false);
    assert.equal(more.hidden, true);
    search.value = 'sin coincidencias'; search.fire('input');
    assert.equal(nodes['[data-position-empty]'].hidden, false);
});

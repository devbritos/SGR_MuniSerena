const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {runInNewContext} = require('node:vm');
const source = readFileSync(join(__dirname, '../../templates/personal/_functionary_form_script.js.html'), 'utf8');

function boot({modal = false, manual = false, selectedIndex = 1} = {}) {
    const roles = ['10', '20', '30'].map(value => ({value, checked: manual && value === '30', disabled: false}));
    const listeners = {};
    const position = {
        selectedIndex,
        options: [{value: '', dataset: {}},
            {value: '1', dataset: {defaultRole: '10', defaultRoleLabel: 'Coordinador'}},
            {value: '2', dataset: {defaultRole: '20', defaultRoleLabel: 'Verificador'}},
            {value: '3', dataset: {}}],
        get value() { return this.options[this.selectedIndex].value; },
        addEventListener(name, callback) { (listeners[name] ??= []).push(callback); },
    };
    const status = {};
    const form = {dataset: {}, querySelector: selector => selector === '[name=position]' ? position : status,
        querySelectorAll: () => roles};
    const scope = {querySelectorAll: () => [form]};
    const document = {querySelectorAll: () => modal ? [] : [form], addEventListener() {}};
    const window = {};
    runInNewContext(source, {window, document});
    if (modal) window.sgrInitializeFunctionaryForms(scope);
    function select(index) {position.selectedIndex = index; for (const callback of listeners.change) callback();}
    return {roles, status, select, window, scope, listeners};
}

test('selects the position default role immediately and explains its automatic assignment', () => {
    const {roles, status} = boot();
    assert.equal(roles[0].checked, true);
    assert.equal(roles[0].disabled, true);
    assert.match(status.textContent, /Rol asignado por el cargo: Coordinador/);
});

test('switching cargos replaces the automatic role and preserves manually selected extras', () => {
    const {roles, select} = boot({manual: true});
    select(2);
    assert.equal(roles[0].checked, false);
    assert.equal(roles[0].disabled, false);
    assert.equal(roles[1].checked, true);
    assert.equal(roles[2].checked, true);
    select(3);
    assert.equal(roles[1].checked, false);
    assert.equal(roles[1].disabled, false);
    assert.equal(roles[2].checked, true);
});

test('a role selected manually stays selected after being used as a default for another cargo', () => {
    const {roles, select} = boot({selectedIndex: 0});
    roles[0].checked = true;
    select(1); select(2);
    assert.equal(roles[0].checked, true);
    assert.equal(roles[0].disabled, false);
});

test('explains missing configurations and does not guess a role', () => {
    const {roles, status, select} = boot({selectedIndex: 3});
    assert.match(status.textContent, /no tiene un rol por defecto activo/);
    assert.equal(roles.some(role => role.checked), false);
    select(0);
    assert.match(status.textContent, /Elige un cargo/);
});

test('initializes a form inside the modal only once', () => {
    const {roles, window, scope, listeners} = boot({modal: true});
    window.sgrInitializeFunctionaryForms(scope);
    assert.equal(roles[0].checked, true);
    assert.equal(listeners.change.length, 1);
});

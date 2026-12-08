const {test} = require('node:test');
const assert = require('node:assert/strict');
const {findResults} = require('../../static/js/municipal-navigation.js');
const index = [
    {label: 'Atención ciudadana', category: 'Gestión ciudadana'},
    {label: 'Registrar actividad', category: 'Acciones rápidas'},
    {label: 'Agenda', category: 'Agenda y eventos'},
];
test('search ignores case and accents and matches category plus label', () => {
    assert.equal(findResults(index, 'ATENCION')[0].label, 'Atención ciudadana');
    assert.equal(findResults(index, 'gestion ATENCIÓN').length, 1);
    assert.equal(findResults(index, 'rápidas ACTIVIDAD').length, 1);
});
test('empty search lists authorized index and unknown terms return no results', () => {
    assert.deepEqual(findResults(index, '  '), index);
    assert.deepEqual(findResults(index, 'funcionarios'), []);
    assert.equal(index.length, 3);
});

(function () {
    'use strict';
    const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    // Also exported for the keyboard/search regression tests without a browser.
    const findResults = (index, query) => {
        const words = normalize(query).split(/\s+/).filter(Boolean);
        return index.filter(item => words.every(word => normalize(item.label + ' ' + item.category).includes(word)));
    };
    if (typeof module !== 'undefined') module.exports = {normalize, findResults};
    if (typeof document === 'undefined') return;

    document.addEventListener('DOMContentLoaded', function () {
        const sidebar = document.getElementById('sidebarMenu');
        const toggle = document.getElementById('sidebarMenuToggle');
        const pin = document.getElementById('sidebarPinToggle');
        const scope = sidebar?.dataset.navUser || 'anonymous';
        const prefix = 'sgr-navigation-' + scope + '-';
        const read = (key, fallback) => {
            try { const value = localStorage.getItem(prefix + key); return value === null ? fallback : JSON.parse(value); }
            catch (_) { return fallback; }
        };
        const write = (key, value) => { try { localStorage.setItem(prefix + key, JSON.stringify(value)); } catch (_) {} };
        if (sidebar && toggle && window.bootstrap) {
            const offcanvas = bootstrap.Offcanvas.getOrCreateInstance(sidebar);
            let collapsed = read('collapsed', false);
            const desktop = window.matchMedia('(min-width: 992px)');
            const pinned = () => document.body.classList.contains('sidebar-pinned');
            const groups = [...sidebar.querySelectorAll('[data-navigation-group]')];
            let syncingGroups = false;
            function updateControls() {
                const isCollapsed = desktop.matches && pinned() && collapsed;
                document.body.classList.toggle('sidebar-collapsed', isCollapsed);
                syncingGroups = true;
                groups.forEach(group => {
                    group.open = isCollapsed || Boolean(group.querySelector('[aria-current="page"]')) || read('group-' + group.dataset.navigationGroup, group.dataset.defaultOpen === 'true');
                });
                // Toggle events are queued by the browser after changing `open`.
                setTimeout(() => { syncingGroups = false; }, 0);
                const expanded = pinned() ? !isCollapsed : sidebar.classList.contains('show');
                toggle.setAttribute('aria-expanded', String(expanded));
                const label = expanded ? 'Contraer menú' : 'Expandir menú';
                toggle.setAttribute('aria-label', label);
                toggle.title = label;
                if (pin) {
                    pin.setAttribute('aria-pressed', String(pinned()));
                    pin.title = pinned() ? 'Desfijar menú' : 'Fijar menú';
                    pin.setAttribute('aria-label', pin.title);
                    pin.querySelector('i').className = pinned() ? 'bi bi-pin-angle-fill' : 'bi bi-pin-angle';
                }
            }
            function setPinned(value, persist) {
                document.body.classList.toggle('sidebar-pinned', desktop.matches && value);
                if (persist) window.sgrUiPreferences.write('sgr-sidebar-pinned', value);
                updateControls();
            }
            groups.forEach(group => {
                const key = 'group-' + group.dataset.navigationGroup;
                group.dataset.defaultOpen = String(group.open);
                // The current page always stays discoverable on a new navigation.
                group.open = Boolean(group.querySelector('[aria-current="page"]')) || read(key, group.open);
                group.addEventListener('toggle', () => {
                    if (!syncingGroups && !document.body.classList.contains('sidebar-collapsed')) write(key, group.open);
                });
            });
            toggle.addEventListener('click', () => {
                if (desktop.matches && pinned()) {
                    collapsed = !collapsed;
                    write('collapsed', collapsed);
                    updateControls();
                } else offcanvas.toggle();
            });
            pin?.addEventListener('click', () => {
                offcanvas.hide();
                collapsed = false;
                write('collapsed', false);
                setPinned(!pinned(), true);
            });
            sidebar.addEventListener('shown.bs.offcanvas', updateControls);
            sidebar.addEventListener('hidden.bs.offcanvas', updateControls);
            desktop.addEventListener('change', () => {
                offcanvas.hide();
                setPinned(window.sgrUiPreferences.read('sgr-sidebar-pinned'), false);
            });
            setPinned(window.sgrUiPreferences.read('sgr-sidebar-pinned'), false);
        }

        const dialog = document.getElementById('navigationSearch');
        const input = document.getElementById('navigationSearchInput');
        const list = document.getElementById('navigationSearchResults');
        const status = document.getElementById('navigationSearchStatus');
        const data = document.getElementById('navigation-index');
        if (!dialog || !input || !data) return;
        const index = JSON.parse(data.textContent);
        let results = [], selected = 0, returnFocus;
        function select(position) {
            selected = position;
            [...list.children].forEach((node, idx) => node.setAttribute('aria-selected', String(idx === selected)));
            if (results.length) {
                input.setAttribute('aria-activedescendant', 'navigation-result-' + selected);
                list.children[selected]?.scrollIntoView({block: 'nearest'});
            } else input.removeAttribute('aria-activedescendant');
        }
        function render() {
            results = findResults(index, input.value);
            list.replaceChildren();
            results.forEach((item, idx) => {
                const node = document.createElement('li');
                node.id = 'navigation-result-' + idx;
                node.setAttribute('role', 'option');
                const label = document.createElement('span');
                const category = document.createElement('small');
                label.textContent = item.label;
                category.textContent = item.category;
                node.append(label, category);
                node.addEventListener('click', () => window.location.assign(item.url));
                list.append(node);
            });
            status.textContent = results.length ? results.length + ' resultados disponibles' : 'No se encontraron módulos o acciones.';
            select(0);
        }
        function open() {
            if (dialog.open) return;
            returnFocus = document.activeElement;
            input.value = '';
            dialog.showModal();
            render();
            input.focus();
        }
        document.querySelectorAll('[data-navigation-search]').forEach(button => button.addEventListener('click', open));
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && dialog.open) {
                event.preventDefault();
                dialog.close();
                return;
            }
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
                event.preventDefault();
                if (dialog.open) dialog.close(); else open();
            }
        });
        dialog.querySelector('[data-search-close]').addEventListener('click', () => dialog.close());
        dialog.addEventListener('close', () => returnFocus?.focus());
        dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
        input.addEventListener('input', render);
        input.addEventListener('keydown', event => {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (results.length) select((selected + (event.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length);
            }
            if (event.key === 'Enter' && results[selected]) {
                event.preventDefault();
                window.location.assign(results[selected].url);
            }
        });
        // Native dialog provides focus containment and Escape handling.
    });
}());

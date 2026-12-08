(function () {
    'use strict';
    // Delegated listener survives the system's existing live content refreshes.
    document.addEventListener('click', function (event) {
        const link = event.target.closest('[data-semaphore-drawer]');
        if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return;
        const drawer = document.getElementById(link.dataset.semaphoreDrawer);
        if (!drawer || !window.bootstrap?.Offcanvas) return; // Keep the existing detail URL usable.
        event.preventDefault();
        const returnScroll = window.scrollY;
        const content = document.getElementById('page-content');
        const previousRefreshGuard = content?.dataset.hasUnsavedChanges;
        // Reuse the existing refresh guard so incoming updates cannot replace
        // an open drawer or its focused controls.
        if (content) content.dataset.hasUnsavedChanges = 'true';
        drawer.addEventListener('hidden.bs.offcanvas', function () {
            if (content) {
                if (previousRefreshGuard === undefined) delete content.dataset.hasUnsavedChanges;
                else content.dataset.hasUnsavedChanges = previousRefreshGuard;
            }
            if (link.isConnected) link.focus({preventScroll: true});
            window.scrollTo({top: returnScroll, behavior: 'instant'});
            document.dispatchEvent(new CustomEvent('sgr:semaphore-detail-closed'));
        }, {once: true});
        bootstrap.Offcanvas.getOrCreateInstance(drawer).show(link);
    });
    document.addEventListener('change', function (event) {
        if (!event.target.matches('.semaphore-filters select, .semaphore-critical input')) return;
        event.target.closest('form').requestSubmit();
    });
}());

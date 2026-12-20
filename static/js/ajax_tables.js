(function () {
    function loadAjaxTable(container, targetUrl) {
        const tableId = container.getAttribute('data-ajax-table');
        if (!tableId || !targetUrl) return;

        container.style.opacity = '0.55';
        container.style.pointerEvents = 'none';

        fetch(targetUrl, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        })
            .then(function (resp) {
                if (!resp.ok) throw new Error('Network response failed');
                return resp.text();
            })
            .then(function (html) {
                const parser = new DOMParser();
                const doc = parser.parseFromString(html, 'text/html');
                const updated = doc.querySelector('[data-ajax-table="' + tableId + '"]');
                if (updated) {
                    container.innerHTML = updated.innerHTML;
                    if (window.history && window.history.replaceState) {
                        window.history.replaceState(null, '', targetUrl);
                    }
                } else {
                    window.location.href = targetUrl;
                }
            })
            .catch(function () {
                window.location.href = targetUrl;
            })
            .finally(function () {
                container.style.opacity = '';
                container.style.pointerEvents = '';
            });
    }

    document.addEventListener('click', function (event) {
        const link = event.target.closest('a.wi-ajax-link');
        if (!link) return;
        const container = link.closest('[data-ajax-table]');
        if (!container) return;

        event.preventDefault();
        loadAjaxTable(container, link.getAttribute('href'));
    });

    document.addEventListener('submit', function (event) {
        const form = event.target;
        if (!form || !form.matches || !form.matches('form')) return;
        if ((form.getAttribute('method') || 'get').toLowerCase() !== 'get') return;
        const container = form.closest('[data-ajax-table]');
        if (!container) return;

        event.preventDefault();
        const url = new URL(form.getAttribute('action') || window.location.pathname, window.location.origin);
        const params = new URLSearchParams(new FormData(form));
        url.search = params.toString();
        loadAjaxTable(container, url.pathname + url.search);
    });
})();

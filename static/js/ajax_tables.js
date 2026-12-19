(function () {
    document.addEventListener('click', function (event) {
        const link = event.target.closest('a.wi-ajax-link');
        if (!link) return;
        const container = link.closest('[data-ajax-table]');
        if (!container) return;

        event.preventDefault();
        const tableId = container.getAttribute('data-ajax-table');
        const targetUrl = link.getAttribute('href');
        if (!targetUrl) return;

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
    });
})();

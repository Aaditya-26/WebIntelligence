(function () {
    const searchInput = document.getElementById('guideSearchInput');
    if (searchInput) {
        const items = Array.from(document.querySelectorAll('[data-guide-searchable]'));
        searchInput.addEventListener('input', function () {
            const q = searchInput.value.trim().toLowerCase();
            items.forEach(function (el) {
                const text = (el.textContent || '').toLowerCase();
                el.style.display = !q || text.includes(q) ? '' : 'none';
            });
        });
    }

    const tocLinks = Array.from(document.querySelectorAll('.guide-toc-link'));
    if (tocLinks.length && 'IntersectionObserver' in window) {
        const map = new Map();
        tocLinks.forEach(function (link) {
            const id = (link.getAttribute('href') || '').replace(/^#/, '');
            const target = id ? document.getElementById(id) : null;
            if (target) map.set(target, link);
        });
        const obs = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    tocLinks.forEach(function (l) { l.classList.remove('active'); });
                    const active = map.get(entry.target);
                    if (active) active.classList.add('active');
                }
            });
        }, { rootMargin: '-20% 0px -70% 0px' });
        map.forEach(function (_, target) { obs.observe(target); });
    }
})();

window.WICharts = (function () {
    const PALETTE = [
        '#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ec4899',
        '#8b5cf6', '#14b8a6', '#f97316', '#6366f1', '#06b6d4',
        '#84cc16', '#e11d48', '#a855f7', '#0284c7', '#059669'
    ];

    function buildHistogram(values, binCount, decimals) {
        const clean = (values || []).map(Number).filter(function (v) { return !Number.isNaN(v); });
        if (!clean.length) {
            return { labels: ['No data'], counts: [0] };
        }
        const minVal = Math.min.apply(null, clean);
        const maxVal = Math.max.apply(null, clean);
        if (minVal === maxVal) {
            return { labels: [minVal.toFixed(decimals || 2)], counts: [clean.length] };
        }
        const bins = binCount || 5;
        const step = (maxVal - minVal) / bins;
        const counts = new Array(bins).fill(0);
        clean.forEach(function (v) {
            let idx = Math.floor((v - minVal) / step);
            if (idx >= bins) idx = bins - 1;
            counts[idx] += 1;
        });
        const d = typeof decimals === 'number' ? decimals : 2;
        const labels = counts.map(function (_, i) {
            const start = (minVal + i * step).toFixed(d);
            const end = (minVal + (i + 1) * step).toFixed(d);
            return start + ' – ' + end;
        });
        return { labels: labels, counts: counts };
    }

    function bindSwitcher(containerId, renderFn) {
        const container = document.getElementById(containerId);
        if (!container) return;
        const buttons = container.querySelectorAll('[data-chart-type]');
        buttons.forEach(function (btn) {
            btn.addEventListener('click', function () {
                buttons.forEach(function (b) {
                    b.classList.remove('btn-primary');
                    b.classList.add('btn-outline-secondary');
                });
                btn.classList.remove('btn-outline-secondary');
                btn.classList.add('btn-primary');
                renderFn(btn.getAttribute('data-chart-type'));
            });
        });
        const activeBtn = container.querySelector('.btn-primary[data-chart-type]') || buttons[0];
        if (activeBtn) {
            renderFn(activeBtn.getAttribute('data-chart-type'));
        }
    }

    return {
        PALETTE: PALETTE,
        buildHistogram: buildHistogram,
        bindSwitcher: bindSwitcher
    };
})();

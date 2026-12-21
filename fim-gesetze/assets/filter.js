// Text filter for long lists. Markup:
//   <input data-filter-list="list-id" data-filter-count="count-id" data-filter-empty="empty-id">
// List items are matched against their data-search attribute, or their text.
(function () {
    function debounce(fn, ms) {
        let t;
        return function () { clearTimeout(t); t = setTimeout(fn, ms); };
    }

    document.querySelectorAll('input[data-filter-list]').forEach(function (input) {
        const list = document.getElementById(input.dataset.filterList);
        const count = document.getElementById(input.dataset.filterCount);
        const empty = document.getElementById(input.dataset.filterEmpty);
        const items = Array.from(list.children).map(function (el) {
            return { el: el, search: (el.dataset.search || el.textContent).toLowerCase() };
        });

        function apply() {
            const q = input.value.trim().toLowerCase();
            let visible = 0;
            for (const item of items) {
                const show = !q || item.search.includes(q);
                item.el.hidden = !show;
                if (show) visible++;
            }
            if (count) count.textContent = visible.toLocaleString('de-DE');
            if (empty) empty.hidden = visible > 0;
        }

        input.addEventListener('input', debounce(apply, 150));
        apply();
    });
})();

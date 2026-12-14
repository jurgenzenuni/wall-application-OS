// Enable toggling on all pages (supports multiple toggles: top and mobile bottom)
document.addEventListener('DOMContentLoaded', function () {
    const toggles = Array.from(document.querySelectorAll('#themeToggle, .theme-toggle'));
    if (!toggles.length) return;

    const setIconFor = (btn, dark) => {
        const i = btn.querySelector('i');
        if (!i) return;
        i.className = dark ? 'fa-solid fa-sun' : 'fa-regular fa-moon';
        btn.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
    };

    const applyIconAll = () => {
        const dark = document.body.classList.contains('dark-mode');
        toggles.forEach(btn => setIconFor(btn, dark));
    };

    applyIconAll();

    toggles.forEach(btn => {
        btn.addEventListener('click', function () {
            const nowDark = !document.body.classList.contains('dark-mode');
            document.body.classList.toggle('dark-mode');
            try { localStorage.setItem('theme', nowDark ? 'dark' : 'light'); } catch (e) { }
            applyIconAll();
        });
    });
});

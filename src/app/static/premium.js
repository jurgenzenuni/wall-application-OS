// Hook up Go Premium button
document.addEventListener('DOMContentLoaded', function () {
    const btn = document.getElementById('goPremiumButton');
    if (!btn) return;
    btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
            const res = await fetch('/billing/checkout', {
                method: 'POST',
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                    'X-CSRFToken': (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || ''
                }
            });
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                alert(data.error || 'Failed to start checkout. Please sign in and try again.');
                return;
            }
            const data = await res.json();
            if (data.url) {
                window.location.href = data.url;
            } else {
                alert('Unexpected response from server.');
            }
        } catch (e) {
            alert('Network error. Please try again.');
        } finally {
            btn.disabled = false;
        }
    });
});

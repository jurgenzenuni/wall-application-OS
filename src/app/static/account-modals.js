document.querySelector('#loginModal form').addEventListener('submit', function (e) {
    e.preventDefault();
    const messageEl = this.closest('.auth-modal-body').querySelector('.auth-modal-message');

    fetch(this.action, {
        method: 'POST',
        body: new FormData(this),
        headers: {
            'X-CSRFToken': this.querySelector('[name=csrfmiddlewaretoken]').value
        }
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                // Close the modal
                const loginModal = bootstrap.Modal.getInstance(document.getElementById('loginModal'));
                loginModal.hide();
                // Remove show_login param and refresh
                const url = new URL(window.location.href);
                url.searchParams.delete('show_login');
                window.location.href = url.pathname + url.search;
            } else {
                messageEl.textContent = data.message;
                messageEl.style.display = 'block';
            }
        });
});

document.querySelector('#registerModal form').addEventListener('submit', function (e) {
    e.preventDefault();
    const messageEl = this.closest('.auth-modal-body').querySelector('.auth-modal-message');

    fetch(this.action, {
        method: 'POST',
        body: new FormData(this),
        headers: {
            'X-CSRFToken': this.querySelector('[name=csrfmiddlewaretoken]').value,
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                // Close the modal
                const registerModal = bootstrap.Modal.getInstance(document.getElementById('registerModal'));
                registerModal.hide();
                // Reset the form
                this.reset();
                // Refresh the page (without any params)
                window.location.href = window.location.pathname;
            } else {
                messageEl.textContent = data.message || 'Registration failed. Please try again.';
                messageEl.style.display = 'block';
            }
        });
});


document.addEventListener('DOMContentLoaded', function () {
    // Check for show_login parameter in URL
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('show_login')) {
        // Show the login modal
        const loginModal = new bootstrap.Modal(document.getElementById('loginModal'));
        loginModal.show();
    }
});

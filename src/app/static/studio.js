const textarea = document.querySelector('.prompt-input');
const ratioToggles = document.querySelectorAll('.ratio-toggle');
const aspectRatioInput = document.getElementById('aspectRatio');
const generateForm = document.getElementById('generateForm');
const loadingOverlay = document.getElementById('loading');

ratioToggles.forEach(toggle => {
    toggle.addEventListener('click', () => {
        ratioToggles.forEach(item => item.classList.toggle('active', item === toggle));
        aspectRatioInput.value = toggle.dataset.ratio;
    });
});

// Textarea auto-resize
textarea.addEventListener('input', function () {
    this.style.height = 'auto';
    this.style.height = this.scrollHeight + 'px';
});

async function requestGeneration(form, polling) {
    const body = polling ? new FormData() : new FormData(form);
    if (polling) body.set('action', 'status');
    const response = await fetch(form.getAttribute('action'), {
        method: 'POST',
        body,
        headers: {
            'Accept': 'application/json',
            'X-Requested-With': 'XMLHttpRequest',
            'X-CSRFToken': form.elements.csrfmiddlewaretoken.value
        }
    });
    if (response.redirected || response.status === 401) {
        throw new Error('Your session expired. Sign in again.');
    }
    if (!response.headers.get('content-type')?.includes('application/json')) {
        if (response.status === 403) throw new Error('Refresh Studio to renew your session.');
        throw new Error('Studio returned an unexpected response (HTTP ' + response.status +
            '). Refresh Studio to check progress before starting another generation.');
    }
    const data = await response.json().catch(() => null);
    if (!data) throw new Error('Incomplete Studio response. Refresh to check progress.');
    return {response, data};
}

const submitForm = async function (e) {
    e?.preventDefault();

    // Get all required elements at the start
    const form = generateForm;
    const button = form.querySelector('.generate-btn');
    const dots = form.querySelector('.loading-dots');

    if (!button || !dots) {
        console.error('Required elements not found:', { button: !!button, dots: !!dots });
        alert('An error occurred. Please refresh the page and try again.');
        return;
    }

    try {
        // Show loading state
        button.disabled = true;
        // Keep the loading-dots span by updating only the text node
        button.firstChild.textContent = 'Generating';
        dots.style.display = 'inline';
        loadingOverlay.style.display = 'flex';

        const polling = form.dataset.pending === 'true';
        let result = await requestGeneration(form, polling);
        while (result.response.status === 202 && result.data.pending) {
            form.dataset.pending = 'true';
            await new Promise(resolve => setTimeout(resolve, 3000));
            result = await requestGeneration(form, true);
        }
        const {response, data} = result;
        form.dataset.pending = 'false';
        if (!response.ok) {
            if (data && data.upgrade) {
                // Show premium modal
                try {
                    const modalEl = document.getElementById('premiumModal');
                    const m = new bootstrap.Modal(modalEl);
                    m.show();
                } catch (e) {
                    // Fallback if Bootstrap JS namespace isn't available
                    const modalEl = document.getElementById('premiumModal');
                    modalEl.classList.add('show');
                    modalEl.style.display = 'block';
                    modalEl.removeAttribute('aria-hidden');
                }
                return; // stop normal flow
            }
            throw new Error(data.error || 'Failed to generate image');
        }

        if (data.detail) {
            window.location.assign(data.detail);
            return;
        }
        if (data.image_url) {
            alert("Generated, but saving failed. Download this temporary image now.");
            let container = document.querySelector('.image-container');
            if (!container) {
                container = document.createElement('div');
                container.className = 'image-container';
                document.querySelector('.ai-container').appendChild(container);
            }

            container.innerHTML = `
                <img src="${data.image_url}" alt="Generated Image" class="generated-image">
                <button id="downloadButton" class="download-button">Download</button>
            `;

            // Add download functionality
            document.getElementById('downloadButton').addEventListener('click', function () {
                fetch(data.image_url)
                    .then(response => response.blob())
                    .then(blob => {
                        const link = document.createElement('a');
                        link.href = URL.createObjectURL(blob);
                        link.download = data.image_url.split('/').pop();
                        link.click();
                        URL.revokeObjectURL(link.href);
                    });
            });
        }
    } catch (error) {
        console.error('Error:', error);
        alert(error.message || 'An error occurred while generating the image');
    } finally {
        // Reset form state
        if (button && dots) {
            button.disabled = false;
            button.firstChild.textContent = 'Generate Image';
            dots.style.display = 'none';
        }
        loadingOverlay.style.display = 'none';
    }
};

// Add form submission listener
generateForm.addEventListener('submit', submitForm);
if (generateForm.dataset.pending === 'true') submitForm();

// Showcase scroll-in animations
(function setupShowcaseAnimations() {
    const cards = document.querySelectorAll('.ai-card');
    if (!cards.length) return;

    // Initial hidden state is controlled via CSS.
    if (!('IntersectionObserver' in window)) {
        cards.forEach(c => c.classList.add('in-view'));
        return;
    }
    const isMobile = window.matchMedia('(max-width: 768px)').matches;
    const options = isMobile ? { threshold: 0.05, rootMargin: '0px 0px 25% 0px' }
        : { threshold: 0.15, rootMargin: '0px 0px 10% 0px' };
    const ob = new IntersectionObserver((entries) => {
        entries.forEach(e => {
            if (e.isIntersecting) {
                e.target.classList.add('in-view');
                ob.unobserve(e.target);
            }
        })
    }, options);
    cards.forEach(c => ob.observe(c));
})();

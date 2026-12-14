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

// Form submission
const submitForm = async function (e) {
    e.preventDefault();

    // Get all required elements at the start
    const form = this;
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

        const response = await fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
            }
        });

        const data = await response.json();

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

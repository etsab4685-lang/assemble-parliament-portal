// js/main.js

// Function to apply site settings from localStorage
function applySiteSettings() {
    const defaultSettings = {
        siteName: 'الجمعية الوطنية التشادية',
        logoUrl: 'img/assm.jpeg'
    };
    const settings = JSON.parse(localStorage.getItem('siteSettings')) || defaultSettings;

    // Update site titles
    if (document.title.includes('الجمعية الوطنية التشادية')) {
        document.title = document.title.replace('الجمعية الوطنية التشادية', settings.siteName);
    } else if (document.title.includes('الجمعية الوطنية')) {
        document.title = document.title.replace('الجمعية الوطنية', settings.siteName);
    }

    // Update navbar brand logos
    document.querySelectorAll('.navbar-brand img').forEach(logo => {
        logo.src = settings.logoUrl;
        logo.alt = `شعار ${settings.siteName}`;
    });

    // Update navbar brand text (for pages that use text)
    document.querySelectorAll('.navbar-brand:not(:has(img))').forEach(brand => {
        const icon = brand.querySelector('i');
        brand.innerHTML = (icon ? icon.outerHTML + ' ' : '') + settings.siteName;
    });

    // Update hero title on index.html
    const heroTitle = document.querySelector('.hero-title');
    if (heroTitle) {
        heroTitle.textContent = settings.siteName;
    }

    // Apply Dark Mode if enabled
    if (localStorage.getItem('darkMode') === 'enabled') {
        document.documentElement.setAttribute('data-bs-theme', 'dark');
    }
}

function toggleDarkMode() {
    const isDark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
    const newTheme = isDark ? 'light' : 'dark';
    document.documentElement.setAttribute('data-bs-theme', newTheme);
    localStorage.setItem('darkMode', newTheme === 'dark' ? 'enabled' : 'disabled');
}

document.addEventListener('DOMContentLoaded', function() {
    // Apply settings on page load
    applySiteSettings();

    // Initialize AOS
    if (typeof AOS !== 'undefined') {
        AOS.init({
            duration: 800,
            once: true
        });
    }

    // Navbar shrink on scroll for fixed-top navbars
    const navbar = document.querySelector('.navbar.fixed-top');
    if (navbar) {
        // Initial state
        if (window.scrollY > 50) {
            navbar.classList.add('bg-dark', 'shadow');
        }
        // Scroll listener
        window.addEventListener('scroll', () => {
            if (window.scrollY > 50) {
                navbar.classList.add('bg-dark', 'shadow');
            } else {
                navbar.classList.remove('bg-dark', 'shadow');
            }
        });
    }

    // Contact form submission logic
    const contactForm = document.getElementById('contactForm');
    if (contactForm) {
        contactForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            const submitButton = contactForm.querySelector('button[type="submit"]');
            submitButton.disabled = true;
            try {
                await parliamentApiRequest('/messages', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        name: document.getElementById('contactName').value.trim(),
                        email: document.getElementById('contactEmail').value.trim(),
                        type: document.getElementById('contactType').value,
                        subject: document.getElementById('contactSubject').value.trim(),
                        message: document.getElementById('contactMessage').value.trim()
                    })
                });
                alert(window.SITE_LANGUAGE === 'fr'
                    ? 'Merci ! Votre message a bien été envoyé à l’administration.'
                    : 'شكراً لك! تم إرسال رسالتك إلى الإدارة بنجاح.');
                contactForm.reset();
            } catch (error) {
                alert(window.SITE_LANGUAGE === 'fr'
                    ? error.message || 'Impossible d’envoyer le message. Veuillez réessayer plus tard.'
                    : error.message || 'تعذر إرسال الرسالة. يرجى المحاولة لاحقاً.');
            } finally {
                submitButton.disabled = false;
            }
        });
    }
});
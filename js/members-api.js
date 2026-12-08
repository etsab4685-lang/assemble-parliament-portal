// واجهة مشتركة لبيانات أعضاء البرلمان المحفوظة في خادم المشروع.
const PARLIAMENT_API_URL = window.PARLIAMENT_API_URL === '__STATIC_PAGES__'
    ? '__STATIC_PAGES__'
    : (window.PARLIAMENT_API_URL || 'http://localhost:5000');

let connectionMessageTimer = null;

function showConnectionMessage(message, visible = true) {
    if (!document.body) {
        document.addEventListener('DOMContentLoaded', () => showConnectionMessage(message, visible), { once: true });
        return;
    }
    let status = document.getElementById('siteConnectionStatus');
    if (!status) {
        status = document.createElement('div');
        status.id = 'siteConnectionStatus';
        status.className = 'site-connection-status';
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');
        status.setAttribute('aria-atomic', 'true');
        document.body.append(status);
    }
    status.textContent = message;
    status.hidden = !visible;
    if (visible && connectionMessageTimer !== null) {
        clearTimeout(connectionMessageTimer);
        connectionMessageTimer = null;
    }
}

window.addEventListener('offline', () => {
    showConnectionMessage(
        window.SITE_LANGUAGE === 'fr'
            ? 'Connexion interrompue. Vos données ne seront pas envoyées avant le rétablissement du réseau.'
            : 'انقطع الاتصال. لن تُرسل البيانات حتى عودة الشبكة.'
    );
});
window.addEventListener('online', () => {
    showConnectionMessage(
        window.SITE_LANGUAGE === 'fr' ? 'Connexion rétablie.' : 'عاد الاتصال بالإنترنت.'
    );
    if (connectionMessageTimer !== null) clearTimeout(connectionMessageTimer);
    connectionMessageTimer = setTimeout(() => showConnectionMessage('', false), 4000);
});

async function parliamentApiRequest(path, options = {}) {
    if (PARLIAMENT_API_URL === '__STATIC_PAGES__') {
        throw new Error('خدمة البيانات غير مفعلة في نسخة GitHub Pages الثابتة.');
    }
    const headers = new Headers(options.headers || {});
    const token = sessionStorage.getItem('parliamentToken');
    if (token) headers.set('Authorization', `Bearer ${token}`);

    let response;
    try {
        response = await fetch(`${PARLIAMENT_API_URL}${path}`, {
            ...options,
            headers
        });
    } catch (error) {
        showConnectionMessage(
            window.SITE_LANGUAGE === 'fr'
                ? 'Serveur indisponible. Vérifiez la connexion puis réessayez.'
                : 'تعذر الاتصال بالخادم. تحقق من الشبكة ثم أعد المحاولة.'
        );
        if (error instanceof TypeError && window.SITE_LANGUAGE === 'fr') {
            throw new Error('Impossible de contacter le serveur. Vérifiez votre connexion puis réessayez.');
        }
        throw error;
    }
    if (response.ok && navigator.onLine) showConnectionMessage('', false);
    if (response.status >= 500) {
        showConnectionMessage(
            window.SITE_LANGUAGE === 'fr'
                ? 'Le serveur rencontre un problème temporaire. Réessayez plus tard.'
                : 'الخادم يواجه مشكلة مؤقتة. أعد المحاولة لاحقاً.'
        );
    }
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
        if (response.status === 401 && token) {
            sessionStorage.removeItem('isLoggedIn');
            sessionStorage.removeItem('parliamentToken');
            sessionStorage.removeItem('userRole');
            sessionStorage.removeItem('username');
            sessionStorage.removeItem('memberId');
            sessionStorage.setItem('sessionExpired', 'true');
            window.location.replace('login.html');
        }
        const message = window.SITE_LANGUAGE === 'fr' &&
            /[\u0600-\u06FF]/.test(result.message || '')
            ? `La requête a échoué (${response.status}).`
            : result.message || `تعذر تنفيذ الطلب (${response.status}).`;
        throw new Error(message);
    }
    return result;
}

function resolveMemberImage(image) {
    if (typeof image === 'string' && image.startsWith('/member-images/')) {
        return `${PARLIAMENT_API_URL}${image}`;
    }
    return image || 'img/assm.jpeg';
}

function safeMemberWebLink(value) {
    try {
        const url = new URL(value);
        return ['http:', 'https:'].includes(url.protocol) ? url.href : '#';
    } catch (error) {
        return '#';
    }
}

function escapeMemberText(value) {
    return String(value || '').replace(/[&<>"']/g, character => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    })[character]);
}

// js/settings.js

document.addEventListener('DOMContentLoaded', async function() {
    try {
        const identity = await parliamentApiRequest('/auth/me');
        if (identity.role !== 'admin') {
            alert('ليس لديك الصلاحية للوصول إلى هذه الصفحة.');
            window.location.replace('admin.html');
            return;
        }
    } catch (error) {
        window.location.replace('login.html');
        return;
    }

    // 2. جلب عناصر الواجهة
    const settingsForm = document.getElementById('settingsForm');
    const siteNameInput = document.getElementById('siteName');
    const siteLogoInput = document.getElementById('siteLogo');
    const logoPreview = document.getElementById('logoPreview');
    const messageDiv = document.getElementById('settingsMessage');

    const defaultSettings = {
        siteName: 'الجمعية الوطنية التشادية',
        logoUrl: 'img/assm.jpeg'
    };

    // 3. تحميل الإعدادات الحالية
    let currentSettings = JSON.parse(localStorage.getItem('siteSettings')) || defaultSettings;

    // 4. تعبئة النموذج بالبيانات الحالية
    siteNameInput.value = currentSettings.siteName;
    siteLogoInput.value = currentSettings.logoUrl;
    logoPreview.src = currentSettings.logoUrl;

    // تحديث الصورة المعروضة عند تغيير الرابط
    siteLogoInput.addEventListener('input', () => {
        logoPreview.src = siteLogoInput.value || defaultSettings.logoUrl;
    });

    // 5. معالجة حفظ التغييرات
    settingsForm.addEventListener('submit', function(e) {
        e.preventDefault();
        
        const newSettings = {
            siteName: siteNameInput.value,
            logoUrl: siteLogoInput.value
        };

        localStorage.setItem('siteSettings', JSON.stringify(newSettings));

        showMessage('تم حفظ الإعدادات بنجاح! سيتم تطبيقها عند إعادة تحميل الصفحات.', 'success');
    });

    function showMessage(msg, type) {
        messageDiv.textContent = msg;
        messageDiv.className = `alert alert-${type} mt-3`;
        messageDiv.classList.remove('d-none');
    }
});
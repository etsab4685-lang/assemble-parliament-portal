// يخدم النشر الديناميكي واجهات الموقع والـ API من الأصل نفسه.
// يمكن تعيين عنوان خارجي قبل تحميل هذا الملف عند وجود خادم API منفصل.
window.PARLIAMENT_API_URL = window.PARLIAMENT_API_URL || (() => {
    if (window.location.hostname.endsWith('.github.io')) {
        return '';
    }
    return window.location.origin;
})();

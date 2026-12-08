// يخدم النشر الديناميكي واجهات الموقع والـ API من الأصل نفسه.
// يمكن تعيين عنوان خارجي قبل تحميل هذا الملف عند وجود خادم API منفصل.
window.PARLIAMENT_API_URL = typeof window.PARLIAMENT_API_URL === 'undefined' ? (() => {
    if (window.location.hostname.endsWith('.github.io')) {
        return 'https://assemble-parliament-api.onrender.com';
    }
    return window.location.origin;
})() : window.PARLIAMENT_API_URL;

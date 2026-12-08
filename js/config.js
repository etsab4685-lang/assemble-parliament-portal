// يمكن استبدال عنوان الواجهة عند النشر خلف خادم وسيط.
window.PARLIAMENT_API_URL = window.PARLIAMENT_API_URL || (() => {
    const protocol = window.location.protocol === 'https:' ? 'https:' : 'http:';
    const host = window.location.hostname || 'localhost';
    return `${protocol}//${host}:5000`;
})();

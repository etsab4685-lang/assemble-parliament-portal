// js/utils.js

// دالة لاستخراج المعاملات من رابط URL
function getUrlParameter(name) {
    name = name.replace(/[\[]/, '\\[').replace(/[\]]/, '\\]');
    var regex = new RegExp('[\\?&]' + name + '=([^&#]*)');
    var results = regex.exec(location.search);
    return results === null ? '' : decodeURIComponent(results[1].replace(/\+/g, ' '));
}

// دالة لجلب البيانات من LocalStorage أو استخدام البيانات الافتراضية
function getData(key, defaultData) {
    const stored = localStorage.getItem(key);
    if (stored) {
        return JSON.parse(stored);
    }
    if (typeof defaultData !== 'undefined') {
        localStorage.setItem(key, JSON.stringify(defaultData));
        return defaultData;
    }
    return null;
}

// دالة لحفظ البيانات في LocalStorage
function saveData(key, data) {
    localStorage.setItem(key, JSON.stringify(data));
}

// دالة لتنسيق حقل CSV
function formatCSVField(data) {
    const field = data ? String(data) : '';
    return `"${field.replace(/"/g, '""')}"`;
}

// دالة لتحميل ملف CSV
function downloadCSV(csvContent, fileName) {
    const blob = new Blob(['\uFEFF' + csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    link.setAttribute("href", url);
    link.setAttribute("download", fileName);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}
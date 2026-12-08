// js/news-detail.js

document.addEventListener('DOMContentLoaded', function() {
    // الحصول على معرف الخبر من الرابط
    const newsId = parseInt(getUrlParameter('id'));

    // جلب الأخبار باستخدام الدالة المشتركة
    let allNews = getData('newsList', typeof newsData !== 'undefined' ? newsData : []);

    // البحث عن الخبر المطلوب
    const newsItem = allNews ? allNews.find(n => n.id === newsId) : null;

    if (newsItem) {
        // تعبئة البيانات في الصفحة
        document.title = `${newsItem.title} - الجمعية الوطنية`;
        
        const titleEl = document.getElementById('newsDetailTitle');
        const dateEl = document.getElementById('newsDetailDate');
        const imageEl = document.getElementById('newsDetailImage');
        const contentEl = document.getElementById('newsDetailContent');

        if (titleEl) titleEl.innerText = newsItem.title;
        if (dateEl) dateEl.innerText = newsItem.date;
        
        if (imageEl) {
            imageEl.src = newsItem.image;
            imageEl.alt = newsItem.title;
        }

        if (contentEl) {
            // تحويل فواصل الأسطر إلى فقرات HTML لسهولة القراءة
            contentEl.innerText = newsItem.content;
        }

        // --- قسم التعليقات ---
        const commentForm = document.getElementById('comment-form');
        
        loadComments(newsId);

        if (commentForm) {
            commentForm.addEventListener('submit', function(e) {
                e.preventDefault();
                const authorInput = document.getElementById('comment-author');
                const contentInput = document.getElementById('comment-content');

                saveComment(newsId, authorInput.value, contentInput.value);
                commentForm.reset(); // إعادة تعيين حقول النموذج
            });
        }

        // --- عرض الأخبار ذات الصلة ---
        const relatedNewsContainer = document.getElementById('relatedNewsContainer');
        const relatedNewsSection = document.getElementById('relatedNewsSection');

        if (relatedNewsContainer && allNews) {
            // تصفية الأخبار لاستبعاد الخبر الحالي
            const filteredNews = allNews.filter(n => n.id !== newsId);

            // خلط الأخبار المتبقية واختيار 3 عشوائياً
            // استخدام طريقة Fisher-Yates shuffle لضمان عشوائية جيدة
            for (let i = filteredNews.length - 1; i > 0; i--) {
                const j = Math.floor(Math.random() * (i + 1));
                [filteredNews[i], filteredNews[j]] = [filteredNews[j], filteredNews[i]];
            }
            const relatedNews = filteredNews.slice(0, 3); // عرض 3 أخبار ذات صلة

            if (relatedNews.length > 0) {
                relatedNews.forEach(item => {
                    const newsCard = `
                        <div class="col-md-4">
                            <div class="card h-100 shadow-sm border-0 news-card card-lift">
                                <img src="${item.image}" class="card-img-top" alt="${item.title}" loading="lazy" style="height: 200px; object-fit: cover;">
                                <div class="card-body">
                                    <h5 class="card-title fw-bold">${item.title}</h5>
                                    <p class="card-text text-muted">${item.content.substring(0, 100)}...</p>
                                    <a href="news-detail.html?id=${item.id}" class="btn btn-outline-primary btn-sm stretched-link">اقرأ المزيد</a>
                                </div>
                                <div class="card-footer bg-white border-0 text-muted small">
                                    <i class="far fa-calendar-alt me-1"></i> ${item.date}
                                </div>
                            </div>
                        </div>
                    `;
                    relatedNewsContainer.innerHTML += newsCard;
                });
            } else {
                // إخفاء قسم الأخبار ذات الصلة إذا لم تكن هناك أخبار ذات صلة
                if (relatedNewsSection) relatedNewsSection.style.display = 'none';
            }
        }
    } else {
        // إخفاء البطاقة وإظهار رسالة الخطأ
        if (document.getElementById('newsDetailCard')) document.getElementById('newsDetailCard').style.display = 'none';
        if (document.getElementById('errorMessage')) document.getElementById('errorMessage').classList.remove('d-none');
        // إخفاء قسم التعليقات أيضاً
        if (document.getElementById('comments-section')) document.getElementById('comments-section').style.display = 'none';
    }
});

function loadComments(newsId) {
    const allComments = JSON.parse(localStorage.getItem('newsComments')) || {};
    const commentsForNews = allComments[newsId] || [];
    
    const commentsListContainer = document.getElementById('comments-list');
    const commentsCountEl = document.getElementById('comments-count');

    if (commentsCountEl) commentsCountEl.innerText = commentsForNews.length;
    
    if (commentsListContainer) {
        if (commentsForNews.length === 0) {
            commentsListContainer.innerHTML = '<p class="text-muted text-center">لا توجد تعليقات بعد. كن أول من يعلق!</p>';
            return;
        }

        commentsListContainer.innerHTML = ''; // مسح التعليقات الموجودة
        commentsForNews.forEach(comment => {
            // تعقيم إدخال المستخدم لمنع هجمات XSS
            const safeAuthor = comment.author.replace(/</g, "&lt;").replace(/>/g, "&gt;");
            const safeContent = comment.content.replace(/</g, "&lt;").replace(/>/g, "&gt;");

            const commentCard = `
                <div class="d-flex mb-4 border-bottom pb-3">
                    <div class="flex-shrink-0">
                        <div class="rounded-circle bg-secondary bg-opacity-25 d-flex align-items-center justify-content-center" style="width: 50px; height: 50px;">
                            <i class="fas fa-user fa-lg text-secondary"></i>
                        </div>
                    </div>
                    <div class="ms-3 flex-grow-1">
                        <div class="d-flex justify-content-between align-items-center">
                            <h6 class="fw-bold mb-1 text-primary">${safeAuthor}</h6>
                            <small class="text-muted">${comment.date}</small>
                        </div>
                        <p class="mb-0 text-secondary">${safeContent}</p>
                    </div>
                </div>
            `;
            commentsListContainer.innerHTML += commentCard;
        });
    }
}

function saveComment(newsId, author, content) {
    const allComments = JSON.parse(localStorage.getItem('newsComments')) || {};
    if (!allComments[newsId]) {
        allComments[newsId] = [];
    }

    const newComment = {
        id: Date.now(), // استخدام الطابع الزمني كمعرف فريد
        author: author,
        content: content,
        date: new Date().toLocaleDateString(
            window.SITE_LANGUAGE === 'fr' ? 'fr-FR' : 'ar-EG',
            { year: 'numeric', month: 'long', day: 'numeric' }
        )
    };

    allComments[newsId].unshift(newComment); // إضافة التعليق الجديد في بداية القائمة
    localStorage.setItem('newsComments', JSON.stringify(allComments));

    // إعادة تحميل التعليقات لإظهار التعليق الجديد
    loadComments(newsId);
}
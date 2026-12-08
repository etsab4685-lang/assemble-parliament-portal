const searchQuery = document.getElementById('site-search-query');
const searchType = document.getElementById('site-search-type');
const searchDate = document.getElementById('site-search-date');
const searchStatus = document.getElementById('site-search-status');
const searchErrors = document.getElementById('site-search-errors');
const searchResults = document.getElementById('site-search-results');
let searchableItems = [];

function normalizeSearchText(value) {
    return String(value || '')
        .normalize('NFD')
        .replace(/[\u064B-\u065F\u0670\u0640]/g, '')
        .replace(/\p{Diacritic}/gu, '')
        .toLocaleLowerCase();
}

function mapNewsItems() {
    let news = Array.isArray(window.newsData) ? window.newsData : [];
    const storedNews = localStorage.getItem('newsList');
    if (storedNews) {
        try {
            const parsedNews = JSON.parse(storedNews);
            if (Array.isArray(parsedNews)) news = parsedNews;
        } catch (error) {
            console.error('تعذر قراءة الأخبار المحفوظة للبحث:', error);
            searchErrors.append(createSearchError('الأخبار', 'تعذر قراءة الأخبار المحفوظة.'));
        }
    }
    return news.map(item => ({
        type: 'news',
        typeLabel: 'خبر',
        linkLabel: 'عرض الخبر',
        title: item.title,
        description: item.content || '',
        date: item.date || '',
        href: `news-detail.html?id=${encodeURIComponent(item.id)}`
    }));
}

function createSearchError(source, message) {
    const item = document.createElement('p');
    item.className = 'alert alert-warning mb-2';
    item.textContent = `${source}: ${message}`;
    return item;
}

function renderSearchResults() {
    const term = normalizeSearchText(searchQuery.value.trim());
    const selectedType = searchType.value;
    const selectedDate = searchDate ? searchDate.value : '';
    const isFrench = window.SITE_LANGUAGE === 'fr';
    const matches = searchableItems.filter(item => {
        if (selectedType !== 'all' && item.type !== selectedType) return false;
        if (selectedDate && item.date && !String(item.date).startsWith(selectedDate)) return false;
        if (selectedDate && !item.date) return false;
        const content = normalizeSearchText(`${item.title} ${item.description}`);
        return !term || content.includes(term);
    });
    searchResults.replaceChildren();

    if (!matches.length) {
        searchStatus.textContent = term
            ? isFrench
                ? 'Aucun résultat ne correspond à votre recherche.'
                : 'لا توجد نتائج مطابقة لعبارة البحث.'
            : isFrench
                ? 'Saisissez un terme pour rechercher dans le contenu du site.'
                : 'اكتب عبارة للبحث في محتوى الموقع.';
        return;
    }
    searchStatus.textContent = isFrench
        ? `Nombre de résultats : ${matches.length}`
        : `عدد النتائج: ${matches.length}`;
    matches.forEach(item => {
        const column = document.createElement('div');
        column.className = 'col-md-6 col-xl-4';
        const article = document.createElement('article');
        article.className = 'card h-100 shadow-sm border-0';
        const body = document.createElement('div');
        body.className = 'card-body d-flex flex-column';
        const type = document.createElement('span');
        type.className = 'badge text-bg-primary align-self-start mb-2';
        type.textContent = item.typeLabel;
        const title = document.createElement('h2');
        title.className = 'h5 fw-bold';
        title.textContent = window.translateSiteText?.(item.title || '') || item.title || '';
        const description = document.createElement('p');
        description.className = 'text-muted';
        description.textContent =
            window.translateSiteText?.(item.description || '') || item.description || '';
        body.append(type, title, description);
        if (item.date) {
            const date = document.createElement('small');
            date.className = 'text-muted mt-auto mb-2';
            date.textContent = item.date;
            body.append(date);
        }
        const link = document.createElement('a');
        link.className = 'btn btn-outline-primary mt-auto';
        link.href = item.href;
        link.textContent = item.linkLabel;
        body.append(link);
        article.append(body);
        column.append(article);
        searchResults.append(column);
    });
}

async function loadSearchIndex() {
    searchErrors.replaceChildren();
    const sources = [
        {
            path: '/documents',
            type: 'documents',
            typeLabel: 'وثيقة',
            linkLabel: 'عرض الوثيقة',
            href: item => `${PARLIAMENT_API_URL}/documents/${encodeURIComponent(item.id)}/download`,
            description: item => ({
                session_minutes: 'محضر جلسة',
                bill: 'مشروع قانون',
                report: 'تقرير',
                other: 'وثيقة أخرى'
            })[item.type] || 'وثيقة'
        },
        {
            path: '/bills',
            type: 'bills',
            typeLabel: 'مشروع قانون',
            linkLabel: 'متابعة المشروع',
            href: item => `bills.html#bill-${encodeURIComponent(item.id)}`,
            description: item => item.description || ''
        },
        {
            path: '/sessions',
            type: 'sessions',
            typeLabel: 'جلسة',
            linkLabel: 'جدول الجلسات',
            href: () => 'sessions.html',
            description: item => `${item.description || ''} ${item.location || ''}`
        },
        {
            path: '/committee-activities',
            type: 'committees',
            typeLabel: 'لجنة',
            linkLabel: 'عرض نشاط اللجنة',
            href: () => 'committee-activities.html',
            description: item => `${item.committeeName || ''} ${item.description || ''}`,
            date: item => item.activityDate || item.date || ''
        },
        {
            path: '/members',
            type: 'members',
            typeLabel: 'عضو',
            linkLabel: 'عرض ملف العضو',
            href: item => `member-detail.html?id=${encodeURIComponent(item.id)}`,
            description: item => `${item.position || ''} ${item.district || ''} ${item.bio || ''}`,
            title: item => item.name || item.title || ''
        }
    ];
    searchableItems = mapNewsItems();
    await Promise.all(sources.map(async source => {
        try {
            const items = await parliamentApiRequest(source.path);
            if (!Array.isArray(items)) throw new Error('استجابة الخادم غير صالحة.');
            searchableItems.push(...items.map(item => ({
                type: source.type,
                typeLabel: source.typeLabel,
                title: source.title ? source.title(item) : item.title,
                description: source.description(item),
                date: (source.date ? source.date(item) : '') ||
                    item.documentDate || item.sessionAt || '',
                linkLabel: source.linkLabel,
                href: source.href(item)
            })));
        } catch (error) {
            console.error(`تعذر تحميل بيانات البحث (${source.path}):`, error);
            searchErrors.append(createSearchError(source.typeLabel, error.message));
        }
    }));
    renderSearchResults();
}

searchQuery.addEventListener('input', renderSearchResults);
searchType.addEventListener('change', renderSearchResults);
if (searchDate) searchDate.addEventListener('change', renderSearchResults);
loadSearchIndex();

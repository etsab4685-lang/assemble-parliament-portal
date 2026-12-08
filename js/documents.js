const parliamentDocumentTypeLabels = {
    session_minutes: 'محضر جلسة',
    bill: 'مشروع قانون',
    report: 'تقرير',
    other: 'وثيقة أخرى'
};

let parliamentDocuments = [];

function renderParliamentDocuments() {
    const container = document.getElementById('documents-list');
    const searchTerm = document.getElementById('document-search').value.trim().toLocaleLowerCase();
    const selectedType = document.getElementById('document-type-filter').value;
    const filteredDocuments = parliamentDocuments.filter(document => {
        const matchesSearch = document.title.toLocaleLowerCase().includes(searchTerm);
        const matchesType = selectedType === 'all' || document.type === selectedType;
        return matchesSearch && matchesType;
    });

    if (!filteredDocuments.length) {
        container.innerHTML = '<p class="col-12 text-center text-muted">لا توجد وثائق مطابقة لبحثك.</p>';
        return;
    }

    container.innerHTML = filteredDocuments.map(document => `
        <div class="col-md-6 col-lg-4">
            <article class="card shadow-sm border-0 h-100">
                <div class="card-body d-flex flex-column">
                    <span class="badge text-bg-primary align-self-start mb-3">${escapeMemberText(parliamentDocumentTypeLabels[document.type] || 'وثيقة')}</span>
                    <h2 class="h5 fw-bold">${escapeMemberText(document.title)}</h2>
                    <p class="small text-muted mt-auto mb-3">تاريخ الوثيقة: ${escapeMemberText(document.documentDate)}</p>
                    <a class="btn btn-outline-primary" href="${PARLIAMENT_API_URL}/documents/${encodeURIComponent(document.id)}/download"
                       target="_blank" rel="noopener noreferrer">
                        <i class="fas fa-file-pdf me-2" aria-hidden="true"></i>عرض أو تنزيل PDF
                    </a>
                </div>
            </article>
        </div>
    `).join('');
}

async function loadParliamentDocuments() {
    const container = document.getElementById('documents-list');
    try {
        const documents = await parliamentApiRequest('/documents');
        if (!Array.isArray(documents)) throw new Error('استجابة الخادم لمكتبة الوثائق غير صالحة.');
        parliamentDocuments = documents;
        renderParliamentDocuments();
    } catch (error) {
        console.error('تعذر تحميل مكتبة الوثائق:', error);
        container.innerHTML = `<p class="col-12 text-center text-danger">${escapeMemberText(error.message)}</p>`;
    }
}

document.getElementById('document-search').addEventListener('input', renderParliamentDocuments);
document.getElementById('document-type-filter').addEventListener('change', renderParliamentDocuments);
loadParliamentDocuments();

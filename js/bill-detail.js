const billDetailStatus = document.getElementById('bill-detail-status');
const billDetailContent = document.getElementById('bill-detail-content');
const billStageLabels = {
    submitted: ['تقديم المشروع', 'Dépôt du projet'],
    committee_review: ['دراسة اللجنة المختصة', 'Examen en commission'],
    plenary_debate: ['المناقشة في الجلسة العامة', 'Débat en séance plénière'],
    voting: ['التصويت', 'Vote'],
    approved: ['تمت المصادقة', 'Adopté'],
    rejected: ['لم تتم المصادقة', 'Rejeté'],
    withdrawn: ['سحب المشروع', 'Retiré']
};
const billDetailLanguage = () => window.SITE_LANGUAGE === 'fr' ? 'fr' : 'ar';
const billDetailText = (arabic, french) => billDetailLanguage() === 'fr' ? french : arabic;

function appendDetailText(parent, tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    parent.append(element);
    return element;
}

function formatBillDetailDate(value) {
    return new Intl.DateTimeFormat(
        billDetailLanguage() === 'fr' ? 'fr-FR' : 'ar',
        { dateStyle: 'long' }
    ).format(new Date(`${value}T00:00:00`));
}

function renderBillDetail(bill, votes) {
    const french = billDetailLanguage() === 'fr';
    document.title = `${bill.title} - ${french ? 'Assemblée nationale du Tchad' : 'الجمعية الوطنية التشادية'}`;
    document.getElementById('bill-title').textContent = bill.title;
    document.getElementById('bill-number').textContent = bill.billNumber
        ? `${french ? 'Numéro du projet :' : 'رقم المشروع:'} ${bill.billNumber}`
        : '';
    document.getElementById('bill-description').textContent = bill.description || billDetailText('لا يوجد وصف منشور لهذا المشروع.', 'Aucune description publiée pour ce projet.');
    const amendmentNotes = document.getElementById('bill-amendment-notes');
    amendmentNotes.textContent = bill.amendmentNotes
        ? `${billDetailText('ملخص التعديلات:', 'Résumé des amendements :')} ${bill.amendmentNotes}`
        : '';
    const currentDocument = document.getElementById('bill-current-document');
    if (bill.projectUrl) {
        currentDocument.href = bill.projectUrl;
        currentDocument.textContent = billDetailText('فتح نص المشروع الحالي', 'Ouvrir la version actuelle du projet');
        currentDocument.classList.remove('d-none');
    }

    const stages = document.getElementById('bill-stage-history');
    stages.replaceChildren();
    (bill.stages || []).forEach((stage) => {
        const item = document.createElement('li');
        item.className = 'mb-3';
        const title = appendDetailText(
            item,
            'strong',
            '',
            billStageLabels[stage.stage]?.[french ? 1 : 0] || stage.stage
        );
        const time = document.createElement('time');
        time.className = 'ms-2 text-muted';
        time.dateTime = stage.stageDate;
        time.textContent = formatBillDetailDate(stage.stageDate);
        item.append(title, time);
        if (stage.note) appendDetailText(item, 'p', 'mb-0 mt-1', stage.note);
        stages.append(item);
    });
    if (!stages.children.length) {
        appendDetailText(stages, 'li', 'text-muted', billDetailText('لم تسجل مراحل لهذا المشروع بعد.', 'Aucune étape n’a encore été enregistrée.'));
    }

    const versions = document.getElementById('bill-versions');
    versions.replaceChildren();
    (bill.versions || []).forEach((version) => {
        const column = document.createElement('div');
        column.className = 'col-12 col-md-6';
        const card = document.createElement('article');
        card.className = 'card h-100';
        const body = document.createElement('div');
        body.className = 'card-body';
        appendDetailText(body, 'h3', 'h6 fw-bold', version.label);
        appendDetailText(body, 'p', 'small text-muted', formatBillDetailDate(version.date));
        if (version.amendmentNotes) appendDetailText(body, 'p', '', version.amendmentNotes);
        const link = document.createElement('a');
        link.className = 'btn btn-sm btn-outline-primary';
        link.href = version.documentUrl;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = billDetailText('فتح هذه النسخة', 'Ouvrir cette version');
        body.append(link);
        card.append(body);
        column.append(card);
        versions.append(column);
    });
    if (!versions.children.length) {
        appendDetailText(versions, 'p', 'text-muted', billDetailText('لا توجد نسخ أو تعديلات منشورة بعد.', 'Aucune version ni aucun amendement publié.'));
    }

    if (bill.relatedVoteId) {
        const vote = votes.find(item => Number(item.id) === Number(bill.relatedVoteId));
        const voteSection = document.getElementById('bill-vote-section');
        const voteResult = document.getElementById('bill-vote-result');
        voteSection.classList.remove('d-none');
        if (vote) {
            appendDetailText(voteResult, 'h3', 'h5', vote.title);
            appendDetailText(voteResult, 'p', 'text-muted', `${billDetailText('تاريخ الإغلاق:', 'Date de clôture :')} ${vote.endDate}`);
            appendDetailText(
                voteResult,
                'p',
                'mb-0',
                `${billDetailText('موافق:', 'Pour :')} ${vote.results.yes} · ${billDetailText('معارض:', 'Contre :')} ${vote.results.no} · ${billDetailText('ممتنع:', 'Abstention :')} ${vote.results.abstain}`
            );
        } else {
            appendDetailText(voteResult, 'p', 'text-muted', billDetailText('رقم التصويت المرتبط غير موجود ضمن النتائج المنشورة.', 'Le vote associé ne figure pas parmi les résultats publiés.'));
        }
    }
}

async function loadBillDetail() {
    const billId = new URLSearchParams(window.location.search).get('id');
    if (!/^[1-9]\d*$/.test(billId || '')) {
        billDetailStatus.textContent = billDetailText('رقم مشروع القانون غير صالح.', 'Identifiant de projet de loi invalide.');
        return;
    }
    try {
        const [bills, votes] = await Promise.all([
            parliamentApiRequest('/bills'),
            parliamentApiRequest('/votes/results')
        ]);
        if (!Array.isArray(bills) || !Array.isArray(votes)) {
            throw new Error(billDetailText('استجابة الخادم غير صالحة.', 'La réponse du serveur est invalide.'));
        }
        const bill = bills.find(item => Number(item.id) === Number(billId));
        if (!bill) {
            billDetailStatus.textContent = billDetailText('مشروع القانون غير موجود.', 'Projet de loi introuvable.');
            return;
        }
        renderBillDetail(bill, votes);
        billDetailStatus.classList.add('d-none');
        billDetailContent.classList.remove('d-none');
    } catch (error) {
        billDetailStatus.className = 'alert alert-warning';
        billDetailStatus.textContent = error.message;
    }
}

loadBillDetail();

const billStageLabels = {
    submitted: 'تقديم المشروع',
    committee_review: 'دراسة اللجنة المختصة',
    plenary_debate: 'المناقشة في الجلسة العامة',
    voting: 'التصويت',
    approved: 'تمت المصادقة',
    rejected: 'لم تتم المصادقة',
    withdrawn: 'سحب المشروع'
};

function formatBillDate(value) {
    const date = new Date(`${value}T00:00:00`);
    const locale = window.SITE_LANGUAGE === 'fr' ? 'fr-FR' : 'ar';
    return new Intl.DateTimeFormat(locale, {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
    }).format(date);
}

function renderBillProjects(bills) {
    const container = document.getElementById('bill-projects');
    container.replaceChildren();

    if (!bills.length) {
        const empty = document.createElement('p');
        empty.className = 'col-12 text-center text-muted';
        empty.textContent = 'لا توجد مشاريع قوانين منشورة للمتابعة حاليًا.';
        container.append(empty);
        return;
    }

    bills.forEach((bill) => {
        const column = document.createElement('div');
        column.className = 'col-12';
        column.id = `bill-${bill.id}`;

        const card = document.createElement('article');
        card.className = 'card bill-project-card border-0 shadow-sm';

        const body = document.createElement('div');
        body.className = 'card-body p-4';

        const header = document.createElement('div');
        header.className = 'd-flex flex-wrap justify-content-between align-items-start gap-3 mb-3';

        const headingGroup = document.createElement('div');
        const title = document.createElement('h2');
        title.className = 'h4 fw-bold text-primary mb-2';
        title.textContent = bill.title;
        headingGroup.append(title);
        if (bill.billNumber) {
            const number = document.createElement('p');
            number.className = 'text-muted mb-0';
            number.textContent = window.SITE_LANGUAGE === 'fr'
                ? `Numéro du projet : ${bill.billNumber}`
                : `رقم المشروع: ${bill.billNumber}`;
            headingGroup.append(number);
        }

        const currentStage = document.createElement('span');
        currentStage.className = `badge bill-stage-badge bill-stage-${bill.currentStage}`;
        currentStage.textContent = billStageLabels[bill.currentStage] || 'مرحلة غير محددة';
        header.append(headingGroup, currentStage);
        body.append(header);

        if (bill.description) {
            const description = document.createElement('p');
            description.className = 'text-muted mb-4';
            description.textContent = bill.description;
            body.append(description);
        }

        const historyHeading = document.createElement('h3');
        historyHeading.className = 'h6 fw-bold mb-3';
        historyHeading.textContent = 'سجل المراحل';
        body.append(historyHeading);

        if (bill.stages?.length) {
            const history = document.createElement('ol');
            history.className = 'bill-stage-history';
            bill.stages.forEach((stage) => {
                const item = document.createElement('li');
                const stageTitle = document.createElement('strong');
                stageTitle.textContent = billStageLabels[stage.stage] || 'مرحلة غير محددة';
                const stageDate = document.createElement('time');
                stageDate.dateTime = stage.stageDate;
                stageDate.textContent = formatBillDate(stage.stageDate);
                item.append(stageTitle, stageDate);
                if (stage.note) {
                    const note = document.createElement('p');
                    note.textContent = stage.note;
                    item.append(note);
                }
                history.append(item);
            });
            body.append(history);
        } else {
            const noHistory = document.createElement('p');
            noHistory.className = 'text-muted mb-0';
            noHistory.textContent = 'لم يتم تسجيل مراحل لهذا المشروع بعد.';
            body.append(noHistory);
        }

        const detailLink = document.createElement('a');
        detailLink.className = 'btn btn-outline-primary btn-sm mt-4';
        detailLink.href = `bill-detail.html?id=${encodeURIComponent(bill.id)}`;
        detailLink.textContent = window.SITE_LANGUAGE === 'fr'
            ? 'Voir le dossier détaillé'
            : 'عرض الملف التفصيلي والنسخ';
        body.append(detailLink);

        card.append(body);
        column.append(card);
        container.append(column);
    });
}

async function loadBillProjects() {
    const container = document.getElementById('bill-projects');
    try {
        const response = await fetch(`${PARLIAMENT_API_URL}/bills`);
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.message || `تعذر تحميل مشاريع القوانين (${response.status}).`);
        }
        if (!Array.isArray(result)) {
            throw new Error('استجابة الخادم لمشاريع القوانين غير صالحة.');
        }
        renderBillProjects(result);
    } catch (error) {
        console.error('تعذر تحميل مشاريع القوانين:', error);
        const message = document.createElement('p');
        message.className = 'col-12 alert alert-warning text-center';
        message.textContent = error instanceof TypeError
            ? window.SITE_LANGUAGE === 'fr'
                ? 'Impossible de contacter le serveur pour charger les projets de loi. Veuillez réessayer plus tard.'
                : 'تعذر الاتصال بالخادم لتحميل مشاريع القوانين. يرجى المحاولة لاحقًا.'
            : error.message || 'تعذر تحميل مشاريع القوانين. يرجى المحاولة لاحقًا.';
        container.replaceChildren(message);
    }
}

document.addEventListener('DOMContentLoaded', loadBillProjects);

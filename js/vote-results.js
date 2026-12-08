function formatVoteResultDate(value) {
    const locale = window.SITE_LANGUAGE === 'fr' ? 'fr-FR' : 'ar';
    return new Intl.DateTimeFormat(locale, {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
    }).format(new Date(`${value}T00:00:00`));
}

function renderFinalVoteResults(votes) {
    const container = document.getElementById('final-vote-results');
    container.replaceChildren();

    if (!votes.length) {
        const empty = document.createElement('p');
        empty.className = 'col-12 text-center text-white-50';
        empty.textContent = 'لا توجد نتائج نهائية منشورة حاليًا.';
        container.append(empty);
        return;
    }

    votes.forEach((vote) => {
        const column = document.createElement('div');
        column.className = 'col-12';

        const card = document.createElement('article');
        card.className = 'card final-vote-card h-100';

        const body = document.createElement('div');
        body.className = 'card-body p-4';

        const header = document.createElement('div');
        header.className = 'd-flex flex-wrap justify-content-between align-items-start gap-3 mb-3';
        const titles = document.createElement('div');
        const projectTitle = document.createElement('h3');
        projectTitle.className = 'h5 fw-bold text-primary mb-1';
        projectTitle.textContent = vote.projectTitle;
        const voteTitle = document.createElement('h4');
        voteTitle.className = 'h6 mb-0';
        voteTitle.textContent = vote.title;
        titles.append(projectTitle, voteTitle);
        header.append(titles);
        if (vote.projectNumber) {
            const number = document.createElement('span');
            number.className = 'badge bg-secondary';
            number.textContent = window.SITE_LANGUAGE === 'fr'
                ? `Numéro du projet : ${vote.projectNumber}`
                : `رقم المشروع: ${vote.projectNumber}`;
            header.append(number);
        }
        body.append(header);

        const dates = document.createElement('p');
        dates.className = 'small text-muted';
        dates.textContent = window.SITE_LANGUAGE === 'fr'
            ? `Période du vote : ${formatVoteResultDate(vote.startDate)} - ${formatVoteResultDate(vote.endDate)}`
            : `فترة التصويت: ${formatVoteResultDate(vote.startDate)} - ${formatVoteResultDate(vote.endDate)}`;
        body.append(dates);

        if (vote.description) {
            const description = document.createElement('p');
            description.className = 'text-muted';
            description.textContent = vote.description;
            body.append(description);
        }

        const total = vote.totalVotes;
        const outcomes = [
            { key: 'yes', label: 'موافق', color: 'success' },
            { key: 'no', label: 'معارض', color: 'danger' },
            { key: 'abstain', label: 'ممتنع', color: 'secondary' }
        ];
        outcomes.forEach((outcome) => {
            const count = vote.results[outcome.key];
            const percentage = total ? Math.round((count / total) * 100) : 0;
            const row = document.createElement('div');
            row.className = 'mb-3';
            const label = document.createElement('div');
            label.className = 'd-flex justify-content-between small mb-1';
            const name = document.createElement('span');
            name.textContent = outcome.label;
            const result = document.createElement('span');
            result.textContent = `${count} (${percentage}%)`;
            label.append(name, result);
            const progress = document.createElement('div');
            progress.className = 'progress';
            progress.setAttribute('role', 'progressbar');
            progress.setAttribute('aria-label', outcome.label);
            progress.setAttribute('aria-valuenow', String(percentage));
            progress.setAttribute('aria-valuemin', '0');
            progress.setAttribute('aria-valuemax', '100');
            const bar = document.createElement('div');
            bar.className = `progress-bar bg-${outcome.color}`;
            bar.style.width = `${percentage}%`;
            progress.append(bar);
            row.append(label, progress);
            body.append(row);
        });

        const totalText = document.createElement('p');
        totalText.className = 'border-top pt-3 mb-0 fw-bold';
        totalText.textContent = window.SITE_LANGUAGE === 'fr'
            ? `Total des voix : ${total}`
            : `إجمالي الأصوات: ${total}`;
        body.append(totalText);

        card.append(body);
        column.append(card);
        container.append(column);
    });
}

async function loadFinalVoteResults() {
    const container = document.getElementById('final-vote-results');
    try {
        const response = await fetch(`${PARLIAMENT_API_URL}/votes/results`);
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.message || `تعذر تحميل النتائج النهائية (${response.status}).`);
        }
        if (!Array.isArray(result)) {
            throw new Error('استجابة الخادم لنتائج التصويت غير صالحة.');
        }
        renderFinalVoteResults(result);
    } catch (error) {
        console.error('تعذر تحميل النتائج النهائية للتصويت:', error);
        const message = document.createElement('p');
        message.className = 'col-12 alert alert-warning text-center';
        message.textContent = error instanceof TypeError
            ? window.SITE_LANGUAGE === 'fr'
                ? 'Impossible de contacter le serveur pour charger les résultats définitifs.'
                : 'تعذر الاتصال بالخادم لتحميل النتائج النهائية.'
            : error.message || 'تعذر تحميل النتائج النهائية للتصويت.';
        container.replaceChildren(message);
    }
}

document.addEventListener('DOMContentLoaded', loadFinalVoteResults);

const pollsContainer = document.getElementById('polls-list');
const pollsStatus = document.getElementById('polls-status');
const pollBrowserTokenKey = 'publicPollBrowserToken';
let pollVoterToken = localStorage.getItem(pollBrowserTokenKey);

function createPollVoterToken() {
    if (pollVoterToken && /^[A-Za-z0-9_-]{32,100}$/.test(pollVoterToken)) return pollVoterToken;
    if (!window.crypto?.getRandomValues) return null;
    const bytes = new Uint8Array(32);
    window.crypto.getRandomValues(bytes);
    pollVoterToken = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
    localStorage.setItem(pollBrowserTokenKey, pollVoterToken);
    return pollVoterToken;
}

function pollText(arabic, french) {
    return window.SITE_LANGUAGE === 'fr' ? french : arabic;
}

function renderPollResults(poll, cardBody) {
    const results = poll.results;
    if (!results) return;
    const total = results.total || 0;
    const list = document.createElement('ul');
    list.className = 'list-unstyled mb-0';
    poll.options.forEach((option, index) => {
        const count = results.counts[index] || 0;
        const percent = total ? Math.round(count * 100 / total) : 0;
        const item = document.createElement('li');
        item.className = 'mb-3';
        const label = document.createElement('div');
        label.className = 'd-flex justify-content-between gap-2';
        const name = document.createElement('span');
        name.textContent = option;
        const countText = document.createElement('span');
        countText.textContent = `${count} (${percent} %)`;
        label.append(name, countText);
        const progress = document.createElement('div');
        progress.className = 'progress';
        progress.setAttribute('role', 'progressbar');
        progress.setAttribute('aria-valuenow', String(percent));
        progress.setAttribute('aria-valuemin', '0');
        progress.setAttribute('aria-valuemax', '100');
        const bar = document.createElement('div');
        bar.className = 'progress-bar';
        bar.style.width = `${percent}%`;
        progress.append(bar);
        item.append(label, progress);
        list.append(item);
    });
    const totalLabel = document.createElement('p');
    totalLabel.className = 'small text-muted mb-2';
    totalLabel.textContent = pollText(`إجمالي المشاركات: ${total}`, `Total des réponses : ${total}`);
    cardBody.append(totalLabel, list);
}

function renderPublicPoll(poll) {
    const column = document.createElement('div');
    column.className = 'col-lg-6';
    const card = document.createElement('article');
    card.className = 'card border-0 shadow-sm h-100';
    const body = document.createElement('div');
    body.className = 'card-body p-4';
    const state = document.createElement('span');
    state.className = `badge ${poll.status === 'open' ? 'text-bg-success' : 'text-bg-secondary'} mb-3`;
    state.textContent = poll.status === 'open'
        ? pollText('مفتوح للاستشارة', 'Consultation ouverte')
        : pollText('انتهى الاستطلاع', 'Consultation clôturée');
    const question = document.createElement('h2');
    question.className = 'h5 fw-bold';
    question.textContent = poll.question;
    body.append(state, question);
    if (poll.billTitle) {
        const bill = document.createElement('p');
        bill.className = 'text-muted';
        bill.textContent = pollText(`مشروع القانون: ${poll.billTitle}`, `Projet de loi : ${poll.billTitle}`);
        body.append(bill);
    }

    if (poll.status === 'open') {
        const form = document.createElement('form');
        form.className = 'mt-3';
        const voted = poll.hasVoted;
        poll.options.forEach((option, index) => {
            const wrapper = document.createElement('div');
            wrapper.className = 'form-check mb-2';
            const input = document.createElement('input');
            input.className = 'form-check-input';
            input.type = 'radio';
            input.name = `poll-option-${poll.id}`;
            input.id = `poll-${poll.id}-option-${index}`;
            input.value = String(index);
            input.required = true;
            input.disabled = voted;
            const label = document.createElement('label');
            label.className = 'form-check-label';
            label.htmlFor = input.id;
            label.textContent = option;
            wrapper.append(input, label);
            form.append(wrapper);
        });
        const submit = document.createElement('button');
        submit.className = 'btn btn-primary mt-2';
        submit.type = 'submit';
        submit.disabled = voted || !createPollVoterToken();
        submit.textContent = voted
            ? pollText('تم تسجيل صوتك من هذا المتصفح', 'Votre réponse est enregistrée sur ce navigateur')
            : pollText('إرسال الرأي', 'Envoyer mon avis');
        form.append(submit);
        const feedback = document.createElement('div');
        feedback.className = 'mt-3';
        feedback.setAttribute('aria-live', 'polite');
        form.addEventListener('submit', async event => {
            event.preventDefault();
            const selected = form.querySelector('input[type="radio"]:checked');
            if (!selected) return;
            submit.disabled = true;
            feedback.textContent = '';
            try {
                await parliamentApiRequest(`/polls/${poll.id}/votes`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        optionIndex: Number(selected.value),
                        voterToken: createPollVoterToken()
                    })
                });
                poll.hasVoted = true;
                feedback.className = 'alert alert-success mt-3';
                feedback.textContent = pollText('تم تسجيل رأيك. ستظهر النتائج بعد إغلاق الاستطلاع.', 'Votre avis a été enregistré. Les résultats seront publiés à la clôture du sondage.');
                renderPolls([poll], false);
            } catch (error) {
                feedback.className = 'alert alert-danger mt-3';
                feedback.textContent = error.message;
                submit.disabled = false;
            }
        });
        body.append(form, feedback);
    } else {
        renderPollResults(poll, body);
    }
    card.append(body);
    column.append(card);
    return column;
}

function renderPolls(polls, clear = true) {
    if (clear) pollsContainer.replaceChildren();
    polls.forEach(poll => {
        const existing = document.getElementById(`poll-card-${poll.id}`);
        const rendered = renderPublicPoll(poll);
        rendered.id = `poll-card-${poll.id}`;
        if (existing) existing.replaceWith(rendered);
        else pollsContainer.append(rendered);
    });
}

async function loadPublicPolls() {
    pollsStatus.textContent = pollText('جارٍ تحميل الاستطلاعات...', 'Chargement des consultations…');
    try {
        const headers = {};
        const token = createPollVoterToken();
        if (token) headers['X-Poll-Voter-Token'] = token;
        const polls = await parliamentApiRequest('/polls', { headers });
        if (!Array.isArray(polls)) throw new Error('استجابة الخادم للاستطلاعات غير صالحة.');
        renderPolls(polls);
        pollsStatus.textContent = polls.length
            ? pollText(`عدد الاستطلاعات المنشورة: ${polls.length}`, `Consultations publiées : ${polls.length}`)
            : pollText('لا توجد استطلاعات منشورة حالياً.', 'Aucune consultation n’est publiée pour le moment.');
    } catch (error) {
        pollsStatus.className = 'alert alert-warning';
        pollsStatus.textContent = error.message;
    }
}

loadPublicPolls();

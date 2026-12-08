const citizenProposalStatusLabels = {
    received: 'تم الاستلام',
    under_review: 'قيد الدراسة',
    accepted: 'مقبول',
    rejected: 'غير مقبول',
    implemented: 'تم التنفيذ'
};

const citizenProposalSubmitForm = document.getElementById('proposal-submit-form');
const citizenProposalTrackForm = document.getElementById('proposal-track-form');
const citizenProposalSubmitFeedback = document.getElementById('proposal-submit-feedback');
const citizenProposalTrackResult = document.getElementById('proposal-track-result');
const citizenProposalDraftKey = 'citizenProposalDraft';
const citizenProposalDraftNotice = document.getElementById('proposal-draft-notice');
const proposalDraftFields = [
    'proposal-title',
    'proposal-description',
    'proposal-name',
    'proposal-contact'
];

function showProposalDraftNotice(message, type = 'muted') {
    citizenProposalDraftNotice.textContent = message;
    citizenProposalDraftNotice.className = `small text-${type}`;
}

function saveProposalDraft() {
    const values = Object.fromEntries(
        proposalDraftFields.map(id => [id, document.getElementById(id).value])
    );
    values.whatsappConsent = document.getElementById('proposal-whatsapp-consent').checked;
    values.savedAt = new Date().toISOString();
    try {
        localStorage.setItem(citizenProposalDraftKey, JSON.stringify(values));
        showProposalDraftNotice('حُفظت المسودة على هذا الجهاز فقط. لن تُرسل تلقائياً.', 'success');
    } catch (error) {
        showProposalDraftNotice('تعذر حفظ المسودة في المتصفح. انسخ نص المقترح للاحتفاظ به.', 'danger');
    }
}

function restoreProposalDraft() {
    try {
        const draft = JSON.parse(localStorage.getItem(citizenProposalDraftKey) || 'null');
        if (!draft || typeof draft !== 'object') {
            showProposalDraftNotice('لا توجد مسودة محفوظة على هذا الجهاز.', 'muted');
            return;
        }
        for (const id of proposalDraftFields) {
            document.getElementById(id).value = typeof draft[id] === 'string' ? draft[id] : '';
        }
        document.getElementById('proposal-whatsapp-consent').checked = draft.whatsappConsent === true;
        showProposalDraftNotice('تمت استعادة المسودة. راجعها قبل الإرسال.', 'success');
    } catch (error) {
        showProposalDraftNotice('تعذر قراءة المسودة المحفوظة؛ يمكنك حذفها والمحاولة مجدداً.', 'danger');
    }
}

document.getElementById('save-proposal-draft').addEventListener('click', saveProposalDraft);
document.getElementById('restore-proposal-draft').addEventListener('click', restoreProposalDraft);
document.getElementById('clear-proposal-draft').addEventListener('click', () => {
    if (!window.confirm('سيتم حذف المسودة المحفوظة من هذا الجهاز. هل تريد المتابعة؟')) return;
    localStorage.removeItem(citizenProposalDraftKey);
    citizenProposalSubmitForm.reset();
    showProposalDraftNotice('حُذفت المسودة من هذا الجهاز.', 'success');
});

for (const id of proposalDraftFields) {
    document.getElementById(id).addEventListener('input', () => {
        if (localStorage.getItem(citizenProposalDraftKey)) saveProposalDraft();
    });
}

function citizenProposalDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime())
        ? ''
        : new Intl.DateTimeFormat(window.SITE_LANGUAGE === 'fr' ? 'fr-FR' : 'ar', {
            dateStyle: 'medium',
            timeStyle: 'short'
        }).format(date);
}

function renderCitizenProposal(proposal, trackingCode) {
    const updates = Array.isArray(proposal.updates) ? proposal.updates : [];
    citizenProposalTrackResult.innerHTML = `
        <article class="border rounded p-3">
            <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
                <h3 class="h5 fw-bold mb-0">${escapeMemberText(proposal.title)}</h3>
                <span class="badge text-bg-primary">${escapeMemberText(citizenProposalStatusLabels[proposal.status] || 'غير محددة')}</span>
            </div>
            <p class="mb-2">${escapeMemberText(proposal.description)}</p>
            <p class="small text-muted mb-3">تاريخ الإرسال: ${escapeMemberText(citizenProposalDate(proposal.createdAt))}</p>
            <h4 class="h6 fw-bold">سجل التحديثات</h4>
            <ol class="mb-0 ps-3">
                ${updates.length ? updates.map(update => `
                    <li class="mb-2">
                        <strong>${escapeMemberText(citizenProposalStatusLabels[update.status] || 'تحديث')}</strong>
                        ${update.note ? `<div>${escapeMemberText(update.note)}</div>` : ''}
                        <small class="text-muted">${escapeMemberText(citizenProposalDate(update.createdAt))}</small>
                    </li>
                `).join('') : '<li class="text-muted">لا توجد تحديثات بعد.</li>'}
            </ol>
            ${proposal.whatsappNotifications ? `
                <button class="btn btn-sm btn-outline-secondary mt-3" type="button" id="cancel-proposal-whatsapp">
                    إيقاف تنبيهات واتساب لهذا المقترح
                </button>
            ` : ''}
        </article>
    `;
    document.getElementById('cancel-proposal-whatsapp')?.addEventListener('click', async (event) => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
            await parliamentApiRequest(
                `/citizen-proposals/${encodeURIComponent(trackingCode)}/notifications`,
                { method: 'DELETE' }
            );
            await loadCitizenProposal(trackingCode);
        } catch (error) {
            button.disabled = false;
            citizenProposalTrackResult.insertAdjacentHTML(
                'beforeend',
                `<div class="alert alert-danger mt-2" role="alert">${escapeMemberText(error.message)}</div>`
            );
        }
    });
}

citizenProposalSubmitForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const submitButton = document.getElementById('proposal-submit-button');
    submitButton.disabled = true;
    citizenProposalSubmitFeedback.innerHTML = '';
    const payload = Object.fromEntries(new FormData(citizenProposalSubmitForm).entries());
    payload.whatsappConsent = document.getElementById('proposal-whatsapp-consent').checked;
    payload.language = window.SITE_LANGUAGE || 'ar';
    try {
        const result = await parliamentApiRequest('/citizen-proposals', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (typeof result.trackingCode !== 'string') {
            throw new Error('استجابة الخادم لا تتضمن رقم متابعة صالحاً.');
        }
        citizenProposalSubmitFeedback.innerHTML = `
            <div class="alert alert-success" role="status">
                تم إرسال مقترحك بنجاح. احتفظ برقم المتابعة التالي، فلن نتمكن من استعادته لاحقاً:
                <div class="d-flex flex-wrap align-items-center gap-2 mt-2">
                    <code class="proposal-tracking-code user-select-all">${escapeMemberText(result.trackingCode)}</code>
                    <button class="btn btn-sm btn-outline-success" type="button" id="copy-proposal-code">نسخ الرقم</button>
                </div>
            </div>
        `;
        document.getElementById('proposal-tracking-code').value = result.trackingCode;
        document.getElementById('copy-proposal-code').addEventListener('click', async () => {
            try {
                await navigator.clipboard.writeText(result.trackingCode);
            } catch (error) {
                alert('تعذر نسخ الرقم تلقائياً. حدده وانسخه يدوياً.');
            }
        });
        citizenProposalSubmitForm.reset();
        localStorage.removeItem(citizenProposalDraftKey);
        showProposalDraftNotice('أُرسل المقترح وحُذفت المسودة المحفوظة.', 'success');
        await loadCitizenProposal(result.trackingCode);
    } catch (error) {
        citizenProposalSubmitFeedback.innerHTML = `<div class="alert alert-danger" role="alert">${escapeMemberText(error.message)}</div>`;
    } finally {
        submitButton.disabled = false;
    }
});

async function loadCitizenProposal(trackingCode) {
    citizenProposalTrackResult.innerHTML = '<p class="text-muted">جارٍ تحميل حالة المقترح...</p>';
    try {
        const proposal = await parliamentApiRequest(`/citizen-proposals/${encodeURIComponent(trackingCode)}`);
        renderCitizenProposal(proposal, trackingCode);
    } catch (error) {
        citizenProposalTrackResult.innerHTML = `<div class="alert alert-danger" role="alert">${escapeMemberText(error.message)}</div>`;
    }
}

citizenProposalTrackForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const trackingCode = document.getElementById('proposal-tracking-code').value.trim();
    if (trackingCode) await loadCitizenProposal(trackingCode);
});

const whatsappSubscriptionForm = document.getElementById('whatsapp-subscription-form');
const whatsappSubscriptionFeedback = document.getElementById('whatsapp-subscription-feedback');
const whatsappSubscriptionCancel = document.getElementById('whatsapp-subscription-cancel');
const whatsappSubscriptionTokenKey = 'whatsappNotificationUnsubscribeToken';
const committeePreferencesFieldset = document.getElementById('whatsapp-committee-preferences');
const committeeOptions = document.getElementById('whatsapp-committee-options');

if (committeeOptions && Array.isArray(window.committeesData)) {
    window.committeesData.forEach((committee, index) => {
        const label = document.createElement('label');
        label.className = 'form-check form-check-inline';
        const input = document.createElement('input');
        input.className = 'form-check-input';
        input.type = 'checkbox';
        input.name = 'committeePreference';
        input.value = committee.name;
        input.id = `whatsapp-committee-${index}`;
        const text = document.createElement('span');
        text.className = 'form-check-label';
        text.textContent = committee.name;
        label.append(input, text);
        committeeOptions.append(label);
    });
}

document.getElementById('whatsapp-alert-committees').addEventListener('change', (event) => {
    committeePreferencesFieldset.hidden = !event.target.checked;
});

if (localStorage.getItem(whatsappSubscriptionTokenKey)) {
    whatsappSubscriptionCancel.hidden = false;
}

whatsappSubscriptionForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const submitButton = document.getElementById('whatsapp-subscription-submit');
    const payload = {
        phone: document.getElementById('whatsapp-subscription-phone').value.trim(),
        sessions: document.getElementById('whatsapp-alert-sessions').checked,
        documents: document.getElementById('whatsapp-alert-documents').checked,
        bills: document.getElementById('whatsapp-alert-bills').checked,
        committees: document.getElementById('whatsapp-alert-committees').checked,
        committeePreferences: Array.from(
            document.querySelectorAll('input[name="committeePreference"]:checked'),
            input => input.value
        ),
        consent: document.getElementById('whatsapp-subscription-consent').checked,
        language: window.SITE_LANGUAGE || 'ar'
    };
    submitButton.disabled = true;
    whatsappSubscriptionFeedback.innerHTML = '';
    try {
        const result = await parliamentApiRequest('/notification-subscriptions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (typeof result.unsubscribeToken !== 'string') {
            throw new Error('استجابة الخادم لا تتضمن رمز إلغاء صالحاً.');
        }
        localStorage.setItem(whatsappSubscriptionTokenKey, result.unsubscribeToken);
        whatsappSubscriptionCancel.hidden = false;
        whatsappSubscriptionFeedback.innerHTML =
            '<div class="alert alert-success" role="status">تم حفظ اشتراكك. تُرسل التنبيهات عند تفعيل تكامل واتساب على الخادم.</div>';
    } catch (error) {
        whatsappSubscriptionFeedback.innerHTML =
            `<div class="alert alert-danger" role="alert">${escapeMemberText(error.message)}</div>`;
    } finally {
        submitButton.disabled = false;
    }
});

whatsappSubscriptionCancel.addEventListener('click', async () => {
    const unsubscribeToken = localStorage.getItem(whatsappSubscriptionTokenKey);
    if (!unsubscribeToken) return;
    whatsappSubscriptionCancel.disabled = true;
    try {
        await parliamentApiRequest('/notification-subscriptions', {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ unsubscribeToken })
        });
        localStorage.removeItem(whatsappSubscriptionTokenKey);
        whatsappSubscriptionCancel.hidden = true;
        whatsappSubscriptionFeedback.innerHTML =
            '<div class="alert alert-success" role="status">تم إلغاء اشتراكك.</div>';
    } catch (error) {
        whatsappSubscriptionFeedback.innerHTML =
            `<div class="alert alert-danger" role="alert">${escapeMemberText(error.message)}</div>`;
    } finally {
        whatsappSubscriptionCancel.disabled = false;
    }
});

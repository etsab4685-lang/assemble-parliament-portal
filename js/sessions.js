const SESSION_REMINDER_WINDOW_MS = 24 * 60 * 60 * 1000;

function formatSessionDate(value) {
    const date = new Date(value);
    const locale = window.SITE_LANGUAGE === 'fr' ? 'fr-FR' : 'ar';
    return new Intl.DateTimeFormat(locale, {
        dateStyle: 'full',
        timeStyle: 'short'
    }).format(date);
}

function renderSessionReminders(sessions) {
    const container = document.getElementById('session-reminders');
    const now = Date.now();
    const upcoming = sessions.filter((session) => {
        const time = new Date(session.sessionAt).getTime();
        return time >= now && time - now <= SESSION_REMINDER_WINDOW_MS;
    });
    container.replaceChildren();
    if (!upcoming.length) return;

    const alert = document.createElement('div');
    alert.className = 'alert alert-warning session-reminder';
    const heading = document.createElement('h2');
    heading.className = 'h5 fw-bold';
    heading.textContent = window.SITE_LANGUAGE === 'fr'
        ? `Rappel : ${upcoming.length} séance${upcoming.length === 1 ? '' : 's'} dans les prochaines 24 heures`
        : upcoming.length === 1
            ? 'تذكير: توجد جلسة خلال الـ24 ساعة القادمة'
            : `تذكير: توجد ${upcoming.length} جلسات خلال الـ24 ساعة القادمة`;
    const list = document.createElement('ul');
    list.className = 'mb-0';
    upcoming.forEach((session) => {
        const item = document.createElement('li');
        item.textContent = `${session.title} — ${formatSessionDate(session.sessionAt)}`;
        list.append(item);
    });
    alert.append(heading, list);
    container.append(alert);
}

function renderSessions(sessions) {
    const container = document.getElementById('sessions-list');
    container.replaceChildren();
    renderSessionReminders(sessions);

    if (!sessions.length) {
        const empty = document.createElement('p');
        empty.className = 'col-12 text-center text-muted';
        empty.textContent = 'لا توجد جلسات مجدولة حاليًا.';
        container.append(empty);
        return;
    }

    const now = Date.now();
    sessions.forEach((session) => {
        const column = document.createElement('div');
        column.className = 'col-12 col-lg-6';

        const card = document.createElement('article');
        const isPast = new Date(session.sessionAt).getTime() < now;
        card.className = `card session-card h-100 border-0 shadow-sm${isPast ? ' session-card-past' : ''}`;

        const body = document.createElement('div');
        body.className = 'card-body p-4';

        const heading = document.createElement('div');
        heading.className = 'd-flex justify-content-between align-items-start gap-3 mb-3';
        const title = document.createElement('h2');
        title.className = 'h5 fw-bold text-primary mb-0';
        title.textContent = session.title;
        heading.append(title);
        if (isPast) {
            const badge = document.createElement('span');
            badge.className = 'badge bg-secondary';
            badge.textContent = 'انتهت';
            heading.append(badge);
        }

        const time = document.createElement('p');
        time.className = 'session-date fw-bold mb-2';
        const icon = document.createElement('i');
        icon.className = 'fas fa-calendar-days me-2';
        icon.setAttribute('aria-hidden', 'true');
        const timeElement = document.createElement('time');
        timeElement.dateTime = session.sessionAt;
        timeElement.textContent = formatSessionDate(session.sessionAt);
        time.append(icon, timeElement);
        body.append(heading, time);

        if (session.location) {
            const location = document.createElement('p');
            location.className = 'text-muted mb-2';
            const locationIcon = document.createElement('i');
            locationIcon.className = 'fas fa-location-dot me-2';
            locationIcon.setAttribute('aria-hidden', 'true');
            location.append(locationIcon, document.createTextNode(session.location));
            body.append(location);
        }
        if (session.description) {
            const description = document.createElement('p');
            description.className = 'text-muted mb-0';
            description.textContent = session.description;
            body.append(description);
        }
        if (isPast && session.summary) {
            const summary = document.createElement('p');
            summary.className = 'alert alert-light border mt-3 mb-0';
            const summaryHeading = document.createElement('strong');
            summaryHeading.textContent = window.SITE_LANGUAGE === 'fr'
                ? 'Résumé de la séance : '
                : 'ملخص الجلسة: ';
            summary.append(summaryHeading, document.createTextNode(session.summary));
            body.append(summary);
        }
        if ((!isPast && session.streamUrl) || session.recordingUrl) {
            const mediaLinks = document.createElement('div');
            mediaLinks.className = 'd-flex flex-wrap gap-2 mt-3';
            if (!isPast && session.streamUrl) {
                const streamLink = document.createElement('a');
                streamLink.className = 'btn btn-danger';
                streamLink.href = session.streamUrl;
                streamLink.target = '_blank';
                streamLink.rel = 'noopener noreferrer';
                streamLink.textContent = window.SITE_LANGUAGE === 'fr'
                    ? 'Regarder le direct'
                    : 'مشاهدة البث المباشر';
                mediaLinks.append(streamLink);
            }
            if (session.recordingUrl) {
                const recordingLink = document.createElement('a');
                recordingLink.className = 'btn btn-outline-primary';
                recordingLink.href = session.recordingUrl;
                recordingLink.target = '_blank';
                recordingLink.rel = 'noopener noreferrer';
                recordingLink.textContent = window.SITE_LANGUAGE === 'fr'
                    ? 'Voir l’enregistrement'
                    : 'مشاهدة التسجيل';
                mediaLinks.append(recordingLink);
            }
            body.append(mediaLinks);
        }
        if (isPast && session.minutesUrl) {
            const minutesLink = document.createElement('a');
            minutesLink.className = 'btn btn-outline-secondary mt-2';
            minutesLink.href = session.minutesUrl;
            minutesLink.target = '_blank';
            minutesLink.rel = 'noopener noreferrer';
            minutesLink.textContent = window.SITE_LANGUAGE === 'fr'
                ? 'Consulter le procès-verbal'
                : 'قراءة محضر الجلسة';
            body.append(minutesLink);
        }

        card.append(body);
        column.append(card);
        container.append(column);
    });
}

async function loadParliamentSessions() {
    const container = document.getElementById('sessions-list');
    try {
        const response = await fetch(`${PARLIAMENT_API_URL}/sessions`);
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.message || `تعذر تحميل جدول الجلسات (${response.status}).`);
        }
        if (!Array.isArray(result)) {
            throw new Error('استجابة الخادم لجدول الجلسات غير صالحة.');
        }
        renderSessions(result);
    } catch (error) {
        console.error('تعذر تحميل جدول الجلسات:', error);
        const message = document.createElement('p');
        message.className = 'col-12 alert alert-warning text-center';
        message.textContent = error instanceof TypeError
            ? window.SITE_LANGUAGE === 'fr'
                ? 'Impossible de contacter le serveur pour charger le calendrier des séances. Veuillez réessayer plus tard.'
                : 'تعذر الاتصال بالخادم لتحميل جدول الجلسات. يرجى المحاولة لاحقًا.'
            : error.message || 'تعذر تحميل جدول الجلسات. يرجى المحاولة لاحقًا.';
        container.replaceChildren(message);
    }
}

document.addEventListener('DOMContentLoaded', loadParliamentSessions);

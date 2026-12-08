const committeeList = document.getElementById('committee-list');
const committeeFilter = document.getElementById('committee-filter');
const activityTypeFilter = document.getElementById('activity-type-filter');
const activitiesContainer = document.getElementById('committee-activities');
const publishSection = document.getElementById('committee-publish-section');
const publishForm = document.getElementById('committee-activity-form');
const activityFeedback = document.getElementById('committee-publish-feedback');
const activityCache = [];
const french = () => window.SITE_LANGUAGE === 'fr';
const text = (ar, fr) => french() ? fr : ar;
const committees = typeof committeesData !== 'undefined' && Array.isArray(committeesData)
    ? committeesData
    : [];
const translatedCommitteeText = (value) => french()
    ? window.translateSiteText?.(value) || value
    : value;

function safeText(parent, tag, className, value) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = value;
    parent.append(element);
    return element;
}

function formatActivityDate(value) {
    return new Intl.DateTimeFormat(french() ? 'fr-FR' : 'ar', {
        dateStyle: 'medium'
    }).format(new Date(`${value}T00:00:00`));
}

function addCommitteeOptions() {
    committees.forEach((committee) => {
        const label = translatedCommitteeText(committee.name);
        [committeeFilter, document.getElementById('activity-committee')].forEach((select) => {
            const option = document.createElement('option');
            option.value = committee.name;
            option.textContent = label;
            select.append(option);
        });
    });
}

function renderCommittees(members) {
    committeeList.replaceChildren();
    committees.forEach((committee) => {
        const assignedMembers = members.filter(member =>
            (member.committees || []).includes(committee.name)
        );
        const column = document.createElement('div');
        column.className = 'col-12 col-md-6';
        const card = document.createElement('article');
        card.className = 'committee-card h-100';
        const heading = document.createElement('div');
        heading.className = 'committee-card-heading';
        const icon = document.createElement('span');
        icon.className = 'committee-icon';
        icon.setAttribute('aria-hidden', 'true');
        icon.innerHTML = '<i class="fas fa-landmark"></i>';
        const title = document.createElement('h3');
        title.textContent = translatedCommitteeText(committee.name);
        heading.append(icon, title);
        safeText(
            card,
            'p',
            'committee-description',
            translatedCommitteeText(committee.description)
        );
        card.prepend(heading);
        if (assignedMembers.length) {
            const memberDetails = document.createElement('details');
            memberDetails.className = 'committee-members';
            const summary = document.createElement('summary');
            summary.textContent = text(
                `أعضاء اللجنة (${assignedMembers.length})`,
                `Membres (${assignedMembers.length})`
            );
            const list = document.createElement('ul');
            list.className = 'committee-member-list';
            assignedMembers.forEach(member => safeText(list, 'li', '', member.name));
            memberDetails.append(summary, list);
            card.append(memberDetails);
        } else {
            safeText(
                card,
                'p',
                'committee-members-empty',
                text('لا توجد أسماء أعضاء مسجلة لهذه اللجنة.', 'Aucun membre enregistré pour cette commission.')
            );
        }
        column.append(card);
        committeeList.append(column);
    });
    document.getElementById('committee-total').textContent = committees.length;
    document.getElementById('committee-member-total').textContent = committees.reduce(
        (total, committee) => total + members.filter(member =>
            (member.committees || []).includes(committee.name)
        ).length,
        0
    );
}

function renderActivitySummary() {
    const meetings = activityCache.filter(activity => activity.type === 'meeting').length;
    const reports = activityCache.filter(activity => activity.type === 'report').length;
    document.getElementById('committee-activity-total').textContent = meetings + reports;
    document.querySelector('#committee-activity-total + .overview-label').textContent =
        text('مستجد منشور', 'Actualités publiées');
}

function renderActivities() {
    const selectedCommittee = committeeFilter.value;
    const selectedType = activityTypeFilter.value;
    const activities = activityCache.filter((activity) =>
        (!selectedCommittee || activity.committeeName === selectedCommittee)
        && (!selectedType || activity.type === selectedType)
    );
    activitiesContainer.replaceChildren();
    activitiesContainer.setAttribute('aria-busy', 'false');
    renderActivitySummary();

    if (!activities.length) {
        const empty = document.createElement('div');
        empty.className = 'activity-empty';
        const icon = document.createElement('i');
        icon.className = 'fas fa-folder-open';
        icon.setAttribute('aria-hidden', 'true');
        const heading = document.createElement('h3');
        heading.textContent = text('لا توجد مستجدات منشورة', 'Aucune actualité publiée');
        const description = document.createElement('p');
        description.textContent = text(
            'ستظهر هنا الاجتماعات والتقارير عند نشرها.',
            'Les réunions et rapports apparaîtront ici après leur publication.'
        );
        empty.append(icon, heading, description);
        activitiesContainer.append(empty);
        return;
    }

    activities.forEach((activity) => {
        const card = document.createElement('article');
        card.className = 'activity-card';
        const top = document.createElement('div');
        top.className = 'activity-meta';
        const kind = activity.type === 'meeting' ? 'meeting' : 'report';
        safeText(
            top,
            'span',
            `activity-badge activity-badge-${kind}`,
            kind === 'meeting' ? text('اجتماع', 'Réunion') : text('تقرير', 'Rapport')
        );
        const date = document.createElement('time');
        date.dateTime = activity.date;
        date.textContent = formatActivityDate(activity.date);
        top.append(date);
        safeText(card, 'p', 'activity-committee', translatedCommitteeText(activity.committeeName));
        safeText(card, 'h3', 'activity-title', activity.title);
        card.prepend(top);
        if (activity.description) safeText(card, 'p', 'activity-description', activity.description);
        if (activity.documentUrl) {
            const link = document.createElement('a');
            link.className = 'activity-document-link';
            link.href = activity.documentUrl;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.innerHTML = `<i class="fas fa-arrow-up-right-from-square" aria-hidden="true"></i> ${text('عرض الوثيقة', 'Consulter le document')}`;
            card.append(link);
        }
        activitiesContainer.append(card);
    });
}

async function loadCommitteeContent() {
    const [membersResult, activitiesResult] = await Promise.allSettled([
        parliamentApiRequest('/members'),
        parliamentApiRequest('/committee-activities')
    ]);
    if (membersResult.status === 'fulfilled' && Array.isArray(membersResult.value)) {
        renderCommittees(membersResult.value);
    } else {
        committeeList.replaceChildren();
        safeText(
            committeeList,
            'p',
            'alert alert-warning col-12',
            membersResult.status === 'rejected'
                ? membersResult.reason.message
                : text('تعذّر تحميل بيانات الأعضاء.', 'Impossible de charger les membres.')
        );
        document.getElementById('committee-total').textContent = committees.length;
        document.getElementById('committee-member-total').textContent = '—';
    }
    if (activitiesResult.status === 'fulfilled' && Array.isArray(activitiesResult.value)) {
        activityCache.push(...activitiesResult.value);
        renderActivities();
        return;
    }
    activitiesContainer.setAttribute('aria-busy', 'false');
    activitiesContainer.replaceChildren();
    safeText(
        activitiesContainer,
        'p',
        'alert alert-warning',
        activitiesResult.status === 'rejected'
            ? activitiesResult.reason.message
            : text('تعذّر تحميل أنشطة اللجان.', 'Impossible de charger les activités des commissions.')
    );
}

if (['admin', 'editor'].includes(sessionStorage.getItem('userRole'))) {
    publishSection.classList.remove('d-none');
}

committeeFilter.addEventListener('change', renderActivities);
activityTypeFilter.addEventListener('change', renderActivities);
publishForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!publishForm.reportValidity()) return;
    const submitButton = publishForm.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    activityFeedback.textContent = '';
    try {
        const activity = {
            committeeName: document.getElementById('activity-committee').value,
            type: document.getElementById('activity-type').value,
            title: document.getElementById('activity-title').value.trim(),
            date: document.getElementById('activity-date').value,
            description: document.getElementById('activity-description').value.trim(),
            documentUrl: document.getElementById('activity-document-url').value.trim()
        };
        const result = await parliamentApiRequest('/committee-activities', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(activity)
        });
        activityCache.unshift({ ...activity, id: result.id });
        publishForm.reset();
        renderActivities();
        activityFeedback.className = 'alert alert-success';
        activityFeedback.textContent = text('تم نشر نشاط اللجنة.', 'L’activité a été publiée.');
    } catch (error) {
        activityFeedback.className = 'alert alert-danger';
        activityFeedback.textContent = error.message;
    } finally {
        submitButton.disabled = false;
    }
});

addCommitteeOptions();
renderActivitySummary();
loadCommitteeContent();

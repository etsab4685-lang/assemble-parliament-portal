const statisticsStatus = document.getElementById('statistics-status');
const statisticsError = document.getElementById('statistics-error');
const statisticsContent = document.getElementById('statistics-content');
const isStatisticsFrench = () => window.SITE_LANGUAGE === 'fr';
const statisticsCharts = [];

function renderStatisticsCharts(data) {
    const french = isStatisticsFrench();
    const stages = data.bills.byStage || {};
    const stageLabels = {
        submitted: french ? 'Déposé' : 'مقدم',
        committee_review: french ? 'En commission' : 'قيد الدراسة',
        plenary_debate: french ? 'Débat en plénière' : 'مناقشة عامة',
        voting: french ? 'Vote' : 'تصويت',
        approved: french ? 'Adopté' : 'مصادق عليه',
        rejected: french ? 'Rejeté' : 'مرفوض',
        withdrawn: french ? 'Retiré' : 'مسحوب'
    };
    statisticsCharts.push(new Chart(document.getElementById('bill-stages-chart'), {
        type: 'bar',
        data: {
            labels: Object.keys(stages).map(stage => stageLabels[stage] || stage),
            datasets: [{
                label: french ? 'Projets de loi' : 'مشاريع القوانين',
                data: Object.values(stages),
                backgroundColor: '#0d6efd'
            }]
        },
        options: { responsive: true, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
    }));

    const choices = data.votes.choices || {};
    statisticsCharts.push(new Chart(document.getElementById('vote-choices-chart'), {
        type: 'doughnut',
        data: {
            labels: french ? ['Pour', 'Contre', 'Abstention'] : ['موافق', 'معارض', 'ممتنع'],
            datasets: [{
                data: [choices.yes || 0, choices.no || 0, choices.abstain || 0],
                backgroundColor: ['#198754', '#dc3545', '#ffc107']
            }]
        },
        options: { responsive: true }
    }));

    statisticsCharts.push(new Chart(document.getElementById('sessions-chart'), {
        type: 'bar',
        data: {
            labels: french ? ['À venir', 'Terminées'] : ['قادمة', 'منتهية'],
            datasets: [{
                label: french ? 'Séances' : 'الجلسات',
                data: [data.sessions.upcoming, data.sessions.completed],
                backgroundColor: ['#0dcaf0', '#6c757d']
            }]
        },
        options: { responsive: true, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
    }));
    statisticsCharts.push(new Chart(document.getElementById('attendance-chart'), {
        type: 'doughnut',
        data: {
            labels: french
                ? ['Présent', 'Absent', 'Excusé']
                : ['حاضر', 'غائب', 'بعذر'],
            datasets: [{
                data: [
                    data.attendance?.present || 0,
                    data.attendance?.absent || 0,
                    data.attendance?.excused || 0
                ],
                backgroundColor: ['#198754', '#dc3545', '#ffc107']
            }]
        },
        options: { responsive: true }
    }));
}

async function loadParliamentStatistics() {
    try {
        const data = await parliamentApiRequest('/statistics');
        if (!data || !data.sessions || !data.bills || !data.votes) {
            throw new Error('استجابة الخادم للإحصاءات غير صالحة.');
        }
        document.getElementById('stat-sessions-total').textContent = data.sessions.total;
        document.getElementById('stat-sessions-detail').textContent = isStatisticsFrench()
            ? `${data.sessions.upcoming} à venir · ${data.sessions.completed} terminées`
            : `${data.sessions.upcoming} قادمة · ${data.sessions.completed} منتهية`;
        document.getElementById('stat-bills-total').textContent = data.bills.total;
        document.getElementById('stat-votes-closed').textContent = data.votes.closed;
        document.getElementById('stat-votes-ballots').textContent = isStatisticsFrench()
            ? `${data.votes.ballots} suffrages exprimés`
            : `${data.votes.ballots} صوتاً مسجلاً`;
        document.getElementById('stat-attendance-records').textContent = data.attendance?.records || 0;
        document.getElementById('stat-attendance-detail').textContent = isStatisticsFrench()
            ? `${data.attendance?.present || 0} présents · ${data.attendance?.absent || 0} absents · ${data.attendance?.excused || 0} excusés`
            : `${data.attendance?.present || 0} حاضر · ${data.attendance?.absent || 0} غائب · ${data.attendance?.excused || 0} بعذر`;
        document.getElementById('stat-committees-active').textContent = data.committees?.active || 0;
        renderStatisticsCharts(data);
        statisticsStatus.textContent = isStatisticsFrench()
            ? 'Les données sont mises à jour depuis les enregistrements publiés.'
            : 'تُحدّث البيانات من السجلات المنشورة.';
        statisticsContent.classList.remove('d-none');
    } catch (error) {
        console.error('تعذر تحميل الإحصاءات البرلمانية:', error);
        statisticsStatus.className = 'alert alert-warning';
        statisticsStatus.textContent = error.message;
        statisticsError.textContent = isStatisticsFrench()
            ? 'Vérifiez que le serveur et la base de données sont disponibles.'
            : 'تحقق من توفر الخادم وقاعدة البيانات.';
    }
}

loadParliamentStatistics();

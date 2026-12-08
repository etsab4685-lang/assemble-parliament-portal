const exportCsvButton = document.getElementById('statistics-export-csv');
const printPdfButton = document.getElementById('statistics-print-pdf');
const exportXlsButton = document.getElementById('statistics-export-xls');

function csvCell(value) {
    const text = value === null || value === undefined ? '' : String(value);
    return `"${text.replaceAll('"', '""')}"`;
}

function getPublicDataRows({ sessions, bills, votes }) {
    const rows = [[
        'type', 'id', 'title', 'date', 'status', 'details', 'document_url'
    ]];
    sessions.forEach((session) => {
        rows.push([
            'session',
            session.id,
            session.title,
            session.sessionAt,
            new Date(session.sessionAt) < new Date() ? 'completed' : 'upcoming',
            [session.summary, session.description].filter(Boolean).join(' — '),
            session.minutesUrl || session.recordingUrl || session.streamUrl
        ]);
    });
    bills.forEach((bill) => {
        rows.push([
            'bill',
            bill.id,
            bill.title,
            bill.updatedAt,
            bill.currentStage,
            bill.amendmentNotes || bill.description,
            bill.projectUrl
        ]);
        (bill.stages || []).forEach((stage) => rows.push([
            'bill_stage',
            bill.id,
            bill.title,
            stage.stageDate,
            stage.stage,
            stage.note,
            ''
        ]));
        (bill.versions || []).forEach((version) => rows.push([
            'bill_version',
            bill.id,
            `${bill.title} — ${version.label}`,
            version.date,
            'published',
            version.amendmentNotes,
            version.documentUrl
        ]));
    });
    votes.forEach((vote) => rows.push([
        'vote_result',
        vote.id,
        vote.title,
        vote.endDate,
        'closed',
        `yes=${vote.results.yes}; no=${vote.results.no}; abstain=${vote.results.abstain}; total=${vote.totalVotes}`,
        ''
    ]));
    return rows;
}

exportCsvButton.addEventListener('click', async () => {
    exportCsvButton.disabled = true;
    try {
        const [sessions, bills, votes] = await Promise.all([
            parliamentApiRequest('/sessions'),
            parliamentApiRequest('/bills'),
            parliamentApiRequest('/votes/results')
        ]);
        if (![sessions, bills, votes].every(Array.isArray)) {
            throw new Error(window.SITE_LANGUAGE === 'fr'
                ? 'Les données publiques reçues sont invalides.'
                : 'البيانات العامة المستلمة غير صالحة.');
        }
        const csv = getPublicDataRows({ sessions, bills, votes })
            .map(row => row.map(csvCell).join(','))
            .join('\r\n');
        const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `parliament-data-${new Date().toISOString().slice(0, 10)}.csv`;
        document.body.append(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
    } catch (error) {
        console.error('تعذر تصدير البيانات البرلمانية:', error);
        window.alert(error.message);
    } finally {
        exportCsvButton.disabled = false;
    }
});

if (exportXlsButton) {
    exportXlsButton.addEventListener('click', async () => {
        exportXlsButton.disabled = true;
        try {
            const [sessions, bills, votes] = await Promise.all([
                parliamentApiRequest('/sessions'),
                parliamentApiRequest('/bills'),
                parliamentApiRequest('/votes/results')
            ]);
            const rows = getPublicDataRows({ sessions, bills, votes });
            const table = rows.map(row =>
                '<tr>' + row.map(value =>
                    '<td>' + String(value ?? '')
                        .replaceAll('&', '&amp;')
                        .replaceAll('<', '&lt;')
                        .replaceAll('>', '&gt;') +
                    '</td>'
                ).join('') + '</tr>'
            ).join('');
            const html = `\uFEFF<html><head><meta charset="UTF-8"></head><body><table>${table}</table></body></html>`;
            const blob = new Blob([html], { type: 'application/vnd.ms-excel;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `parliament-data-${new Date().toISOString().slice(0, 10)}.xls`;
            document.body.append(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(url);
        } catch (error) {
            window.alert(error.message);
        } finally {
            exportXlsButton.disabled = false;
        }
    });
}

printPdfButton.addEventListener('click', () => window.print());

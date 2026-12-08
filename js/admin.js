// js/admin.js

// التحقق من تسجيل الدخول (يتم تنفيذه فوراً)
// إذا كنا في صفحة admin.html ولم يتم تسجيل الدخول، نتوجه لصفحة login.html
if (
    window.location.pathname.includes('admin.html')
    && !sessionStorage.getItem('parliamentToken')
) {
    window.location.href = 'login.html';
}

// Sync the public member list without creating browser-only login accounts.
async function initializeUsers() {
    let members = getData('membersList', typeof membersData !== 'undefined' ? membersData : []);
    try {
        members = await parliamentApiRequest('/members');
    } catch (error) {
        console.error('تعذر مزامنة حسابات الأعضاء مع قاعدة البيانات:', error);
    }
    saveData('membersList', members);
}

// --- دالة التحقق من الوجه قبل التصويت (منع التزوير) ---
async function verifyVoterFace(voteId, option) {
    const video = document.getElementById('votingVideo');
    const statusMsg = document.getElementById('voting-face-status');
    const confirmButton = document.getElementById('confirmVoteFace');
    const modalEl = document.getElementById('voterFaceAuthModal');
    if (!video || !statusMsg || !confirmButton || !modalEl) return;

    let stream;
    try {
        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error('يلزم فتح الموقع عبر HTTPS أو localhost لاستخدام الكاميرا.');
        }
        stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: 'user' },
            audio: false
        });
        video.srcObject = stream;
        await video.play();
        statusMsg.innerText = "ضع وجهك أمام الكاميرا ثم اضغط زر التحقق.";
        statusMsg.className = "alert alert-info py-2";
        confirmButton.disabled = false;
    } catch (err) {
        statusMsg.innerText = err.message || "تعذر تشغيل الكاميرا. تحقق من الإذن وحاول مجدداً.";
        statusMsg.className = "alert alert-danger py-2";
        if (stream) stream.getTracks().forEach(track => track.stop());
        return;
    }

    const stopCamera = () => {
        confirmButton.disabled = true;
        confirmButton.onclick = null;
        if (video.srcObject) {
            video.srcObject.getTracks().forEach(track => track.stop());
            video.srcObject = null;
        }
    };
    modalEl.addEventListener('hidden.bs.modal', stopCamera, { once: true });
    confirmButton.onclick = async () => {
        if (!video.videoWidth || !video.videoHeight) {
            statusMsg.innerText = "انتظر حتى تظهر صورة الكاميرا ثم أعد المحاولة.";
            statusMsg.className = "alert alert-warning py-2";
            return;
        }
        confirmButton.disabled = true;
        try {
            const canvas = document.createElement('canvas');
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            const context = canvas.getContext('2d');
            if (!context) throw new Error("تعذر التقاط صورة من الكاميرا.");
            context.drawImage(video, 0, 0, canvas.width, canvas.height);
            statusMsg.innerText = "جارٍ التحقق من الوجه وتسجيل الصوت على الخادم...";
            statusMsg.className = "alert alert-info py-2";
            await parliamentApiRequest(`/votes/${voteId}/cast`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    image: canvas.toDataURL('image/jpeg', 0.9),
                    choice: option
                })
            });
            statusMsg.innerText = "تم التحقق من الوجه وتسجيل صوتك بنجاح.";
            statusMsg.className = "alert alert-success py-2 fw-bold";
            stopCamera();
            bootstrap.Modal.getInstance(modalEl)?.hide();
            await loadVotes();
            alert("تم التحقق من هويتك وتسجيل صوتك.");
        } catch (err) {
            try {
                const status = await parliamentApiRequest(`/votes/${voteId}/status`);
                if (status.voted) {
                    statusMsg.innerText = "تأكد الخادم من تسجيل صوتك رغم انقطاع الاتصال.";
                    statusMsg.className = "alert alert-success py-2 fw-bold";
                    stopCamera();
                    bootstrap.Modal.getInstance(modalEl)?.hide();
                    await loadVotes();
                    return;
                }
                if (status.pendingReview) {
                    statusMsg.innerText = "وصل طلبك للمراجعة؛ لن يُسجل الصوت حتى يعتمد المسؤول الصورة.";
                    statusMsg.className = "alert alert-warning py-2";
                    stopCamera();
                    return;
                }
            } catch (statusError) {
                console.warn('تعذر تأكيد نتيجة التصويت بعد فشل الطلب:', statusError);
            }
            statusMsg.innerText = `${err.message || "تعذر التحقق أو تسجيل الصوت."} يمكنك إعادة المحاولة؛ يضمن الخادم عدم تكرار الصوت.`;
            statusMsg.className = "alert alert-danger py-2";
            confirmButton.disabled = false;
        }
    };
}
// --- نهاية منطق الوجه ---

let currentSort = {
    column: 'id',
    direction: 'asc'
};

let currentMessageFilter = 'all';
let centralMessagesCache = [];
let membersCache = [];
let membersMigrationAttempted = false;
let votingSessionsCache = [];
let billProjectsCache = [];
let parliamentSessionsCache = [];
let citizenProposalsCache = [];
let parliamentDocumentsCache = [];
let publicPollsCache = [];
let currentVoteReview = null;

const billStageLabels = {
    submitted: 'تقديم المشروع',
    committee_review: 'دراسة اللجنة المختصة',
    plenary_debate: 'المناقشة في الجلسة العامة',
    voting: 'التصويت',
    approved: 'تمت المصادقة',
    rejected: 'لم تتم المصادقة',
    withdrawn: 'سحب المشروع'
};

const citizenProposalStatusLabels = {
    received: 'تم الاستلام',
    under_review: 'قيد الدراسة',
    accepted: 'مقبول',
    rejected: 'غير مقبول',
    implemented: 'تم التنفيذ'
};

const parliamentDocumentTypeLabels = {
    session_minutes: 'محضر جلسة',
    bill: 'مشروع قانون',
    report: 'تقرير',
    other: 'وثيقة أخرى'
};

document.addEventListener('DOMContentLoaded', async function() {
    initializeUsers();

    // معالجة نموذج تسجيل الدخول (إذا كنا في صفحة login.html)
    const loginForm = document.getElementById('loginForm');
    const registerForm = document.getElementById('registerForm');
    const twoFactorForm = document.getElementById('twoFactorForm');
    const loginCard = document.getElementById('loginCard');
    const registerCard = document.getElementById('registerCard');
    const switchToRegister = document.getElementById('switchToRegister');
    const switchToLogin = document.getElementById('switchToLogin');
    const switchToManual = document.getElementById('switchToManual');
    const registerAccountType = document.getElementById('registerAccountType');
    const registerMemberNameGroup = document.getElementById('registerMemberNameGroup');
    const registerFullName = document.getElementById('registerFullName');
    let activeTwoFactorChallenge = null;

    function completeLogin(result) {
        sessionStorage.setItem('parliamentToken', result.token);
        sessionStorage.setItem('isLoggedIn', 'true');
        sessionStorage.setItem('username', result.username);
        sessionStorage.setItem('userRole', result.role);
        if (Number.isInteger(result.memberId)) {
            sessionStorage.setItem('memberId', String(result.memberId));
        } else {
            sessionStorage.removeItem('memberId');
        }
        sessionStorage.setItem('userImage', '');
        window.location.href = 'admin.html';
    }

    if (registerAccountType && registerMemberNameGroup && registerFullName) {
        const updateRegistrationFields = () => {
            const isMember = registerAccountType.value === 'member';
            registerMemberNameGroup.classList.toggle('d-none', !isMember);
            registerFullName.required = false;
        };
        registerAccountType.addEventListener('change', updateRegistrationFields);
        updateRegistrationFields();
    }

    if (switchToManual) {
        switchToManual.addEventListener('click', () => {
            document.getElementById('faceAuthCard').classList.add('d-none');
            loginCard.classList.remove('d-none');
        });
    }

    if (loginCard && registerCard) { // التأكد من أننا في صفحة الدخول/التسجيل
        if (sessionStorage.getItem('sessionExpired') === 'true') {
            const errorMessage = document.getElementById('errorMessage');
            errorMessage.textContent = 'انتهت صلاحية الجلسة أو تم إنهاؤها. سجّل الدخول مجدداً.';
            errorMessage.classList.remove('d-none');
            sessionStorage.removeItem('sessionExpired');
        }
        switchToRegister.addEventListener('click', (e) => {
            e.preventDefault();
            loginCard.classList.add('d-none');
            registerCard.classList.remove('d-none');
        });

        switchToLogin.addEventListener('click', (e) => {
            e.preventDefault();
            registerCard.classList.add('d-none');
            loginCard.classList.remove('d-none');
        });

        loginForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            const user = document.getElementById('username').value.trim();
            const pass = document.getElementById('password').value;
            const errorMsg = document.getElementById('errorMessage');
            errorMsg.classList.add('d-none');

            try {
                const result = await parliamentApiRequest('/auth/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username: user, password: pass })
                });
                if (result.requiresTwoFactor === true && typeof result.challengeId === 'string') {
                    activeTwoFactorChallenge = result.challengeId;
                    loginForm.classList.add('d-none');
                    twoFactorForm.classList.remove('d-none');
                    const developmentCodeMessage = document.getElementById('twoFactorDevelopmentCode');
                    if (developmentCodeMessage) {
                        if (typeof result.developmentCode === 'string') {
                            developmentCodeMessage.textContent = `رمز التحقق في وضع التطوير: ${result.developmentCode}`;
                            developmentCodeMessage.classList.remove('d-none');
                        } else {
                            developmentCodeMessage.classList.add('d-none');
                            developmentCodeMessage.textContent = '';
                        }
                    }
                    document.getElementById('twoFactorCode').focus();
                } else {
                    completeLogin(result);
                }
            } catch (error) {
                errorMsg.innerText = error.message || 'بيانات الدخول غير صحيحة.';
                errorMsg.classList.remove('d-none');
            }
        });

        if (twoFactorForm) {
            twoFactorForm.addEventListener('submit', async (event) => {
                event.preventDefault();
                const error = document.getElementById('twoFactorError');
                error.classList.add('d-none');
                try {
                    const result = await parliamentApiRequest('/auth/verify-two-factor', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            challengeId: activeTwoFactorChallenge,
                            code: document.getElementById('twoFactorCode').value.trim()
                        })
                    });
                    completeLogin(result);
                } catch (requestError) {
                    error.textContent = requestError.message || 'تعذر التحقق من الرمز.';
                    error.classList.remove('d-none');
                }
            });
            document.getElementById('cancelTwoFactor').addEventListener('click', () => {
                activeTwoFactorChallenge = null;
                twoFactorForm.reset();
                twoFactorForm.classList.add('d-none');
                loginForm.classList.remove('d-none');
            });
        }

        registerForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            const username = document.getElementById('registerUsername').value.trim();
            const pass = document.getElementById('registerPassword').value;
            const confirmPass = document.getElementById('registerConfirmPassword').value;
            const accountType = registerAccountType.value;
            const fullName = registerFullName.value.trim();
            const errorMsg = document.getElementById('registerErrorMessage');
            const successMsg = document.getElementById('registerSuccessMessage');

            errorMsg.classList.add('d-none');
            successMsg.classList.add('d-none');

            if (pass !== confirmPass) {
                errorMsg.innerText = 'كلمتا المرور غير متطابقتين.';
                errorMsg.classList.remove('d-none');
                return;
            }
            if (pass.length < 10) {
                errorMsg.innerText = 'يجب أن تتكون كلمة المرور من 10 أحرف على الأقل.';
                errorMsg.classList.remove('d-none');
                return;
            }
            try {
                const result = await parliamentApiRequest('/auth/register', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        username,
                        password: pass,
                        accountType,
                        fullName: accountType === 'member' ? fullName : undefined
                    })
                });
                completeLogin(result);
            } catch (error) {
                errorMsg.innerText = error.message || 'تعذر إنشاء الحساب.';
                errorMsg.classList.remove('d-none');
            }
        });

        return; // لا نكمل تنفيذ بقية الكود في صفحة الدخول
    }

    let userRole = null;
    if (sessionStorage.getItem('parliamentToken')) {
        try {
            const identity = await parliamentApiRequest('/auth/verify');
            sessionStorage.setItem('username', identity.username);
            sessionStorage.setItem('userRole', identity.role);
            if (Number.isInteger(identity.memberId)) {
                sessionStorage.setItem('memberId', String(identity.memberId));
            } else {
                sessionStorage.removeItem('memberId');
            }
            if (identity.avatarUrl) {
                sessionStorage.setItem('userImage', `${PARLIAMENT_API_URL}${identity.avatarUrl}`);
            } else {
                sessionStorage.removeItem('userImage');
            }
            userRole = identity.role;
        } catch (error) {
            sessionStorage.removeItem('parliamentToken');
            sessionStorage.removeItem('isLoggedIn');
            sessionStorage.removeItem('userRole');
            sessionStorage.removeItem('memberId');
            window.location.href = 'login.html';
            return;
        }
    } else {
        window.location.href = 'login.html';
        return;
    }

    // تحميل بيانات لوحة التحكم
    loadMembers();
    loadNews(); // استدعاء تحميل الأخبار أيضاً
    loadCommittees(); // استدعاء تحميل اللجان
    loadVotes(); // تحميل جلسات التصويت
    if (['admin', 'editor'].includes(userRole)) loadBillProjectsAdmin();
    if (['admin', 'editor'].includes(userRole)) loadParliamentSessionsAdmin();
    if (['admin', 'editor'].includes(userRole)) loadCitizenProposalsAdmin();
    if (['admin', 'editor'].includes(userRole)) loadParliamentDocumentsAdmin();
    if (['admin', 'editor'].includes(userRole)) loadPublicPollsAdmin();
    loadMessages(currentMessageFilter); // استدعاء تحميل الرسائل    

    const memberCreateAccount = document.getElementById('memberCreateAccount');
    if (memberCreateAccount) {
        const toggleMemberAccountFields = () => {
            const fields = document.getElementById('memberAccountFields');
            if (fields) fields.classList.toggle('d-none', !memberCreateAccount.checked);
            const username = document.getElementById('memberAccountUsername');
            const password = document.getElementById('memberAccountPassword');
            if (username) username.required = memberCreateAccount.checked;
            if (password) password.required = memberCreateAccount.checked;
        };
        memberCreateAccount.addEventListener('change', toggleMemberAccountFields);
        toggleMemberAccountFields();
    }

    const directRegistrationSection = document.getElementById('direct-member-registration-section');
    if (directRegistrationSection) {
        directRegistrationSection.classList.toggle('d-none', userRole !== 'admin');
    }
    const directCreateMember = document.getElementById('direct-member-create-member');
    if (directCreateMember) {
        const toggleDirectMemberFields = () => {
            document.querySelectorAll('.direct-member-new-only').forEach(element => {
                element.classList.toggle('d-none', !directCreateMember.checked);
            });
        };
        directCreateMember.addEventListener('change', toggleDirectMemberFields);
        toggleDirectMemberFields();
    }
    const directRegistrationForm = document.getElementById('direct-member-registration-form');
    if (directRegistrationForm) {
        directRegistrationForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const feedback = document.getElementById('direct-member-registration-feedback');
            feedback.className = 'ms-2 text-primary';
            feedback.textContent = 'جارٍ إنشاء الحساب...';
            try {
                const result = await parliamentApiRequest('/auth/admin/register-member', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        username: document.getElementById('direct-member-username').value.trim(),
                        password: document.getElementById('direct-member-password').value,
                        fullName: document.getElementById('direct-member-full-name').value.trim(),
                        createMember: directCreateMember.checked,
                        position: document.getElementById('direct-member-position').value.trim(),
                        district: document.getElementById('direct-member-district').value.trim()
                    })
                });
                feedback.className = 'ms-2 text-success';
                feedback.textContent = result.message;
                directRegistrationForm.reset();
                toggleDirectMemberFields();
                await loadMembers();
            } catch (error) {
                feedback.className = 'ms-2 text-danger';
                feedback.textContent = error.message || 'تعذر إنشاء الحساب البرلماني.';
            }
        });
    }

    // التحكم في الواجهة بناءً على صلاحيات المستخدم
    // جلب بيانات المستخدم الحالي لعرضها
    const username = sessionStorage.getItem('username');
    const userImage = sessionStorage.getItem('userImage') || 'https://i.pravatar.cc/150'; // صورة افتراضية في حال عدم وجودها

    const userDisplayElement = document.getElementById('user-display-name'); // This is now the <a> tag
    if (userDisplayElement) {
        userDisplayElement.innerHTML = `
            <img src="${userImage}" alt="صورة المستخدم" class="rounded-circle me-2" style="width: 32px; height: 32px; object-fit: cover;">
            <span class="fw-bold text-primary">${username || 'مستخدم'}</span>
        `;
    }
    if (userRole === 'member' || userRole === 'employee') {
        const portalName = userRole === 'member' ? 'بوابة الأعضاء' : 'بوابة الموظفين';
        const sidebarHeading = document.querySelector('#sidebar-wrapper .sidebar-heading');
        const pageHeading = document.querySelector('#page-content-wrapper nav h2');
        if (sidebarHeading) {
            sidebarHeading.innerHTML = `<i class="fas fa-user-shield me-2"></i>${portalName}`;
        }
        if (pageHeading) pageHeading.textContent = portalName;
    }

    if (userRole === 'editor') {
        // إخفاء الأقسام والأزرار الخاصة بالمدير فقط
        // إخفاء الروابط في القائمة الجانبية
        if (document.getElementById('sidebar-logs')) document.getElementById('sidebar-logs').style.display = 'none';
        if (document.getElementById('sidebar-messages')) document.getElementById('sidebar-messages').style.display = 'none';
        if (document.getElementById('sidebar-committees')) document.getElementById('sidebar-committees').style.display = 'none';
        
        // إخفاء بطاقات الإحصائيات
        if (document.getElementById('stats-messages')) document.getElementById('stats-messages').style.display = 'none';
        if (document.getElementById('stats-committees')) document.getElementById('stats-committees').style.display = 'none';

        // إخفاء الأقسام الرئيسية
        if (document.getElementById('messages-section')) document.getElementById('messages-section').style.display = 'none';
        if (document.getElementById('committees-section')) document.getElementById('committees-section').style.display = 'none';

        // إخفاء رابط إعدادات الموقع
        const settingsLink = document.getElementById('admin-settings-link');
        if (settingsLink) settingsLink.style.display = 'none';
    }

    if (['user', 'employee'].includes(userRole)) {
        // إخفاء كل ماله علاقة بالإدارة
        const adminElements = [
            'sidebar-members', 'sidebar-news', 'sidebar-committees', 'sidebar-messages',
            'stats-members', 'stats-news', 'stats-committees', 'stats-messages',
            'members-section', 'news-section', 'committees-section', 'messages-section',
            'sidebar-bills', 'bills-section',
            'sidebar-sessions', 'sessions-section',
            'sidebar-citizen-proposals', 'citizen-proposals-section',
            'sidebar-documents', 'documents-section',
            'sidebar-public-polls', 'public-polls-section',
            'sidebar-improvement-suggestions', 'improvement-suggestions-section',
            'sidebar-voting', 'voting-section', 'stats-voting',
            'sidebar-logs', 'logs-section',
            'admin-settings-link'
        ];
        adminElements.forEach(id => {
            const el = document.getElementById(id);
            if (el) el.style.display = 'none';
        });

        // إظهار قسم المستخدم
        const userSection = document.getElementById('user-requests-section');
        const userSidebarLink = document.getElementById('sidebar-user-requests');
        if (userSection) userSection.classList.remove('d-none');
        if (userSidebarLink) userSidebarLink.classList.remove('d-none');

        // تعبئة بيانات المستخدم في النموذج تلقائياً
        const uNameInput = document.getElementById('userContactName');
        const uEmailInput = document.getElementById('userContactEmail');
        if (uNameInput) uNameInput.value = username;
        // يمكن إضافة البريد الإلكتروني إذا كان مخزناً في بيانات المستخدم
    }

    if (userRole === 'member') {
        const faceDataLink = document.getElementById('member-face-data-link');
        if (faceDataLink) faceDataLink.classList.remove('d-none');
        const memberRestrictedElements = [
            'sidebar-members', 'sidebar-news', 'sidebar-committees', 'sidebar-messages',
            'stats-members', 'stats-news', 'stats-committees', 'stats-messages',
            'members-section', 'news-section', 'committees-section', 'messages-section',
            'sidebar-bills', 'bills-section',
            'sidebar-sessions', 'sessions-section',
            'sidebar-citizen-proposals', 'citizen-proposals-section',
            'sidebar-documents', 'documents-section',
            'sidebar-public-polls', 'public-polls-section',
            'sidebar-improvement-suggestions', 'improvement-suggestions-section',
            'sidebar-logs', 'logs-section', 'admin-settings-link'
        ];
        memberRestrictedElements.forEach(id => {
            const el = document.getElementById(id);
            if (el) el.style.display = 'none';
        });
        const userSection = document.getElementById('user-requests-section');
        const userSidebarLink = document.getElementById('sidebar-user-requests');
        if (userSection) userSection.classList.remove('d-none');
        if (userSidebarLink) userSidebarLink.classList.remove('d-none');
        const uNameInput = document.getElementById('userContactName');
        if (uNameInput) uNameInput.value = username;
    }

    if (!['admin', 'editor'].includes(userRole)) {
        const proposalSection = document.getElementById('citizen-proposals-section');
        const proposalSidebarLink = document.getElementById('sidebar-citizen-proposals');
        const documentsSection = document.getElementById('documents-section');
        const documentsSidebarLink = document.getElementById('sidebar-documents');
        if (proposalSection) proposalSection.style.display = 'none';
        if (proposalSidebarLink) proposalSidebarLink.style.display = 'none';
        if (documentsSection) documentsSection.style.display = 'none';
        if (documentsSidebarLink) documentsSidebarLink.style.display = 'none';
    }

    const documentUploadForm = document.getElementById('document-upload-form');
    if (documentUploadForm) {
        documentUploadForm.addEventListener('submit', uploadParliamentDocument);
    }
    const publicPollForm = document.getElementById('public-poll-form');
    if (publicPollForm) {
        publicPollForm.addEventListener('submit', createPublicPollFromAdmin);
    }

    // إعدادات خاصة بالمسؤول (Admin)
    if (userRole === 'admin') {
        const logsSection = document.getElementById('logs-section');
        const logsSidebarLink = document.getElementById('sidebar-logs');
        if (logsSection) logsSection.classList.remove('d-none');
        if (logsSidebarLink) logsSidebarLink.classList.remove('d-none');
        loadAdminLogs();
    }

    // تفعيل البحث في قائمة الأعضاء
    const memberSearchInput = document.getElementById('memberSearchInput');
    if (memberSearchInput) {
        memberSearchInput.addEventListener('input', (e) => loadMembers(e.target.value));
    }

    // تفعيل الفرز في جدول الأعضاء
    document.querySelectorAll('#members-section .sortable').forEach(header => {
        header.addEventListener('click', () => {
            const column = header.dataset.sort;
            const direction = (currentSort.column === column && currentSort.direction === 'asc') ? 'desc' : 'asc';
            
            currentSort.column = column;
            currentSort.direction = direction;

            loadMembers(document.getElementById('memberSearchInput').value);
        });
    });

});

// --- وظيفة جلب وعرض سجلات المسؤول ---
async function loadAdminLogs() {
    const container = document.getElementById('admin-logs-container');
    if (!container || sessionStorage.getItem('userRole') !== 'admin') return;

    container.innerHTML = '<li class="list-group-item text-muted" role="status">جارٍ تحميل سجل التدقيق...</li>';
    try {
        const result = await parliamentApiRequest('/get_admin_logs');
        const integrityNotice = result.integrityValid
            ? ''
            : '<li class="list-group-item text-danger fw-bold" role="alert">تحذير: لم ينجح التحقق من سلامة سلسلة سجل التدقيق.</li>';
        const logs = Array.isArray(result.logs) ? result.logs : [];
        container.innerHTML = integrityNotice + (logs.length
            ? logs.map(log => `
                <li class="list-group-item py-1 bg-transparent border-bottom">
                    <span class="text-muted fw-bold">[${escapeMemberText(log.createdAt)}]</span>
                    <span class="ms-2"><strong>${escapeMemberText(log.actor)} (${escapeMemberText(log.role)})</strong>
                    — ${escapeMemberText(log.action)} — HTTP ${escapeMemberText(log.status)}</span>
                </li>
            `).join('')
            : '<li class="list-group-item text-muted">لا توجد سجلات حالياً.</li>');
    } catch (error) {
        container.innerHTML = `<li class="list-group-item text-danger" role="alert">${escapeMemberText(error.message || 'تعذر تحميل سجل التدقيق.')}</li>`;
    }
}

window.downloadLogFile = async function() {
    try {
        const token = sessionStorage.getItem('parliamentToken');
        const response = await fetch(`${PARLIAMENT_API_URL}/download_admin_logs`, {
            headers: { Authorization: `Bearer ${token}` }
        });
        if (!response.ok) {
            const result = await response.json().catch(() => ({}));
            throw new Error(result.message || `تعذر تنزيل السجل (${response.status}).`);
        }

        const url = URL.createObjectURL(await response.blob());
        const link = document.createElement('a');
        link.href = url;
        link.download = 'admin_actions.log';
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
        alert(error.message || 'تعذر تنزيل سجل الإدارة.');
    }
};

// طلب الإذن بإرسال إشعارات المتصفح عند تحميل الصفحة للمسؤول
if (window.Notification && Notification.permission !== "granted") {
    Notification.requestPermission();
}

let lastPendingCount = 0;
let lastPendingFacesSignature = '';
let memberSeatCapacities = [];

// --- إدارة طلبات الوجه المعلقة (للمسؤول) ---
async function loadPendingFaceRequests() {
    const container = document.getElementById('pending-faces-container');
    const section = document.getElementById('face-requests-section');
    const userRole = sessionStorage.getItem('userRole');
    if (!container || userRole !== 'admin') return;

    try {
        const requests = await parliamentApiRequest('/get_pending_requests');
        memberSeatCapacities = requests.length
            ? await parliamentApiRequest('/member-seat-capacities')
            : [];
        if (!Array.isArray(memberSeatCapacities)) {
            throw new Error('بيانات المقاعد المتاحة غير صالحة.');
        }
        const availablePositions = [...new Set([
            'عضو برلماني',
            ...(membersCache || []).map(member => member.position)
        ].filter(position => typeof position === 'string' && position.trim()))];

        if (requests.length > lastPendingCount) {
            sendBrowserNotification("طلب صورة/تصويت جديد", "هناك طلب ينتظر مراجعة المسؤول");
            const sound = new Audio('assets/notification.mp3');
            sound.play().catch(() => {});
        }
        lastPendingCount = requests.length;

        const pendingFacesSignature = JSON.stringify(
            {
                requests: requests.map(requestItem => ({
                    id: requestItem.id,
                    profile: requestItem.profile || {}
                })),
                capacities: memberSeatCapacities,
                positions: availablePositions
            }
        );
        if (pendingFacesSignature === lastPendingFacesSignature) return;
        lastPendingFacesSignature = pendingFacesSignature;

        if (requests.length > 0) {
            section.classList.remove('d-none');
            container.innerHTML = requests.map(req => {
                const profile = req.profile || {};
                const pendingVote = profile.pending_vote || null;
                const positionOptions = [...new Set([
                    ...availablePositions,
                    profile.position
                ].filter(position => typeof position === 'string' && position.trim()))];
                const escapeHtml = value => String(value || '').replace(/[&<>"']/g, character => ({
                    '&': '&amp;',
                    '<': '&lt;',
                    '>': '&gt;',
                    '"': '&quot;',
                    "'": '&#39;'
                })[character]);
                const voteDetails = pendingVote
                    ? `<div class="alert alert-info py-2 mt-2 mb-0"><strong>تصويت معلق للمراجعة</strong><br>الجلسة: ${escapeHtml(pendingVote.vote_id)} — الاختيار: ${escapeHtml({
                        yes: 'موافق',
                        no: 'معارض',
                        abstain: 'ممتنع'
                    }[pendingVote.choice] || 'غير معروف')}</div>`
                    : '';
                const memberNameOptions = (membersCache || []).map(member =>
                    escapeHtml(member.name)
                ).filter((name, index, names) => names.indexOf(name) === index);
                const memberDetails = pendingVote ? '' : `
                    <div class="row g-2 mb-2" id="member_details_${req.id}" data-required="true">
                        <div class="col-12">
                            <label class="form-label small mb-1" for="member_position_${req.id}">منصب العضو البرلماني</label>
                            <select id="member_position_${req.id}" class="form-select form-select-sm" required>
                                ${positionOptions.map(position => `
                                    <option value="${escapeHtml(position)}" ${position === profile.position ? 'selected' : ''}>${escapeHtml(position)}</option>
                                `).join('')}
                            </select>
                        </div>
                        <div class="col-12">
                            <label class="form-label small mb-1" for="member_district_${req.id}">الولاية / الدائرة</label>
                            <select id="member_district_${req.id}" class="form-select form-select-sm" required onchange="updateMemberSeatAvailability('${req.id}')">
                                <option value="">اختر الولاية / الدائرة</option>
                                ${memberSeatCapacities.map(seat => `
                                    <option value="${escapeHtml(seat.district)}" ${seat.district === profile.district ? 'selected' : ''}>${escapeHtml(seat.district)}</option>
                                `).join('')}
                            </select>
                            <div id="member_seat_availability_${req.id}" class="small text-muted mt-1" aria-live="polite">اختر الولاية لعرض المقاعد المتبقية.</div>
                        </div>
                    </div>
                `;
                return `
                    <div class="col-md-4">
                        <div class="card h-100 text-center shadow-sm">
                            <img src="${req.image}" class="card-img-top" alt="صورة طلب الوجه" style="height:150px; object-fit:cover;">
                            <div class="card-body">
                                ${voteDetails}
                                <label class="form-label small mb-1" for="user_${req.id}">الاسم البرلماني</label>
                                <input type="text" list="member_names_${req.id}" id="user_${req.id}" name="member_name_${req.id}" class="form-control form-control-sm mb-2 mt-2" placeholder="اكتب الاسم البرلماني" value="${escapeHtml(profile.full_name || '')}" autocomplete="off" required ${pendingVote ? 'readonly' : ''} style="pointer-events:auto;user-select:text">
                                <datalist id="member_names_${req.id}">
                                    ${memberNameOptions.map(name => `<option value="${name}"></option>`).join('')}
                                </datalist>
                                ${memberDetails}
                                <div class="mt-2 mb-2">
                                    <label class="form-label small mb-1" for="reject_reason_${req.id}">سبب الرفض (اختياري)</label>
                                    <textarea id="reject_reason_${req.id}" class="form-control form-control-sm" rows="2" maxlength="500" placeholder="مثال: الصورة غير واضحة أو لا تظهر الوجه بالكامل"></textarea>
                                </div>
                                <button class="btn btn-success btn-sm w-100 mb-1" id="approve_face_${req.id}" onclick="approveFace('${req.id}')">موافقة</button>
                                <button class="btn btn-danger btn-sm w-100" onclick="rejectFace('${req.id}')">رفض</button>
                            </div>
                        </div>
                    </div>
                `;
            }).join('');
            requests.filter(req => !req.profile?.pending_vote)
                .forEach(req => updateMemberSeatAvailability(req.id));
        } else {
            section.classList.add('d-none');
        }
    } catch (error) {
        console.error("خطأ في جلب طلبات الوجه:", error);
        if (container) {
            container.innerHTML = `<div class="col-12"><div class="alert alert-danger mb-0">${escapeMemberText(error.message || 'تعذر تحميل بيانات طلبات الصور والمقاعد.')}</div></div>`;
        }
    }
}

window.updateMemberSeatAvailability = function(reqId) {
    const districtInput = document.getElementById(`member_district_${reqId}`);
    const status = document.getElementById(`member_seat_availability_${reqId}`);
    const approveButton = document.getElementById(`approve_face_${reqId}`);
    if (!districtInput || !status || !approveButton) return;

    const seat = memberSeatCapacities.find(item => item.district === districtInput.value);
    if (!seat) {
        status.textContent = 'اختر الولاية لعرض المقاعد المتبقية.';
        status.className = 'small text-muted mt-1';
        approveButton.disabled = true;
        return;
    }

    status.textContent = `المقاعد المتبقية: ${seat.remaining} من ${seat.capacity}`;
    status.className = seat.remaining > 0
        ? 'small text-success mt-1'
        : 'small text-danger mt-1';
    approveButton.disabled = seat.remaining <= 0;
};

window.approveFace = async (reqId) => {
    const usernameInput = document.getElementById(`user_${reqId}`);
    const positionInput = document.getElementById(`member_position_${reqId}`);
    const districtInput = document.getElementById(`member_district_${reqId}`);
    const memberDetails = document.getElementById(`member_details_${reqId}`);
    const requiresMemberDetails = memberDetails?.dataset.required === 'true';
    let username = usernameInput ? usernameInput.value.trim() : '';
    const position = positionInput ? positionInput.value.trim() : '';
    const district = districtInput ? districtInput.value.trim() : '';

    try {
        if (!username) {
            usernameInput?.focus();
            alert("يرجى كتابة الاسم البرلماني قبل الموافقة.");
            return;
        }
        if (requiresMemberDetails && !position) {
            positionInput?.focus();
            alert("يرجى تحديد منصب العضو قبل الموافقة.");
            return;
        }
        if (requiresMemberDetails && !district) {
            districtInput?.focus();
            alert("يرجى تحديد الولاية أو الدائرة التابعة للعضو.");
            return;
        }
        if (requiresMemberDetails) {
            const latestCapacities = await parliamentApiRequest('/member-seat-capacities');
            const selectedSeat = latestCapacities.find(item => item.district === district);
            if (!selectedSeat || selectedSeat.remaining <= 0) {
                await loadPendingFaceRequests();
                alert(selectedSeat
                    ? `اكتمل عدد المقاعد في ${selectedSeat.district}.`
                    : 'اختر ولاية أو دائرة صالحة من القائمة.');
                return;
            }
        }
        const profile = {
            full_name: username,
            position,
            district,
            bio: '',
            facebook: '',
            x: '',
            email: ''
        };
        const result = await parliamentApiRequest('/approve_request', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ request_id: reqId, username: username, profile: profile })
        });
        if (result.status === 'success') {
            alert(result.message || `تم اعتماد طلب ${username} بنجاح.`);
            await loadMembers();
            await loadPendingFaceRequests();
            loadAdminLogs(); // لتحديث السجل في الواجهة
        } else {
            alert("خطأ: " + result.message);
        }
    } catch (error) {
        alert(error.message || "تعذر اعتماد وجه العضو.");
    }
};

window.rejectFace = async (reqId) => {
    const reasonInput = document.getElementById(`reject_reason_${reqId}`);
    const reason = reasonInput ? reasonInput.value.trim() : '';
    try {
        await parliamentApiRequest('/reject_request', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ request_id: reqId, reason })
        });
        alert(reason ? `تم رفض الطلب. السبب: ${reason}` : 'تم رفض الطلب.');
        loadPendingFaceRequests();
        loadAdminLogs();
    } catch (error) {
        alert(error.message || "تعذر رفض طلب الصورة.");
    }
};

window.rejectAllFaces = async () => {
    if (!confirm("سيؤدي ذلك إلى حذف كل صور التسجيل والتصويتات المعلقة دون احتسابها. هل تريد المتابعة؟")) return;
    try {
        await parliamentApiRequest('/reject_all_requests', { method: 'POST' });
        loadPendingFaceRequests();
        loadAdminLogs();
    } catch (error) {
        console.error("خطأ في حذف الكل");
    }
};

// دالة مساعدة لإرسال إشعارات المتصفح
function sendBrowserNotification(title, message) {
    if (window.Notification && Notification.permission === "granted") {
        new Notification(title, {
            body: message,
            icon: "img/assm.jpeg"
        });
    }
}

// تشغيل الفحص الدوري للطلبات المعلقة للمسؤول والمحرر
if (sessionStorage.getItem('userRole') === 'admin') {
    setInterval(loadPendingFaceRequests, 5000);
}

function updateSortIcons() {
    document.querySelectorAll('#members-section .sortable').forEach(header => {
        const icon = header.querySelector('i');
        if (!icon) return;

        const column = header.dataset.sort;
        
        if (column === currentSort.column) {
            icon.className = currentSort.direction === 'asc' ? 'fas fa-sort-up' : 'fas fa-sort-down';
        } else {
            icon.className = 'fas fa-sort';
        }
    });
}

// تحميل الأعضاء من قاعدة البيانات المشتركة.
async function loadMembers(searchTerm = '') {
    let users = getData('siteUsers', []);

    const tableBody = document.getElementById('membersTableBody');
    const countElement = document.getElementById('total-members-count');
    const addMemberButton = document.getElementById('add-member-button');
    const userRole = sessionStorage.getItem('userRole');
    if (!tableBody || !countElement) return;

    try {
        membersCache = await parliamentApiRequest('/members');
        if (
            membersCache.length === 0 &&
            ['admin', 'editor'].includes(userRole) &&
            !membersMigrationAttempted
        ) {
            membersMigrationAttempted = true;
            const existingMembers = getData('membersList', null);
            const initialMembers = Array.isArray(existingMembers) && existingMembers.length
                ? existingMembers
                : (typeof membersData !== 'undefined' ? membersData : []);
            if (initialMembers.length) {
                await parliamentApiRequest('/members/import', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(initialMembers)
                });
                membersCache = await parliamentApiRequest('/members');
            }
        }
    } catch (error) {
        countElement.innerText = '—';
        tableBody.innerHTML = `<tr><td colspan="5" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
        return;
    }

    countElement.innerText = membersCache.length;
    if (addMemberButton && ['admin', 'editor'].includes(userRole)) {
        addMemberButton.disabled = membersCache.length >= 187;
        addMemberButton.title = addMemberButton.disabled
            ? 'لا يمكن إضافة المزيد، تم الوصول للحد الأقصى (187).'
            : 'إضافة عضو جديد';
    }

    const filteredMembers = searchTerm
        ? membersCache.filter(member => member.name.toLowerCase().includes(searchTerm.toLowerCase()))
        : [...membersCache];
    filteredMembers.sort((a, b) => {
        const col = currentSort.column;
        const dir = currentSort.direction === 'asc' ? 1 : -1;
        if (col === 'id') return (a.id - b.id) * dir;
        return String(a[col] || '').localeCompare(String(b[col] || ''), 'ar') * dir;
    });

    updateSortIcons();
    tableBody.innerHTML = '';
    filteredMembers.forEach(member => {
        const canManageMembers = ['admin', 'editor'].includes(userRole);
        const actionsHtml = canManageMembers ? `
            <button class="btn btn-sm btn-outline-primary me-1" onclick="editMember(${member.id})" aria-label="تعديل"><i class="fas fa-edit"></i></button>
            <button class="btn btn-sm btn-outline-danger" onclick="deleteMember(${member.id})" aria-label="حذف"><i class="fas fa-trash-alt"></i></button>
        ` : '';
        const user = users.find(existingUser => existingUser.username === member.name);
        const faceBadge = user && user.faceDescriptor
            ? '<i class="fas fa-user-check text-success ms-1" title="بصمة الوجه مفعلة"></i>'
            : '';
        tableBody.innerHTML += `
            <tr>
                <th scope="row">${member.id}</th>
                <td>${escapeMemberText(member.name)} ${faceBadge}</td>
                <td>${escapeMemberText(member.position)}</td>
                <td>${escapeMemberText(member.district || 'غير محدد')}</td>
                <td>${actionsHtml}</td>
            </tr>
        `;
    });
}

// حذف عضو
window.deleteMember = async function(id) {
    if (!['admin', 'editor'].includes(sessionStorage.getItem('userRole'))) {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }
    if(confirm('هل أنت متأكد من حذف هذا العضو؟')) {
        try {
            await parliamentApiRequest(`/members/${id}`, { method: 'DELETE' });
            await loadMembers();
        } catch (error) {
            alert(error.message);
        }
    }
};

// فتح النافذة للتعديل
window.editMember = function(id) {
    const member = membersCache.find(m => m.id === id);
    
    if(member) {
        document.getElementById('memberId').value = member.id;
        document.getElementById('memberName').value = member.name;
        document.getElementById('memberPosition').value = member.position;
        document.getElementById('memberDistrict').value = member.district;
        document.getElementById('memberImage').value = member.image;
        document.getElementById('memberBio').value = member.bio;
        document.getElementById('memberCommittees').value =
            (member.committees || []).join('، ');
        document.getElementById('memberImageFile').value = '';
        
        // فتح المودال
        var myModal = new bootstrap.Modal(document.getElementById('addMemberModal'));
        myModal.show();
    }
};

// حفظ العضو (إضافة جديد أو تحديث)
window.saveMember = async function() {
    const id = document.getElementById('memberId').value;
    const name = document.getElementById('memberName').value;
    const position = document.getElementById('memberPosition').value;
    const district = document.getElementById('memberDistrict').value;
    let image = document.getElementById('memberImage').value.trim() || 'img/assm.jpeg';
    const bio = document.getElementById('memberBio').value;
    const committees = document.getElementById('memberCommittees').value
        .split(/[,،]/).map(name => name.trim()).filter(Boolean);
    const imageFile = document.getElementById('memberImageFile').files[0];
    const userRole = sessionStorage.getItem('userRole');

    if (!['admin', 'editor'].includes(userRole)) {
        alert('ليس لديك الصلاحية لإدارة الأعضاء.');
        return;
    }

    try {
        if (imageFile) {
            const formData = new FormData();
            formData.append('image', imageFile);
            const uploadedImage = await parliamentApiRequest('/member-images', {
                method: 'POST',
                body: formData
            });
            image = uploadedImage.image;
        }

        const existingMember = membersCache.find(member => member.id === Number(id));
        const memberData = {
            name,
            position,
            district,
            image,
            bio,
            committees,
            social: existingMember ? existingMember.social : {}
        };
        await parliamentApiRequest(id ? `/members/${id}` : '/members', {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(memberData)
        });
        if (document.getElementById('memberCreateAccount')?.checked) {
            if (userRole !== 'admin') {
                throw new Error('إنشاء الحساب البرلماني متاح للمسؤول فقط.');
            }
            await parliamentApiRequest('/auth/admin/register-member', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    username: document.getElementById('memberAccountUsername').value.trim(),
                    password: document.getElementById('memberAccountPassword').value,
                    fullName: name,
                    createMember: false,
                    position,
                    district
                })
            });
        }
        await loadMembers();
        bootstrap.Modal.getInstance(document.getElementById('addMemberModal')).hide();
        document.getElementById('memberForm').reset();
        document.getElementById('memberId').value = '';
    } catch (error) {
        alert(error.message);
    }
};

// دالة تصدير الأعضاء إلى ملف CSV
window.exportMembersToCSV = async function() {
    if (!['admin', 'editor'].includes(sessionStorage.getItem('userRole'))) {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }

    let members;
    try {
        members = await parliamentApiRequest('/members');
    } catch (error) {
        alert(error.message);
        return;
    }
    if (members.length === 0) {
        alert('لا يوجد أعضاء لتصديرهم.');
        return;
    }

    const headers = ['ID', 'الاسم', 'المنصب', 'الدائرة', 'رابط الصورة', 'نبذة'];
    const csvHeader = headers.join(',') + '\n';

    const csvRows = members.map(member => {
        return [
            member.id,
            formatCSVField(member.name),
            formatCSVField(member.position),
            formatCSVField(member.district),
            formatCSVField(member.image),
            formatCSVField(member.bio)
        ].join(',');
    }).join('\n');

    downloadCSV(csvHeader + csvRows, "parliament_members.csv");
};

// دالة مساعدة لقص الصورة وتوسيط الوجه آلياً قبل الرفع
async function cropFaceImage(img, box) {
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');

    // إضافة هامش بنسبة 35% حول الوجه (للحصول على صورة تشبه صورة الهوية)
    const padding = 0.35;
    let x = box.x - (box.width * padding);
    let y = box.y - (box.height * padding);
    let w = box.width * (1 + padding * 2);
    let h = box.height * (1 + padding * 2);

    // التأكد من أن الإحداثيات داخل حدود الصورة الأصلية
    x = Math.max(0, x);
    y = Math.max(0, y);
    w = Math.min(img.width - x, w);
    h = Math.min(img.height - y, h);

    canvas.width = w;
    canvas.height = h;
    ctx.drawImage(img, x, y, w, h, 0, 0, w, h);
    return canvas.toDataURL('image/jpeg', 0.9);
}

// دالة للتأكد من تحميل نماذج face-api للتحقق المحلي
async function ensureFaceApiModels() {
    if (typeof faceapi === 'undefined') return;
    if (!faceapi.nets.ssdMobilenetv1.params) {
        await faceapi.nets.ssdMobilenetv1.loadFromUri('models');
        await faceapi.nets.faceLandmark68Net.loadFromUri('models');
        await faceapi.nets.faceRecognitionNet.loadFromUri('models');
    }
}

// دالة لرفع صورة الوجه يدوياً للموظف وإرسالها لخادم بايثون
window.uploadFaceManual = async function() {
    const username = document.getElementById('memberName').value;
    const fileInput = document.getElementById('manualFaceUpload');

    let croppedImageData = null;

    if (!username) {
        return alert("يرجى إدخال اسم العضو أولاً لربط البصمة به.");
    }

    if (!fileInput.files || fileInput.files.length === 0) {
        return alert("يرجى اختيار ملف صورة أولاً.");
    }

    const file = fileInput.files[0];

    // --- فحص جودة الصورة وعدد الوجوه محلياً قبل الإرسال ---
    try {
        await ensureFaceApiModels();
        const img = await faceapi.bufferToImage(file);
        const detections = await faceapi.detectAllFaces(img);

        if (detections.length === 0) {
            alert("خطأ: لم يتم اكتشاف أي وجه في الصورة المرفوعة. يرجى اختيار صورة واضحة ومضاءة جيداً للموظف.");
            return;
        }
        if (detections.length > 1) {
            alert(`تنبيه: تم اكتشاف ${detections.length} وجوه. يرجى رفع صورة تحتوي على وجه الموظف المقصود فقط لتجنب الأخطاء.`);
            return;
        }
        
        // فحص جودة: هل الوجه واضح وقريب كفاية؟
        const face = detections[0].box;
        const faceCoverage = (face.width * face.height) / (img.width * img.height);
        if (faceCoverage < 0.015) { // إذا كان الوجه يشغل أقل من 1.5% من مساحة الصورة
            alert("تنبيه: الوجه بعيد جداً أو غير واضح. يرجى استخدام صورة أقرب لوجه الموظف لضمان دقة التعرف.");
            return;
        }
        
        // تنفيذ عملية القص التلقائي وتوسيط الوجه
        croppedImageData = await cropFaceImage(img, detections[0].box);
    } catch (err) {
        console.warn("فشل التحقق المحلي من الوجه، سيتم الاعتماد على فحص الخادم:", err);
    }

    const reader = new FileReader();

    reader.onload = async function(e) {
        const imageData = croppedImageData || e.target.result; // إرسال الصورة المقصوصة إن وجدت، وإلا الأصلية
        try {
            const result = await parliamentApiRequest('/register_face', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username: username, image: imageData })
            });
            if (result.status === 'success') {
                alert("تم استخراج البصمة وتشفيرها وحفظها في قاعدة البيانات بنجاح!");
                // تحديث واجهة الجدول لإظهار أيقونة "البصمة مفعلة"
                let users = getData('siteUsers', []);
                let uIdx = users.findIndex(u => u.username === username);
                if (uIdx !== -1) { users[uIdx].faceDescriptor = true; saveData('siteUsers', users); }
                loadMembers(document.getElementById('memberSearchInput').value);
                fileInput.value = ''; 
            } else {
                alert("خطأ: " + result.message);
            }
        } catch (error) {
            alert(error.message || "تعذر تسجيل وجه العضو.");
        }
    };
    reader.readAsDataURL(file);
};

// دالة تسجيل الخروج
async function revokeSession(path) {
    const token = sessionStorage.getItem('parliamentToken');
    if (!token) return;
    await fetch(`${PARLIAMENT_API_URL}${path}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
    });
}

function clearSessionAndRedirect() {
    sessionStorage.removeItem('isLoggedIn');
    sessionStorage.removeItem('parliamentToken');
    sessionStorage.removeItem('userRole');
    sessionStorage.removeItem('username');
    sessionStorage.removeItem('memberId');
    window.location.href = 'login.html';
}

window.logout = async function() {
    try {
        await revokeSession('/auth/logout');
    } catch (error) {
        console.warn('تعذر إنهاء الجلسة على الخادم:', error);
    } finally {
        clearSessionAndRedirect();
    }
};

window.logoutAllDevices = async function() {
    if (!window.confirm('سيتم إنهاء جلسات حسابك على جميع الأجهزة. هل تريد المتابعة؟')) return;
    try {
        await revokeSession('/auth/logout-all');
    } catch (error) {
        alert('تعذر الاتصال بالخادم؛ لم نتمكن من تأكيد إنهاء الجلسات.');
    } finally {
        clearSessionAndRedirect();
    }
};

// --- وظائف إدارة الأخبار ---

// تحميل الأخبار (من LocalStorage أو من الملف الأصلي)
function loadNews() {
    let news = getData('newsList', typeof newsData !== 'undefined' ? newsData : []);

    const tableBody = document.getElementById('newsTableBody');
    const countElement = document.getElementById('total-news-count');
    
    tableBody.innerHTML = '';
    
    if (news) {
        countElement.innerText = news.length;
        const userRole = sessionStorage.getItem('userRole');
        const currentUsername = sessionStorage.getItem('username');
        
        news.forEach((item, index) => {
            let actionsHtml = '<span>لا توجد إجراءات</span>'; // الوضع الافتراضي للمستخدم العادي
            
            // يمكن للمسؤول تعديل أي خبر، ويمكن للمحرر تعديل أخباره فقط
            const canModify = userRole === 'admin' || (userRole === 'editor' && item.author === currentUsername);

            if (canModify) {
                actionsHtml = `<button class="btn btn-sm btn-outline-primary me-1" onclick="editNews(${item.id})"><i class="fas fa-edit"></i></button>
                               <button class="btn btn-sm btn-outline-danger" onclick="deleteNews(${item.id})"><i class="fas fa-trash-alt"></i></button>`;
            }

            const row = `
                <tr>
                    <th scope="row">${item.id}</th>
                    <td>${item.title}</td>
                    <td>${item.author || 'غير معروف'}</td>
                    <td>${item.date}</td>
                    <td>
                        ${actionsHtml}
                    </td>
                </tr>
            `;
            tableBody.innerHTML += row;
        });
    }
}

// حذف خبر
window.deleteNews = function(id) {
    const userRole = sessionStorage.getItem('userRole');
    const currentUsername = sessionStorage.getItem('username');
    let news = getData('newsList', []);
    const newsItem = news.find(item => item.id === id);

    if (!newsItem) return;

    const canDelete = userRole === 'admin' || (userRole === 'editor' && newsItem.author === currentUsername);

    if (!canDelete) {
        alert('ليس لديك الصلاحية لحذف هذا الخبر.');
        return;
    }

    if(confirm('هل أنت متأكد من حذف هذا الخبر؟')) {
        news = news.filter(item => item.id !== id); // Re-assign to the filtered array
        saveData('newsList', news);
        loadNews();
    }
};

// فتح النافذة للتعديل
window.editNews = function(id) {
    let news = getData('newsList', []);
    const item = news.find(n => n.id === id);

    if (!item) return;

    const userRole = sessionStorage.getItem('userRole');
    const currentUsername = sessionStorage.getItem('username');
    const canEdit = userRole === 'admin' || (userRole === 'editor' && item.author === currentUsername);

    if (!canEdit) {
        alert('ليس لديك الصلاحية لتعديل هذا الخبر.');
        return;
    }
    
    document.getElementById('newsId').value = item.id;
    document.getElementById('newsTitle').value = item.title;
    document.getElementById('newsDate').value = item.date;
    document.getElementById('newsImage').value = item.image;
    document.getElementById('newsFbLink').value = item.fbLink || '';
    document.getElementById('newsContent').value = item.content;
    
    // فتح المودال
    var myModal = new bootstrap.Modal(document.getElementById('addNewsModal'));
    myModal.show();
};

// حفظ الخبر (إضافة جديد أو تحديث)
window.saveNews = function() {
    const id = document.getElementById('newsId').value;
    const title = document.getElementById('newsTitle').value;
    const date = document.getElementById('newsDate').value;
    const image = document.getElementById('newsImage').value || 'https://source.unsplash.com/600x400/?news';
    const fbLink = document.getElementById('newsFbLink').value;
    const content = document.getElementById('newsContent').value;

    let news = getData('newsList', []);
    const userRole = sessionStorage.getItem('userRole');
    const currentUsername = sessionStorage.getItem('username');

    if (id) {
        // تحديث خبر موجود
        const index = news.findIndex(n => n.id == id);
        if (index !== -1) {
            const canModify = userRole === 'admin' || (userRole === 'editor' && news[index].author === currentUsername);
            if (!canModify) {
                alert('ليس لديك الصلاحية لتعديل هذا الخبر.');
                return;
            }
            // عند التحديث، لا نغير الكاتب الأصلي للخبر
            news[index] = { ...news[index], title, date, image, fbLink, content };
        }
    } else {
        // إضافة خبر جديد
        const newId = news.length > 0 ? Math.max(...news.map(n => n.id)) + 1 : 1;
        news.unshift({ // unshift لإضافة الخبر في بداية القائمة
            id: newId,
            title, date, image, fbLink, content,
            author: currentUsername // تحديد كاتب الخبر
        });
    }

    saveData('newsList', news);
    location.reload(); // إعادة تحميل الصفحة لتحديث الجدول وإغلاق المودال
};

// --- وظائف إدارة اللجان ---

function loadCommittees() {
    let committees = getData('committeesList', typeof committeesData !== 'undefined' ? committeesData : []);

    const tableBody = document.getElementById('committeesTableBody');
    const countElement = document.getElementById('total-committees-count');
    
    if (tableBody) tableBody.innerHTML = '';
    
    if (committees) {
        if (countElement) countElement.innerText = committees.length;
        const userRole = sessionStorage.getItem('userRole');
        
        committees.forEach((committee) => {
            let actionsHtml = '';
            if (userRole === 'admin') {
                actionsHtml = `
                    <button class="btn btn-sm btn-outline-primary me-1" onclick="editCommittee(${committee.id})"><i class="fas fa-edit"></i></button>
                    <button class="btn btn-sm btn-outline-danger" onclick="deleteCommittee(${committee.id})"><i class="fas fa-trash-alt"></i></button>
                `;
            }
            const row = `
                <tr>
                    <th scope="row">${committee.id}</th>
                    <td>${committee.name}</td>
                    <td>${committee.description}</td>
                    <td>${actionsHtml}</td>
                </tr>
            `;
            if (tableBody) tableBody.innerHTML += row;
        });
    }
}

window.deleteCommittee = function(id) {
    if (sessionStorage.getItem('userRole') !== 'admin') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }
    if(confirm('هل أنت متأكد من حذف هذه اللجنة؟')) {
        let committees = getData('committeesList', []);
        committees = committees.filter(c => c.id !== id);
        saveData('committeesList', committees);
        loadCommittees();
    }
};

window.editCommittee = function(id) {
    let committees = getData('committeesList', []);
    const committee = committees.find(c => c.id === id);
    
    if(committee) {
        document.getElementById('committeeId').value = committee.id;
        document.getElementById('committeeName').value = committee.name;
        document.getElementById('committeeDescription').value = committee.description;
        
        var myModal = new bootstrap.Modal(document.getElementById('addCommitteeModal'));
        myModal.show();
    }
};

window.saveCommittee = function() {
    if (sessionStorage.getItem('userRole') !== 'admin') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }

    const id = document.getElementById('committeeId').value;
    const name = document.getElementById('committeeName').value;
    const description = document.getElementById('committeeDescription').value;

    let committees = getData('committeesList', []);

    if (id) {
        const index = committees.findIndex(c => c.id == id);
        if (index !== -1) {
            committees[index] = { ...committees[index], name, description };
        }
    } else {
        const newId = committees.length > 0 ? Math.max(...committees.map(c => c.id)) + 1 : 1;
        committees.push({ id: newId, name, description });
    }

    saveData('committeesList', committees);
    location.reload();
};

// --- وظائف إدارة التصويت (المسؤول) ---

async function loadBillProjectsAdmin() {
    const tableBody = document.getElementById('billsTableBody');
    if (!tableBody) return;
    try {
        const bills = await parliamentApiRequest('/bills/manage');
        if (!Array.isArray(bills)) throw new Error('استجابة الخادم لمشاريع القوانين غير صالحة.');
        billProjectsCache = bills;
        if (!bills.length) {
            tableBody.innerHTML = '<tr><td colspan="4" class="text-center text-muted">لا توجد مشاريع قوانين بعد.</td></tr>';
            return;
        }
        tableBody.innerHTML = bills.map((bill) => `
            <tr>
                <td>${escapeMemberText(bill.billNumber || '—')}</td>
                <td>${escapeMemberText(bill.title)}</td>
                <td><span class="badge bill-stage-${bill.currentStage}">${escapeMemberText(billStageLabels[bill.currentStage] || 'غير محددة')}</span></td>
                <td class="text-nowrap">
                    <button class="btn btn-sm btn-outline-success me-1" onclick="openBillStageForm(${bill.id})" title="تسجيل مرحلة"><i class="fas fa-plus"></i></button>
                    <button class="btn btn-sm btn-outline-info me-1" onclick="openBillVersionForm(${bill.id})" title="إضافة نسخة أو تعديل"><i class="fas fa-copy"></i></button>
                    <button class="btn btn-sm btn-outline-primary me-1" onclick="editBill(${bill.id})" title="تعديل المشروع"><i class="fas fa-edit"></i></button>
                    <button class="btn btn-sm btn-outline-danger" onclick="deleteBill(${bill.id})" title="حذف المشروع"><i class="fas fa-trash-alt"></i></button>
                </td>
            </tr>
        `).join('');
    } catch (error) {
        console.error('تعذر تحميل مشاريع القوانين:', error);
        tableBody.innerHTML = `<tr><td colspan="4" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
    }
}

function localDateValue() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

function formatSessionDateTime(value) {
    return new Intl.DateTimeFormat('ar', {
        dateStyle: 'medium',
        timeStyle: 'short'
    }).format(new Date(value));
}

async function loadParliamentSessionsAdmin() {
    const tableBody = document.getElementById('sessionsTableBody');
    if (!tableBody) return;
    try {
        const sessions = await parliamentApiRequest('/sessions/manage');
        if (!Array.isArray(sessions)) throw new Error('استجابة الخادم لجدول الجلسات غير صالحة.');
        parliamentSessionsCache = sessions;
        if (!sessions.length) {
            tableBody.innerHTML = '<tr><td colspan="4" class="text-center text-muted">لا توجد جلسات مجدولة.</td></tr>';
            return;
        }
        tableBody.innerHTML = sessions.map((session) => `
            <tr>
                <td>${escapeMemberText(formatSessionDateTime(session.sessionAt))}</td>
                <td>${escapeMemberText(session.title)}</td>
                <td>${escapeMemberText(session.location || '—')}</td>
                <td class="text-nowrap">
                    <button class="btn btn-sm btn-outline-primary me-1" onclick="editParliamentSession(${session.id})" title="تعديل الجلسة"><i class="fas fa-edit"></i></button>
                    <button class="btn btn-sm btn-outline-danger" onclick="deleteParliamentSession(${session.id})" title="حذف الجلسة"><i class="fas fa-trash-alt"></i></button>
                </td>
            </tr>
        `).join('');
    } catch (error) {
        console.error('تعذر تحميل جدول الجلسات:', error);
        tableBody.innerHTML = `<tr><td colspan="4" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
    }
}

async function loadCitizenProposalsAdmin() {
    const tableBody = document.getElementById('citizenProposalsTableBody');
    if (!tableBody) return;
    try {
        const proposals = await parliamentApiRequest('/citizen-proposals/manage');
        if (!Array.isArray(proposals)) throw new Error('استجابة الخادم لمقترحات المواطنين غير صالحة.');
        citizenProposalsCache = proposals;
        if (!proposals.length) {
            tableBody.innerHTML = '<tr><td colspan="5" class="text-center text-muted">لا توجد مقترحات واردة.</td></tr>';
            return;
        }
        tableBody.innerHTML = proposals.map(proposal => `
            <tr>
                <td>${escapeMemberText(formatSessionDateTime(proposal.createdAt))}</td>
                <td>${escapeMemberText(proposal.title)}</td>
                <td>${escapeMemberText(proposal.submitterName || 'غير محدد')}</td>
                <td><span class="badge text-bg-primary">${escapeMemberText(citizenProposalStatusLabels[proposal.status] || 'غير محددة')}</span></td>
                <td><button class="btn btn-sm btn-outline-primary" type="button" onclick="reviewCitizenProposal(${proposal.id})">مراجعة وتحديث</button></td>
            </tr>
        `).join('');
    } catch (error) {
        console.error('تعذر تحميل مقترحات المواطنين:', error);
        tableBody.innerHTML = `<tr><td colspan="5" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
    }
}

async function loadParliamentDocumentsAdmin() {
    const tableBody = document.getElementById('documentsTableBody');
    if (!tableBody) return;
    try {
        const documents = await parliamentApiRequest('/documents/manage');
        if (!Array.isArray(documents)) throw new Error('استجابة الخادم لمكتبة الوثائق غير صالحة.');
        parliamentDocumentsCache = documents;
        if (!documents.length) {
            tableBody.innerHTML = '<tr><td colspan="5" class="text-center text-muted">لا توجد وثائق منشورة.</td></tr>';
            return;
        }
        tableBody.innerHTML = documents.map(document => `
            <tr>
                <td>${escapeMemberText(document.documentDate)}</td>
                <td>${escapeMemberText(document.title)}</td>
                <td>${escapeMemberText(parliamentDocumentTypeLabels[document.type] || 'وثيقة أخرى')}</td>
                <td><a href="${PARLIAMENT_API_URL}/documents/${encodeURIComponent(document.id)}/download" target="_blank" rel="noopener noreferrer">${escapeMemberText(document.originalName)}</a></td>
                <td><button class="btn btn-sm btn-outline-danger" type="button" onclick="deleteParliamentDocument(${document.id})">حذف</button></td>
            </tr>
        `).join('');
    } catch (error) {
        console.error('تعذر تحميل مكتبة الوثائق:', error);
        tableBody.innerHTML = `<tr><td colspan="5" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
    }
}

async function uploadParliamentDocument(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = document.getElementById('document-file').files[0];
    const feedback = document.getElementById('document-upload-feedback');
    const submitButton = document.getElementById('document-upload-button');
    if (!form.reportValidity()) return;
    if (!file || file.size > 10 * 1024 * 1024 || !file.name.toLowerCase().endsWith('.pdf')) {
        feedback.textContent = 'اختر ملف PDF صالحاً لا يتجاوز حجمه 10 ميغابايت.';
        feedback.className = 'ms-2 text-danger';
        return;
    }
    submitButton.disabled = true;
    feedback.textContent = '';
    feedback.className = 'ms-2';
    try {
        await parliamentApiRequest('/documents', {
            method: 'POST',
            body: new FormData(form)
        });
        form.reset();
        feedback.textContent = 'تم رفع الوثيقة ونشرها.';
        feedback.className = 'ms-2 text-success';
        await loadParliamentDocumentsAdmin();
    } catch (error) {
        feedback.textContent = error.message;
        feedback.className = 'ms-2 text-danger';
    } finally {
        submitButton.disabled = false;
    }
}

window.deleteParliamentDocument = async function(documentId) {
    const document = parliamentDocumentsCache.find(item => item.id === documentId);
    if (!document || !confirm(`هل تريد حذف الوثيقة "${document.title}"؟`)) return;
    try {
        await parliamentApiRequest(`/documents/${documentId}`, { method: 'DELETE' });
        await loadParliamentDocumentsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

async function loadPublicPollsAdmin() {
    const tableBody = document.getElementById('public-polls-table');
    if (!tableBody) return;
    try {
        const polls = await parliamentApiRequest('/polls/manage');
        if (!Array.isArray(polls)) throw new Error('استجابة الخادم للاستطلاعات غير صالحة.');
        publicPollsCache = polls;
        if (!polls.length) {
            tableBody.innerHTML = '<tr><td colspan="4" class="text-center text-muted">لا توجد استطلاعات بعد.</td></tr>';
            return;
        }
        tableBody.innerHTML = polls.map(poll => {
            const statusLabels = { draft: 'مسودة', open: 'مفتوح', closed: 'مغلق' };
            const actions = poll.status === 'draft'
                ? `<button class="btn btn-sm btn-outline-success me-1" onclick="setPublicPollStatus(${poll.id}, 'open')">نشر</button>
                   <button class="btn btn-sm btn-outline-danger" onclick="deletePublicPoll(${poll.id})">حذف</button>`
                : poll.status === 'open'
                    ? `<button class="btn btn-sm btn-outline-secondary" onclick="setPublicPollStatus(${poll.id}, 'closed')">إغلاق الاستطلاع</button>`
                    : '—';
            return `<tr>
                <td>${escapeMemberText(poll.question)}</td>
                <td>${escapeMemberText(poll.billTitle || '—')}</td>
                <td>${escapeMemberText(statusLabels[poll.status] || poll.status)}</td>
                <td class="text-nowrap">${actions}</td>
            </tr>`;
        }).join('');
    } catch (error) {
        console.error('تعذر تحميل استطلاعات الرأي:', error);
        tableBody.innerHTML = `<tr><td colspan="4" class="text-center text-danger">${escapeMemberText(error.message)}</td></tr>`;
    }
}

async function createPublicPollFromAdmin(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const feedback = document.getElementById('public-poll-feedback');
    const submitButton = document.getElementById('public-poll-submit');
    const options = document.getElementById('public-poll-options').value
        .split(/\r?\n/).map(option => option.trim()).filter(Boolean);
    submitButton.disabled = true;
    feedback.textContent = '';
    try {
        await parliamentApiRequest('/polls', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                question: document.getElementById('public-poll-question').value.trim(),
                billTitle: document.getElementById('public-poll-bill-title').value.trim(),
                options,
                status: document.getElementById('public-poll-status').value
            })
        });
        form.reset();
        feedback.textContent = 'تم إنشاء الاستطلاع.';
        feedback.className = 'ms-2 text-success';
        await loadPublicPollsAdmin();
    } catch (error) {
        feedback.textContent = error.message;
        feedback.className = 'ms-2 text-danger';
    } finally {
        submitButton.disabled = false;
    }
}

window.setPublicPollStatus = async function(pollId, status) {
    try {
        await parliamentApiRequest(`/polls/${pollId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status })
        });
        await loadPublicPollsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.deletePublicPoll = async function(pollId) {
    const poll = publicPollsCache.find(item => item.id === pollId);
    if (!poll || !confirm(`هل تريد حذف مسودة الاستطلاع "${poll.question}"؟`)) return;
    try {
        await parliamentApiRequest(`/polls/${pollId}`, { method: 'DELETE' });
        await loadPublicPollsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.reviewCitizenProposal = function(proposalId) {
    const proposal = citizenProposalsCache.find(item => item.id === proposalId);
    if (!proposal) return;
    document.getElementById('citizenProposalId').value = proposal.id;
    document.getElementById('citizenProposalTitle').textContent = proposal.title;
    document.getElementById('citizenProposalDescription').textContent = proposal.description;
    document.getElementById('citizenProposalSubmitter').textContent = proposal.submitterName || 'غير محدد';
    document.getElementById('citizenProposalContact').textContent = proposal.contact || 'غير متاح';
    document.getElementById('citizenProposalStatus').value = proposal.status;
    document.getElementById('citizenProposalNote').value = '';
    document.getElementById('citizenProposalHistory').innerHTML = (proposal.updates || []).map(update => `
        <li class="mb-2">
            <strong>${escapeMemberText(citizenProposalStatusLabels[update.status] || 'تحديث')}</strong>
            ${update.note ? `<div>${escapeMemberText(update.note)}</div>` : ''}
            <small class="text-muted">${escapeMemberText(formatSessionDateTime(update.createdAt))}</small>
        </li>
    `).join('') || '<li class="text-muted">لا توجد تحديثات.</li>';
    new bootstrap.Modal(document.getElementById('citizenProposalModal')).show();
};

window.saveCitizenProposalUpdate = async function() {
    const form = document.getElementById('citizenProposalUpdateForm');
    if (!form.reportValidity()) return;
    const proposalId = document.getElementById('citizenProposalId').value;
    try {
        await parliamentApiRequest(`/citizen-proposals/${proposalId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                status: document.getElementById('citizenProposalStatus').value,
                note: document.getElementById('citizenProposalNote').value.trim()
            })
        });
        bootstrap.Modal.getInstance(document.getElementById('citizenProposalModal'))?.hide();
        await loadCitizenProposalsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.openSessionForm = function() {
    document.getElementById('parliamentSessionForm').reset();
    document.getElementById('parliamentSessionId').value = '';
    document.getElementById('parliamentSessionModalTitle').textContent = 'إضافة جلسة';
    new bootstrap.Modal(document.getElementById('parliamentSessionModal')).show();
};

window.editParliamentSession = function(sessionId) {
    const session = parliamentSessionsCache.find((item) => item.id === sessionId);
    if (!session) return;
    document.getElementById('parliamentSessionForm').reset();
    document.getElementById('parliamentSessionId').value = session.id;
    document.getElementById('parliamentSessionTitle').value = session.title;
    document.getElementById('parliamentSessionDate').value = session.sessionAt;
    document.getElementById('parliamentSessionLocation').value = session.location || '';
    document.getElementById('parliamentSessionDescription').value = session.description || '';
    document.getElementById('parliamentSessionStreamUrl').value = session.streamUrl || '';
    document.getElementById('parliamentSessionRecordingUrl').value = session.recordingUrl || '';
    document.getElementById('parliamentSessionMinutesUrl').value = session.minutesUrl || '';
    document.getElementById('parliamentSessionSummary').value = session.summary || '';
    document.getElementById('parliamentSessionModalTitle').textContent = 'تعديل موعد الجلسة';
    new bootstrap.Modal(document.getElementById('parliamentSessionModal')).show();
};

window.saveParliamentSession = async function() {
    const form = document.getElementById('parliamentSessionForm');
    if (!form.reportValidity()) return;
    const sessionId = document.getElementById('parliamentSessionId').value;
    const payload = {
        title: document.getElementById('parliamentSessionTitle').value.trim(),
        sessionAt: document.getElementById('parliamentSessionDate').value,
        location: document.getElementById('parliamentSessionLocation').value.trim(),
        description: document.getElementById('parliamentSessionDescription').value.trim(),
        streamUrl: document.getElementById('parliamentSessionStreamUrl').value.trim(),
        recordingUrl: document.getElementById('parliamentSessionRecordingUrl').value.trim(),
        minutesUrl: document.getElementById('parliamentSessionMinutesUrl').value.trim(),
        summary: document.getElementById('parliamentSessionSummary').value.trim()
    };
    try {
        await parliamentApiRequest(sessionId ? `/sessions/${sessionId}` : '/sessions', {
            method: sessionId ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        bootstrap.Modal.getInstance(document.getElementById('parliamentSessionModal'))?.hide();
        await loadParliamentSessionsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.deleteParliamentSession = async function(sessionId) {
    const session = parliamentSessionsCache.find((item) => item.id === sessionId);
    if (!session || !confirm(`هل تريد حذف الجلسة "${session.title}"؟`)) return;
    try {
        await parliamentApiRequest(`/sessions/${sessionId}`, { method: 'DELETE' });
        await loadParliamentSessionsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.openBillForm = function() {
    document.getElementById('billForm').reset();
    document.getElementById('billId').value = '';
    document.getElementById('billModalTitle').textContent = 'إضافة مشروع قانون';
    document.getElementById('billInitialStageFields').disabled = false;
    document.getElementById('billInitialStage').value = 'submitted';
    document.getElementById('billInitialStageDate').value = localDateValue();
    new bootstrap.Modal(document.getElementById('billModal')).show();
};

window.editBill = function(billId) {
    const bill = billProjectsCache.find((item) => item.id === billId);
    if (!bill) return;
    document.getElementById('billForm').reset();
    document.getElementById('billId').value = bill.id;
    document.getElementById('billTitle').value = bill.title;
    document.getElementById('billNumber').value = bill.billNumber || '';
    document.getElementById('billDescription').value = bill.description || '';
    document.getElementById('billProjectUrl').value = bill.projectUrl || '';
    document.getElementById('billAmendmentNotes').value = bill.amendmentNotes || '';
    document.getElementById('billRelatedVoteId').value = bill.relatedVoteId || '';
    document.getElementById('billModalTitle').textContent = 'تعديل مشروع قانون';
    document.getElementById('billInitialStageFields').disabled = true;
    new bootstrap.Modal(document.getElementById('billModal')).show();
};

window.saveBill = async function() {
    const form = document.getElementById('billForm');
    if (!form.reportValidity()) return;
    const billId = document.getElementById('billId').value;
    const payload = {
        title: document.getElementById('billTitle').value.trim(),
        billNumber: document.getElementById('billNumber').value.trim(),
        description: document.getElementById('billDescription').value.trim(),
        projectUrl: document.getElementById('billProjectUrl').value.trim(),
        amendmentNotes: document.getElementById('billAmendmentNotes').value.trim(),
        relatedVoteId: document.getElementById('billRelatedVoteId').value
            ? Number(document.getElementById('billRelatedVoteId').value)
            : null
    };
    if (!billId) {
        payload.stage = document.getElementById('billInitialStage').value;
        payload.stageDate = document.getElementById('billInitialStageDate').value;
        payload.note = document.getElementById('billInitialStageNote').value.trim();
    }
    if (!payload.title || (!billId && !payload.stageDate)) {
        alert('يرجى إدخال عنوان المشروع وتاريخ مرحلته الأولى.');
        return;
    }
    try {
        await parliamentApiRequest(billId ? `/bills/${billId}` : '/bills', {
            method: billId ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        bootstrap.Modal.getInstance(document.getElementById('billModal'))?.hide();
        await loadBillProjectsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.openBillVersionForm = function(billId) {
    const form = document.getElementById('billVersionForm');
    form.reset();
    document.getElementById('billVersionBillId').value = billId;
    document.getElementById('billVersionDate').value = localDateValue();
    new bootstrap.Modal(document.getElementById('billVersionModal')).show();
};

window.saveBillVersion = async function() {
    const form = document.getElementById('billVersionForm');
    if (!form.reportValidity()) return;
    const billId = document.getElementById('billVersionBillId').value;
    try {
        await parliamentApiRequest(`/bills/${billId}/versions`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                label: document.getElementById('billVersionLabel').value.trim(),
                date: document.getElementById('billVersionDate').value,
                documentUrl: document.getElementById('billVersionUrl').value.trim(),
                amendmentNotes: document.getElementById('billVersionAmendments').value.trim()
            })
        });
        bootstrap.Modal.getInstance(document.getElementById('billVersionModal'))?.hide();
        await loadBillProjectsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.openBillStageForm = function(billId) {
    const form = document.getElementById('billStageForm');
    form.reset();
    document.getElementById('billStageBillId').value = billId;
    document.getElementById('billStage').value = 'committee_review';
    document.getElementById('billStageDate').value = localDateValue();
    new bootstrap.Modal(document.getElementById('billStageModal')).show();
};

window.saveBillStage = async function() {
    const form = document.getElementById('billStageForm');
    if (!form.reportValidity()) return;
    const billId = document.getElementById('billStageBillId').value;
    const payload = {
        stage: document.getElementById('billStage').value,
        stageDate: document.getElementById('billStageDate').value,
        note: document.getElementById('billStageNote').value.trim()
    };
    if (!payload.stageDate) {
        alert('يرجى تحديد تاريخ المرحلة.');
        return;
    }
    try {
        await parliamentApiRequest(`/bills/${billId}/stages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        bootstrap.Modal.getInstance(document.getElementById('billStageModal'))?.hide();
        await loadBillProjectsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

window.deleteBill = async function(billId) {
    const bill = billProjectsCache.find((item) => item.id === billId);
    if (!bill || !confirm(`هل تريد حذف مشروع القانون "${bill.title}" وسجل مراحله؟`)) return;
    try {
        await parliamentApiRequest(`/bills/${billId}`, { method: 'DELETE' });
        await loadBillProjectsAdmin();
    } catch (error) {
        alert(error.message);
    }
};

async function loadVotes() {
    const userRole = sessionStorage.getItem('userRole');
    const username = sessionStorage.getItem('username');

    const tableBody = document.getElementById('votesTableBody');
    const adminTable = document.getElementById('admin-votes-table');
    const userCards = document.getElementById('user-votes-cards');
    const createBtn = document.getElementById('btn-create-vote');
    const countElement = document.getElementById('total-votes-count');

    if (!tableBody && !userCards) return;
    let votes;
    try {
        const path = ['admin', 'editor'].includes(userRole) ? '/votes/manage' : '/votes';
        votes = await parliamentApiRequest(path);
    } catch (error) {
        const target = userRole === 'admin' || userRole === 'editor' ? tableBody : userCards;
        if (target) {
            target.innerHTML = `<div class="alert alert-danger">${escapeMemberText(error.message)}</div>`;
        }
        return;
    }
    votingSessionsCache = votes;

    if (countElement) countElement.innerText = votes.length;

    if (userRole === 'admin' || userRole === 'editor') {
        // عرض واجهة الإدارة
        if (adminTable) adminTable.classList.remove('d-none');
        if (userCards) userCards.classList.add('d-none');
        if (createBtn) createBtn.classList.remove('d-none');
        
        if (tableBody) {
            tableBody.innerHTML = '';
            votes.forEach(vote => {
                let statusBadge = vote.status === 'active' ? '<span class="badge bg-success">نشط</span>' : 
                                 (vote.status === 'closed' ? '<span class="badge bg-danger">مغلق</span>' : '<span class="badge bg-secondary">مسودة</span>');
                
                let actionsHtml = `
                    <button class="btn btn-sm btn-outline-info me-1" onclick="showVoteResults(${vote.id})" title="النتائج"><i class="fas fa-chart-bar"></i></button>
                    <button class="btn btn-sm btn-outline-primary me-1" onclick="editVote(${vote.id})"><i class="fas fa-edit"></i></button>
                    <button class="btn btn-sm btn-outline-danger" onclick="deleteVote(${vote.id})" title="حذف"><i class="fas fa-trash-alt"></i></button>
                `;
                tableBody.innerHTML += `<tr><td>${vote.id}</td><td>${escapeMemberText(vote.projectTitle || '')} — ${escapeMemberText(vote.title)}</td><td>${statusBadge}</td><td>${actionsHtml}</td></tr>`;
            });
        }
    } else {
        // عرض واجهة المستخدم (بطاقات)
        if (adminTable) adminTable.classList.add('d-none');
        if (userCards) userCards.classList.remove('d-none');
        if (createBtn) createBtn.classList.add('d-none');

        if (userCards) {
            userCards.innerHTML = '';
            if (userRole !== 'member') {
                userCards.innerHTML = '<div class="col-12"><div class="alert alert-info">التصويت متاح لأعضاء الجمعية الوطنية المسجلين فقط.</div></div>';
                return;
            }
            votes.filter(v => v.status !== 'draft').forEach(vote => {
                // التحقق من التصويت يدعم كلاً من النصوص والأجسام (للتوافق مع البيانات القديمة)
                const memberId = Number(sessionStorage.getItem('memberId'));
                const hasVoted = vote.voters?.some(v =>
                    (Number.isInteger(memberId) && Number(v.memberId) === memberId)
                    || v.name === username
                );
                const isClosed = !vote.isOpen;

                let footerContent = '';
                if (isClosed) {
                    footerContent = vote.status === 'closed'
                        ? `<button class="btn btn-info btn-sm w-100" onclick="showVoteResults(${vote.id})">عرض النتائج النهائية</button>`
                        : '<div class="alert alert-secondary py-1 mb-0 text-center small">جلسة التصويت غير مفتوحة حالياً.</div>';
                } else if (hasVoted) {
                    footerContent = `<div class="alert alert-success py-1 mb-0 text-center small">تم استلام صوتك بنجاح ✅</div>`;
                } else {
                    footerContent = `
                        <div class="btn-group w-100">
                            <button class="btn btn-outline-success btn-sm" onclick="castVote(${vote.id}, 'yes')">موافق</button>
                            <button class="btn btn-outline-danger btn-sm" onclick="castVote(${vote.id}, 'no')">معارض</button>
                            <button class="btn btn-outline-secondary btn-sm" onclick="castVote(${vote.id}, 'abstain')">ممتنع</button>
                        </div>`;
                }

                userCards.innerHTML += `
                    <div class="col-md-6">
                        <div class="card shadow-sm border-0 h-100">
                            <div class="card-body">
                                <h5 class="card-title fw-bold text-primary">${escapeMemberText(vote.projectTitle || '')}</h5>
                                <h6 class="card-subtitle mb-2">${escapeMemberText(vote.title)}</h6>
                                <p class="card-text text-muted small" style="min-height: 50px;">${escapeMemberText(vote.description.substring(0, 150))}${vote.description.length > 150 ? '...' : ''}</p>
                                ${footerContent}
                            </div>
                        </div>
                    </div>`;
            });
        }
    }
}

window.castVote = async function(voteId, option) {
    if (sessionStorage.getItem('userRole') !== 'member') {
        return alert("التصويت متاح لأعضاء الجمعية الوطنية المسجلين فقط.");
    }
    if (!['yes', 'no', 'abstain'].includes(option)) return;
    currentVoteReview = { voteId, option };
    const modalEl = document.getElementById('voterFaceAuthModal');
    const verifyModal = new bootstrap.Modal(modalEl);
    verifyModal.show();
    await verifyVoterFace(voteId, option);
};

async function submitVotePhotoForReview() {
    const statusMsg = document.getElementById('voting-face-status');
    const photoInput = document.getElementById('voteReviewPhoto');
    const consent = document.getElementById('voteReviewConsent');
    if (!currentVoteReview || !photoInput?.files?.length) {
        statusMsg.innerText = 'اختر صورة واحدة للرفع.';
        statusMsg.className = 'alert alert-warning py-2';
        return;
    }
    if (!consent?.checked) {
        statusMsg.innerText = 'وافق على حفظ الصورة للمراجعة قبل الإرسال.';
        statusMsg.className = 'alert alert-warning py-2';
        return;
    }
    const imageFile = photoInput.files[0];
    if (imageFile.size > 8 * 1024 * 1024) {
        statusMsg.innerText = 'يجب ألا يتجاوز حجم الصورة 8 ميغابايت.';
        statusMsg.className = 'alert alert-danger py-2';
        return;
    }
    statusMsg.innerText = 'جارٍ إرسال الصورة والصوت المشروط للمراجعة...';
    statusMsg.className = 'alert alert-info py-2';
    try {
        const image = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = () => reject(new Error('تعذرت قراءة الصورة المحددة.'));
            reader.readAsDataURL(imageFile);
        });
        const result = await parliamentApiRequest(
            `/votes/${currentVoteReview.voteId}/submit-for-review`,
            {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    image,
                    choice: currentVoteReview.option,
                    consent: true
                })
            }
        );
        statusMsg.innerText = result.message || 'أُرسل الطلب للمراجعة؛ لن يُحتسب الصوت قبل الموافقة.';
        statusMsg.className = 'alert alert-success py-2 fw-bold';
        photoInput.value = '';
        consent.checked = false;
        window.setTimeout(() => {
            bootstrap.Modal.getInstance(document.getElementById('voterFaceAuthModal'))?.hide();
        }, 1800);
    } catch (error) {
        statusMsg.innerText = error.message || 'تعذر إرسال الصورة للمراجعة.';
        statusMsg.className = 'alert alert-danger py-2';
    }
}

document.getElementById('submitVoteReviewPhoto')?.addEventListener(
    'click',
    submitVotePhotoForReview
);
document.getElementById('voterFaceAuthModal')?.addEventListener(
    'hidden.bs.modal',
    () => {
        document.getElementById('voteReviewPhoto').value = '';
        document.getElementById('voteReviewConsent').checked = false;
        currentVoteReview = null;
    }
);

window.showVoteResults = function(voteId) {
    const vote = votingSessionsCache.find(v => v.id === voteId);
    if (!vote) return;

    document.getElementById('resultVoteTitle').innerText =
        `${vote.projectTitle || ''} — ${vote.title}`;
    const results = vote.results || { yes: 0, no: 0, abstain: 0 };
    const total = results.yes + results.no + results.abstain;
    document.getElementById('totalVotersCount').innerText = total;

    const getPercent = (val) => total === 0 ? 0 : Math.round((val / total) * 100);

    const container = document.getElementById('resultsStats');
    container.innerHTML = `
        <div class="mb-3">
            <div class="d-flex justify-content-between mb-1"><span>موافق (${results.yes})</span><span>${getPercent(results.yes)}%</span></div>
            <div class="progress"><div class="progress-bar bg-success" style="width: ${getPercent(results.yes)}%"></div></div>
        </div>
        <div class="mb-3">
            <div class="d-flex justify-content-between mb-1"><span>معارض (${results.no})</span><span>${getPercent(results.no)}%</span></div>
            <div class="progress"><div class="progress-bar bg-danger" style="width: ${getPercent(results.no)}%"></div></div>
        </div>
        <div class="mb-3">
            <div class="d-flex justify-content-between mb-1"><span>ممتنع (${results.abstain})</span><span>${getPercent(results.abstain)}%</span></div>
            <div class="progress"><div class="progress-bar bg-secondary" style="width: ${getPercent(results.abstain)}%"></div></div>
        </div>
    `;

    new bootstrap.Modal(document.getElementById('voteResultsModal')).show();
};

window.saveVote = async function() {
    const userRole = sessionStorage.getItem('userRole');
    if (userRole !== 'admin' && userRole !== 'editor') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }

    const id = document.getElementById('voteId').value;
    const projectTitle = document.getElementById('voteProjectTitle').value.trim();
    const projectNumber = document.getElementById('voteProjectNumber').value.trim();
    const title = document.getElementById('voteTitle').value;
    const description = document.getElementById('voteDescription').value;
    const startDate = document.getElementById('voteStartDate').value;
    const endDate = document.getElementById('voteEndDate').value;
    const status = document.getElementById('voteStatus').value;

    if (!projectTitle || !title || !description || !startDate || !endDate) return alert("يرجى ملء كافة الحقول الأساسية");

    try {
        await parliamentApiRequest(id ? `/votes/${id}` : '/votes', {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                projectTitle,
                projectNumber,
                projectDescription: description,
                title,
                description,
                startDate,
                endDate,
                status
            })
        });
        bootstrap.Modal.getInstance(document.getElementById('addVoteModal'))?.hide();
        document.getElementById('voteForm').reset();
        document.getElementById('voteId').value = '';
        await loadVotes();
    } catch (error) {
        alert(error.message);
    }
};

window.editVote = function(id) {
    const userRole = sessionStorage.getItem('userRole');
    if (userRole !== 'admin' && userRole !== 'editor') {
        return;
    }
    const vote = votingSessionsCache.find(v => v.id === id);
    if (vote) {
        document.getElementById('voteId').value = vote.id;
        document.getElementById('voteProjectTitle').value = vote.projectTitle || '';
        document.getElementById('voteProjectNumber').value = vote.projectNumber || '';
        document.getElementById('voteTitle').value = vote.title;
        document.getElementById('voteDescription').value = vote.description;
        document.getElementById('voteStartDate').value = vote.startDate;
        document.getElementById('voteEndDate').value = vote.endDate;
        document.getElementById('voteStatus').value = vote.status;
        new bootstrap.Modal(document.getElementById('addVoteModal')).show();
    }
};

window.deleteVote = async function(id) {
    const userRole = sessionStorage.getItem('userRole');

    if (userRole !== 'admin' && userRole !== 'editor') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }

    const voteToDelete = votingSessionsCache.find(v => v.id === id);

    if (!confirm(`هل أنت متأكد من حذف جلسة التصويت: "${voteToDelete ? voteToDelete.title : id}"؟ يمكن القيام بذلك في أي وقت.`)) return;

    try {
        await parliamentApiRequest(`/votes/${id}`, { method: 'DELETE' });
        await loadVotes();
        if (userRole === 'admin') loadAdminLogs();
    } catch (error) {
        alert(error.message);
    }
};

// --- وظائف إدارة الرسائل ---

async function loadMessages(filterType = 'all') {
    const userRole = sessionStorage.getItem('userRole');
    const isEndUser = ['user', 'employee', 'member'].includes(userRole);
    const currentUsername = sessionStorage.getItem('username');
    let messages;
    if (userRole === 'admin') {
        try {
            centralMessagesCache = await parliamentApiRequest('/messages/manage');
            messages = centralMessagesCache;
        } catch (error) {
            console.error('تعذر تحميل الرسائل الواردة:', error);
            centralMessagesCache = [];
            const tableBody = document.getElementById('messagesTableBody');
            if (tableBody) {
                tableBody.innerHTML = `<tr><td colspan="7" class="text-center text-danger py-3">${escapeMemberText(error.message || 'تعذر تحميل الرسائل.')}</td></tr>`;
            }
            return;
        }
    } else {
        messages = getData('contactMessages', []);
    }

    const tableBodyId = isEndUser ? 'userMessagesTableBody' : 'messagesTableBody';
    const tableBody = document.getElementById(tableBodyId);
    const countElement = document.getElementById('total-messages-count');

    let filteredMessages = isEndUser
        ? messages.filter(msg => msg.senderUsername === currentUsername)
        : [...messages];

    if (countElement) countElement.innerText = filteredMessages.length;

    if (filterType !== 'all') {
        filteredMessages = filteredMessages.filter(msg => msg.type === filterType);
    }

    if (tableBody) {
        tableBody.innerHTML = '';
        if (filteredMessages.length === 0) {
            const messageText = filterType === 'all' ? 'لا توجد رسائل' : 'لا توجد نتائج لهذا الفلتر.';
            tableBody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">${messageText}</td></tr>`;
            return;
        }

        filteredMessages.forEach((msg) => {
            let typeBadge = '<span class="badge bg-secondary">عام</span>';
            if (msg.type === 'suggestion') typeBadge = '<span class="badge bg-success">اقتراح</span>';
            else if (msg.type === 'complaint') typeBadge = '<span class="badge bg-danger">شكوى</span>';
            else if (msg.type === 'inquiry') typeBadge = '<span class="badge bg-info text-dark">استفسار</span>';

            // منطق عرض الحالة (Status)
            let statusHtml = '';
            const status = msg.status || 'pending';

            if (isEndUser) {
                const statusLabels = { 'pending': 'قيد الانتظار', 'processing': 'قيد المعالجة', 'replied': 'تم الرد' };
                const statusColors = { 'pending': 'bg-warning text-dark', 'processing': 'bg-info text-dark', 'replied': 'bg-success' };
                statusHtml = `<span class="badge ${statusColors[status] || 'bg-secondary'}">${statusLabels[status] || 'غير معروفة'}</span>`;
            } else {
                statusHtml = `
                    <select class="form-select form-select-sm" onchange="updateMessageStatus(${msg.id}, this.value)">
                        <option value="pending" ${status === 'pending' ? 'selected' : ''}>قيد الانتظار</option>
                        <option value="processing" ${status === 'processing' ? 'selected' : ''}>قيد المعالجة</option>
                        <option value="replied" ${status === 'replied' ? 'selected' : ''}>تم الرد</option>
                    </select>
                `;
            }

            const replyAddress = msg.email.split('@').map(encodeURIComponent).join('@');
            const replyLink = `mailto:${replyAddress}?subject=${encodeURIComponent(`Re: ${msg.subject}`)}`;
            let actionsHtml = `<a href="${escapeMemberText(replyLink)}" class="btn btn-sm btn-outline-success me-1" title="رد على الرسالة"><i class="fas fa-reply"></i></a>`;
            if (userRole === 'admin') {
                actionsHtml += ` <button class="btn btn-sm btn-outline-danger" onclick="deleteMessage(${msg.id})" title="حذف الرسالة"><i class="fas fa-trash-alt"></i></button>`;
            }

            let row = '';
            if (isEndUser) {
                row = `<tr><td>${escapeMemberText(msg.date)}</td><td>${typeBadge}</td><td>${escapeMemberText(msg.subject)}</td><td>${statusHtml}</td></tr>`;
            } else {
                row = `
                    <tr>
                        <td>${escapeMemberText(msg.date)}</td>
                        <td>${escapeMemberText(msg.name)}<br><small class="text-muted">${escapeMemberText(msg.email)}</small></td>
                        <td>${typeBadge}</td>
                        <td>${escapeMemberText(msg.subject)}</td>
                        <td>${statusHtml}</td>
                        <td><div style="max-width: 200px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="${escapeMemberText(msg.message)}">${escapeMemberText(msg.message)}</div></td>
                        <td class="text-nowrap">${actionsHtml}</td>
                    </tr>`;
            }
            tableBody.innerHTML += row;
        });
    }
}

// دالة تحديث حالة الرسالة
window.updateMessageStatus = async function(id, newStatus) {
    try {
        await parliamentApiRequest(`/messages/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: newStatus })
        });
        await loadMessages(currentMessageFilter);
    } catch (error) {
        alert(error.message);
        await loadMessages(currentMessageFilter);
    }
};

// دالة حفظ رسالة المستخدم من لوحة التحكم
window.saveUserRequest = function() {
    const name = document.getElementById('userContactName').value;
    const email = document.getElementById('userContactEmail').value;
    const type = document.getElementById('userContactType').value;
    const subject = document.getElementById('userContactSubject').value;
    const message = document.getElementById('userContactMessage').value;
    const currentUsername = sessionStorage.getItem('username');

    if (!subject || !message) {
        alert('يرجى ملء كافة الحقول المطلوبة.');
        return;
    }

    let messages = getData('contactMessages', []);
    messages.unshift({ 
        id: Date.now(), 
        date: new Date().toLocaleDateString('fr-CA'), 
        name, 
        email, 
        type, 
        subject, 
        message,
        senderUsername: currentUsername, // لتمييز صاحب الرسالة
        status: 'pending' // الحالة الافتراضية
    });
    saveData('contactMessages', messages);

    alert('تم إرسال طلبك بنجاح!');
    location.reload();
};

window.deleteMessage = function(id) {
    if (sessionStorage.getItem('userRole') !== 'admin') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }
    if(confirm('هل أنت متأكد من حذف هذه الرسالة؟')) {
        parliamentApiRequest(`/messages/${id}`, { method: 'DELETE' })
            .then(() => loadMessages(currentMessageFilter))
            .catch(error => alert(error.message));
    }
};

window.exportMessagesToCSV = function() {
    if (sessionStorage.getItem('userRole') !== 'admin') {
        alert('ليس لديك الصلاحية للقيام بهذا الإجراء.');
        return;
    }

    const messages = sessionStorage.getItem('userRole') === 'admin'
        ? centralMessagesCache
        : getData('contactMessages', []);
    
    // تطبيق الفلتر الحالي
    const filteredMessages = (currentMessageFilter === 'all')
        ? messages
        : messages.filter(msg => msg.type === currentMessageFilter);

    if (filteredMessages.length === 0) {
        alert('لا توجد رسائل لتصديرها.');
        return;
    }

    // تحويل قيم النوع إلى العربية
    const typeMap = {
        suggestion: 'اقتراح',
        complaint: 'شكوى',
        inquiry: 'استفسار',
        other: 'آخر'
    };

    const headers = ['ID', 'التاريخ', 'الاسم', 'البريد الإلكتروني', 'النوع', 'الموضوع', 'الرسالة'];
    const csvHeader = headers.join(',') + '\n';

    const csvRows = filteredMessages.map(msg => {
        return [ 
            msg.id, 
            formatCSVField(msg.date), 
            formatCSVField(msg.name), 
            formatCSVField(msg.email), 
            formatCSVField(typeMap[msg.type] || msg.type || 'عام'), 
            formatCSVField(msg.subject), 
            formatCSVField(msg.message) 
        ].join(',');
    }).join('\n');

    downloadCSV(csvHeader + csvRows, "parliament_messages.csv");
};
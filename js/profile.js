document.addEventListener('DOMContentLoaded', async () => {
    const form = document.getElementById('profileForm');
    const message = document.getElementById('profileMessage');
    const usernameInput = document.getElementById('profileUsername');
    const roleInput = document.getElementById('profileRole');
    const currentPasswordInput = document.getElementById('profileCurrentPassword');
    const newPasswordInput = document.getElementById('profileNewPassword');
    const confirmPasswordInput = document.getElementById('profileConfirmPassword');
    const avatarInput = document.getElementById('profileAvatar');
    const avatarPreview = document.getElementById('profileAvatarPreview');
    const avatarButton = document.getElementById('uploadProfileAvatar');
    const avatarMessage = document.getElementById('profileAvatarMessage');

    function showMessage(text, type) {
        message.textContent = text;
        message.className = `alert alert-${type} mt-3`;
        message.classList.remove('d-none');
    }

    try {
        const identity = await parliamentApiRequest('/auth/me');
        usernameInput.value = identity.username;
        roleInput.value = ({
            admin: 'مسؤول',
            editor: 'محرر',
            employee: 'موظف',
            member: 'عضو برلماني'
        })[identity.role] || 'حساب';
        if (identity.avatarUrl) {
            avatarPreview.src = `${PARLIAMENT_API_URL}${identity.avatarUrl}`;
            avatarPreview.classList.remove('d-none');
            sessionStorage.setItem('userImage', `${PARLIAMENT_API_URL}${identity.avatarUrl}`);
        }
    } catch (error) {
        showMessage(error.message || 'تعذر تحميل بيانات الحساب من الخادم.', 'danger');
        form.querySelector('button[type="submit"]').disabled = true;
        return;
    }

    avatarButton.addEventListener('click', async () => {
        const file = avatarInput.files[0];
        if (!file) {
            avatarMessage.className = 'small mt-2 text-danger';
            avatarMessage.textContent = 'اختر صورة أولاً.';
            return;
        }
        avatarButton.disabled = true;
        try {
            const formData = new FormData();
            formData.append('image', file);
            const result = await parliamentApiRequest('/auth/avatar', {
                method: 'POST',
                body: formData
            });
            const url = `${PARLIAMENT_API_URL}${result.avatarUrl}`;
            avatarPreview.src = url;
            avatarPreview.classList.remove('d-none');
            sessionStorage.setItem('userImage', url);
            avatarMessage.className = 'small mt-2 text-success';
            avatarMessage.textContent = 'تم حفظ صورة الحساب.';
        } catch (error) {
            avatarMessage.className = 'small mt-2 text-danger';
            avatarMessage.textContent = error.message || 'تعذر رفع صورة الحساب.';
        } finally {
            avatarButton.disabled = false;
        }
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        message.classList.add('d-none');
        if (newPasswordInput.value !== confirmPasswordInput.value) {
            showMessage('كلمتا المرور الجديدتان غير متطابقتين.', 'danger');
            return;
        }

        const submitButton = form.querySelector('button[type="submit"]');
        submitButton.disabled = true;
        try {
            const result = await parliamentApiRequest('/auth/change-password', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    currentPassword: currentPasswordInput.value,
                    newPassword: newPasswordInput.value
                })
            });
            showMessage(result.message, 'success');
            sessionStorage.removeItem('isLoggedIn');
            sessionStorage.removeItem('parliamentToken');
            sessionStorage.removeItem('userRole');
            sessionStorage.removeItem('username');
            sessionStorage.removeItem('memberId');
            setTimeout(() => window.location.replace('login.html'), 1500);
        } catch (error) {
            showMessage(error.message || 'تعذر تغيير كلمة المرور.', 'danger');
            submitButton.disabled = false;
        }
    });
});

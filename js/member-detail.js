// js/member-detail.js

document.addEventListener('DOMContentLoaded', async function() {
    const memberId = parseInt(getUrlParameter('id'));
    let member;
    try {
        const allMembers = await parliamentApiRequest('/members');
        member = allMembers.find(m => m.id === memberId);
    } catch (error) {
        document.querySelector('.member-info-card').innerHTML =
            `<div class="alert alert-danger text-center">${escapeMemberText(error.message)}</div>`;
        return;
    }

    if (member) {
        // تحديث عنوان الصفحة
        document.getElementById('memberDetailPageTitle').innerText = `${member.name} - الجمعية الوطنية التشادية`;

        // تحديث ترويسة الصفحة
        document.getElementById('memberNameHeader').innerText = member.name;
        document.getElementById('memberPositionHeader').innerText = member.position;

        // تحديث تفاصيل العضو في البطاقة
        document.getElementById('memberImage').src = resolveMemberImage(member.image);
        document.getElementById('memberImage').alt = `صورة ${member.name}`;
        document.getElementById('memberName').innerText = member.name;
        document.getElementById('memberPosition').innerText = member.position;
        document.getElementById('memberDistrict').innerText = `الدائرة الانتخابية: ${member.district}`;
        document.getElementById('memberBio').innerText = member.bio;
        const committeesList = document.getElementById('memberCommitteesList');
        const committees = Array.isArray(member.committees) ? member.committees : [];
        committeesList.replaceChildren();
        if (committees.length) {
            committees.forEach((committee) => {
                const item = document.createElement('li');
                item.textContent = committee;
                committeesList.append(item);
            });
        } else {
            const empty = document.createElement('li');
            empty.className = 'text-muted';
            empty.textContent = 'لا توجد بيانات لجان مسجلة لهذا العضو.';
            committeesList.append(empty);
        }

        try {
            const activity = await parliamentApiRequest(`/members/${member.id}/activity`);
            document.getElementById('memberVotingCount').textContent = window.SITE_LANGUAGE === 'fr'
                ? `${activity.votesParticipated} vote(s) sur ${activity.totalClosedVotes} clôturé(s).`
                : `شارك في ${activity.votesParticipated} من أصل ${activity.totalClosedVotes} تصويتات مغلقة.`;
            document.getElementById('memberVotingRate').textContent = window.SITE_LANGUAGE === 'fr'
                ? `Taux de participation : ${activity.participationRate} %`
                : `نسبة المشاركة: ${activity.participationRate}%`;
        } catch (error) {
            document.getElementById('memberVotingCount').textContent = error.message;
            document.getElementById('memberVotingRate').textContent = '';
        }

        // تحديث روابط التواصل الاجتماعي
        const socialLinksContainer = document.getElementById('memberSocialLinks');
        socialLinksContainer.innerHTML = ''; // مسح الروابط القديمة إن وجدت
        if (member.social) {
            if (member.social.twitter) {
                socialLinksContainer.innerHTML += `<a href="${escapeMemberText(safeMemberWebLink(member.social.twitter))}" target="_blank" rel="noopener noreferrer"><i class="fab fa-twitter"></i></a>`;
            }
            if (member.social.facebook) {
                socialLinksContainer.innerHTML += `<a href="${escapeMemberText(safeMemberWebLink(member.social.facebook))}" target="_blank" rel="noopener noreferrer"><i class="fab fa-facebook"></i></a>`;
            }
            if (member.social.email) {
                socialLinksContainer.innerHTML += `<a href="mailto:${escapeMemberText(member.social.email)}"><i class="fas fa-envelope"></i></a>`;
            }
        }
    } else {
        // في حال عدم العثور على العضو
        document.getElementById('memberDetailPageTitle').innerText = "عضو غير موجود";
        document.getElementById('memberNameHeader').innerText = "عضو غير موجود";
        document.getElementById('memberPositionHeader').innerText = "الرجاء التأكد من الرابط.";
        // يمكنك إخفاء أو مسح محتوى البطاقة أو عرض رسالة خطأ
        document.querySelector('.member-info-card').innerHTML = '<div class="alert alert-danger text-center">عذراً، لم يتم العثور على تفاصيل هذا العضو.</div>';
    }
});
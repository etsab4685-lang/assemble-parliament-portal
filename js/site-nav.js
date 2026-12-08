(() => {
    const navigationHost = document.querySelector('[data-site-navigation]');
    if (!navigationHost) return;

    const isHome = ['index.html', ''].includes(window.location.pathname.split('/').pop());
    navigationHost.innerHTML = `
        <nav class="navbar navbar-expand-lg navbar-dark fixed-top" aria-label="التنقل الرئيسي">
            <div class="container">
                <a class="navbar-brand" href="index.html">
                    <img src="img/assm.jpeg" alt="شعار الجمعية">
                </a>
                <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#siteNavbar"
                        aria-controls="siteNavbar" aria-expanded="false" aria-label="فتح قائمة التنقل">
                    <span class="navbar-toggler-icon"></span>
                </button>
                <div class="collapse navbar-collapse" id="siteNavbar">
                    <ul class="navbar-nav me-auto mb-2 mb-lg-0">
                        <li class="nav-item"><a class="nav-link${isHome ? ' active' : ''}"${isHome ? ' aria-current="page"' : ''} href="index.html#home">الرئيسية</a></li>
                        <li class="nav-item"><a class="nav-link" href="index.html#about">عن الجمعية</a></li>
                        <li class="nav-item"><a class="nav-link" href="index.html#services">بوابة الخدمات</a></li>
                        <li class="nav-item"><a class="nav-link" href="index.html#news">الأخبار</a></li>
                        <li class="nav-item"><a class="nav-link" href="index.html#contact">اتصل بنا</a></li>
                    </ul>
                    <a href="login.html" class="btn btn-outline-light">دخول الأعضاء</a>
                </div>
            </div>
        </nav>`;
})();

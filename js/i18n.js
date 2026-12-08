(function () {
    const translations = {
        'الجمعية الوطنية التشادية - الموقع الرسمي': 'Assemblée nationale du Tchad - Site officiel',
        'الموقع الرسمي للجمعية الوطنية التشادية': 'Site officiel de l’Assemblée nationale du Tchad',
        'أعضاء المجلس - الجمعية الوطنية التشادية': 'Membres de l’Assemblée - Assemblée nationale du Tchad',
        'تفاصيل العضو - الجمعية الوطنية التشادية': 'Profil du membre - Assemblée nationale du Tchad',
        'تفاصيل الخبر - الجمعية الوطنية': 'Détail de l’actualité - Assemblée nationale',
        'متابعة مشاريع القوانين - الجمعية الوطنية التشادية': 'Suivi des projets de loi - Assemblée nationale du Tchad',
        'جدول الجلسات - الجمعية الوطنية التشادية': 'Calendrier des séances - Assemblée nationale du Tchad',
        'مكتبة الوثائق البرلمانية - الجمعية الوطنية التشادية': 'Bibliothèque parlementaire - Assemblée nationale du Tchad',
        'مقترحات المواطنين - الجمعية الوطنية التشادية': 'Propositions citoyennes - Assemblée nationale du Tchad',
        'شاشة النتائج المباشرة - الجمعية الوطنية': 'Résultats des votes en direct - Assemblée nationale',
        'البحث الشامل - الجمعية الوطنية التشادية': 'Recherche globale - Assemblée nationale du Tchad',
        'استطلاعات الرأي - الجمعية الوطنية التشادية': 'Consultations publiques - Assemblée nationale du Tchad',
        'الإحصاءات البرلمانية - الجمعية الوطنية التشادية': 'Statistiques parlementaires - Assemblée nationale du Tchad',
        'متابعة عمل اللجان - الجمعية الوطنية التشادية': 'Suivi des commissions - Assemblée nationale du Tchad',
        'ملف مشروع القانون - الجمعية الوطنية التشادية': 'Dossier du projet de loi - Assemblée nationale du Tchad',
        'اللجان البرلمانية': 'Commissions parlementaires',
        'تعرّف على اختصاصات اللجان وأعضائها، وتابع اجتماعاتها وتقاريرها المنشورة.': 'Découvrez les compétences et les membres des commissions, ainsi que leurs réunions et rapports publiés.',
        'ملخص بيانات اللجان': 'Aperçu des commissions',
        'تصفية حسب نوع النشاط': 'Filtrer par type d’activité',
        'استكشف آخر المستجدات': 'Découvrir les dernières actualités',
        'الهيكل البرلماني': 'Structure parlementaire',
        'تعمل كل لجنة ضمن مجال تخصصها لدراسة القضايا ومشاريع القوانين.': 'Chaque commission examine les questions et projets de loi relevant de son domaine.',
        'آخر المستجدات': 'Dernières actualités',
        'عضوية في اللجان': 'Membres des commissions',
        'مستجد منشور': 'Actualités publiées',
        'لا توجد أسماء أعضاء مسجلة لهذه اللجنة.': 'Aucun membre enregistré pour cette commission.',
        'كل الأنشطة': 'Toutes les activités',
        'الاجتماعات': 'Réunions',
        'التقارير': 'Rapports',
        'أعضاء اللجنة (': 'Membres (',
        'لا توجد مستجدات منشورة': 'Aucune actualité publiée',
        'ستظهر هنا الاجتماعات والتقارير عند نشرها.': 'Les réunions et rapports apparaîtront ici après leur publication.',
        'عرض الوثيقة': 'Consulter le document',
        'إضافة مستجد للجنة': 'Ajouter une actualité à une commission',
        'نشر اجتماع أو تقرير': 'Publier une réunion ou un rapport',
        'للمحررين والمسؤولين': 'Pour les éditeurs et administrateurs',
        'الجمعية الوطنية التشادية': 'Assemblée nationale du Tchad',
        'الجمعية الوطنية': 'Assemblée nationale',
        'بوابة المواطن إلى العمل البرلماني': 'Le portail citoyen de l’activité parlementaire',
        'الرئيسية': 'Accueil',
        'التنقل الرئيسي': 'Navigation principale',
        'فتح قائمة التنقل': 'Ouvrir le menu de navigation',
        'الخدمات': 'Services',
        'بوابة الخدمات': 'Services',
        'العمل البرلماني': 'Activité parlementaire',
        'الخدمات والمشاركة': 'Services et participation',
        'بوابة الخدمات البرلمانية': 'Portail des services parlementaires',
        'كل ما تحتاجه في مكان واحد، منظماً حسب موضوعه.': 'Tout ce dont vous avez besoin, regroupé par thème.',
        'المؤسسة وأعضاؤها': 'L’institution et ses membres',
        'تعرّف على ممثلي الشعب واللجان البرلمانية وأنشطتها.': 'Découvrez les représentants du peuple, les commissions et leurs activités.',
        'دليل الأعضاء': 'Annuaire des membres',
        'أعمال اللجان': 'Activités des commissions',
        'التشريع والرقابة': 'Législation et contrôle',
        'تابع مشاريع القوانين والجلسات والوثائق والنتائج المنشورة.': 'Suivez les projets de loi, les séances, les documents et les résultats publiés.',
        'الوثائق': 'Documents',
        'مشاركة المواطنين': 'Participation citoyenne',
        'أرسل مقترحاً، شارك في الاستطلاعات، أو ابحث في محتوى الموقع.': 'Soumettez une proposition, participez aux consultations ou recherchez sur le site.',
        'عرض نتائج التصويت المباشرة': 'Voir les résultats des votes en direct',
        'الأعضاء': 'Membres',
        'عن الجمعية': 'À propos de l’Assemblée',
        'عن المجلس': 'À propos de l’Assemblée',
        'المهام': 'Missions',
        'مهام المجلس': 'Missions de l’Assemblée',
        'اللجان': 'Commissions',
        'عمل اللجان': 'Activités des commissions',
        'متابعة عمل اللجان البرلمانية': 'Suivi des commissions parlementaires',
        'اختصاصات اللجان وأعضاؤها واجتماعاتها وتقاريرها المنشورة.': 'Compétences, membres, réunions et rapports publiés des commissions.',
        'اللجان واختصاصاتها': 'Commissions et compétences',
        'الاجتماعات والتقارير': 'Réunions et rapports',
        'جميع اللجان': 'Toutes les commissions',
        'تصفية حسب اللجنة': 'Filtrer par commission',
        'جارٍ تحميل أنشطة اللجان...': 'Chargement des activités des commissions…',
        'نشر اجتماع أو تقرير لجنة': 'Publier une réunion ou un rapport de commission',
        'هذه الأداة متاحة للمحررين والمسؤولين المسجلين.': 'Cet outil est réservé aux éditeurs et administrateurs connectés.',
        'اللجنة': 'Commission',
        'نوع المنشور': 'Type de publication',
        'اجتماع': 'Réunion',
        'تقرير': 'Rapport',
        'العنوان': 'Titre',
        'التاريخ': 'Date',
        'التفاصيل': 'Détails',
        'رابط الوثيقة (HTTPS، اختياري)': 'Lien du document (HTTPS, facultatif)',
        'نشر': 'Publier',
        'ملف مشروع القانون': 'Dossier du projet de loi',
        'نبذة عن المشروع': 'Résumé du projet',
        'مراحل المشروع وتواريخها': 'Étapes et dates du projet',
        'النسخ السابقة والتعديلات': 'Versions précédentes et amendements',
        'نتيجة التصويت المرتبطة': 'Résultat du vote associé',
        'انتقل إلى المحتوى الرئيسي': 'Aller au contenu principal',
        'تنبيهات برلمانية مخصصة عبر واتساب': 'Alertes parlementaires personnalisées sur WhatsApp',
        'اختر الموضوعات واللجان التي تهمك لتصلك مستجداتها. أدخل الرقم بالصيغة الدولية، مثل ‎+235XXXXXXXX.': 'Choisissez les sujets et commissions qui vous intéressent pour recevoir leurs actualités. Saisissez votre numéro au format international, par exemple +235XXXXXXXX.',
        'مشاريع القوانين ومراحلها': 'Projets de loi et étapes',
        'أخبار اللجان': 'Actualités des commissions',
        'اختر اللجان (اتركها دون تحديد لتلقي أخبار جميع اللجان)': 'Choisissez les commissions (ne rien sélectionner pour recevoir toutes les actualités)',
        'مشاريع القوانين': 'Projets de loi',
        'جدول الجلسات': 'Calendrier des séances',
        'مكتبة الوثائق': 'Bibliothèque documentaire',
        'الأخبار': 'Actualités',
        'أخبار البرلمان': 'Actualités parlementaires',
        'مقترحات التطوير': 'Suggestions d’amélioration',
        'معرض الصور': 'Galerie photos',
        'مكتبة الصور': 'Galerie photos',
        'اتصل بنا': 'Contact',
        'دخول الأعضاء': 'Connexion des membres',
        'نتائج التصويت': 'Résultats des votes',
        'نتائج التصويت (مباشر)': 'Résultats des votes (en direct)',
        'اكتشف المزيد': 'En savoir plus',
        'انتقل إلى قسم عن الجمعية': 'Aller à la section À propos',
        'اكتشف دور الجمعية': 'Découvrir le rôle de l’Assemblée',
        'تابع أخبار البرلمان': 'Suivre les actualités parlementaires',
        'من صوت الشعب إلى صناعة القرار': 'De la voix du peuple à la décision',
        'تعرّف على مهام الجمعية الوطنية، واكتشف اللجان وأحدث أخبار المؤسسة التشريعية.': 'Découvrez les missions de l’Assemblée nationale, ses commissions et les dernières actualités de l’institution législative.',
        'انجمينا · تشاد': 'N’Djamena · Tchad',
        'عن الجمعية الوطنية': 'À propos de l’Assemblée nationale',
        'الجمعية الوطنية هي الهيئة التشريعية التي تمثل المواطنين وتضطلع بمهام التشريع والرقابة.': 'L’Assemblée nationale est l’organe législatif qui représente les citoyens et exerce des missions législatives et de contrôle.',
        'تعمل الجمعية على مناقشة القوانين والسياسات العامة، ومتابعة أداء الحكومة، وتمثيل تطلعات المواطنين عبر ممثليهم المنتخبين.': 'L’Assemblée débat des lois et des politiques publiques, contrôle l’action du gouvernement et représente les aspirations des citoyens par l’intermédiaire de leurs élus.',
        'تعرّف على الأعضاء': 'Découvrir les membres',
        'مهام الجمعية': 'Missions de l’Assemblée',
        'أدوار أساسية لخدمة المواطنين وتعزيز العمل المؤسسي.': 'Des missions essentielles au service des citoyens et au renforcement des institutions.',
        'التشريع': 'Législation',
        'مناقشة مشاريع القوانين ودراستها وإقرار التشريعات.': 'Examiner, débattre et adopter les projets de loi.',
        'الرقابة': 'Contrôle',
        'متابعة السياسات العامة وأعمال الحكومة ومناقشتها.': 'Contrôler et débattre des politiques publiques et de l’action gouvernementale.',
        'التمثيل': 'Représentation',
        'تمثيل المواطنين والدوائر الانتخابية داخل المؤسسة التشريعية.': 'Représenter les citoyens et les circonscriptions au sein de l’institution législative.',
        'اللجان البرلمانية': 'Commissions parlementaires',
        'تسهم اللجان في دراسة الموضوعات ومشاريع القوانين بحسب اختصاصاتها.': 'Les commissions examinent les sujets et les projets de loi relevant de leurs compétences.',
        'لجنة الشؤون الدستورية والقانونية': 'Commission des affaires constitutionnelles et juridiques',
        'تختص بدراسة القوانين والتشريعات والتعديلات الدستورية.': 'Elle est chargée d’examiner les lois, les textes législatifs et les révisions constitutionnelles.',
        'لجنة المالية والميزانية': 'Commission des finances et du budget',
        'تراقب الميزانية العامة للدولة وتدرس القوانين المالية.': 'Elle contrôle le budget général de l’État et examine les lois financières.',
        'لجنة الشؤون الخارجية والتعاون الدولي': 'Commission des affaires étrangères et de la coopération internationale',
        'تتابع العلاقات الدولية والاتفاقيات والمعاهدات الخارجية.': 'Elle suit les relations internationales, les accords et les traités.',
        'لجنة الدفاع والأمن': 'Commission de la défense et de la sécurité',
        'تختص بالقضايا المتعلقة بالدفاع الوطني والأمن العام.': 'Elle traite des questions de défense nationale et de sécurité publique.',
        'آخر الأخبار والأنشطة المنشورة.': 'Dernières actualités et activités publiées.',
        'كل الأخبار': 'Toutes les actualités',
        'جميع الحقوق محفوظة © 2024 الجمعية الوطنية التشادية': 'Tous droits réservés © 2024 Assemblée nationale du Tchad',
        'جميع الحقوق محفوظة © 2023 الجمعية الوطنية التشادية': 'Tous droits réservés © 2023 Assemblée nationale du Tchad',
        'الجلسة العامة: المصادقة على مشاريع قوانين تنموية': 'Séance plénière : adoption de projets de loi pour le développement',
        'عقدت الجمعية الوطنية جلسة علنية برئاسة الدكتور علي كولوتو تشايمي، حيث تمت المصادقة على حزمة من القرارات التي تهدف إلى تعزيز البنية التحتية والتحول الرقمي في الإدارة العمومية.': 'L’Assemblée nationale a tenu une séance publique présidée par le Dr Ali Kolotou Tchaïmi. Plusieurs décisions visant à renforcer les infrastructures et la transformation numérique de l’administration publique ont été adoptées.',
        'قرار الجمعية بشأن تنظيم الدورة البرلمانية العادية': 'Décision de l’Assemblée sur l’organisation de la session parlementaire ordinaire',
        'أصدر مكتب الجمعية الوطنية قراراً يحدد جدول أعمال الدورة البرلمانية الحالية، مع التركيز على مراجعة قانون المالية وتحديث التشريعات الاقتصادية.': 'Le Bureau de l’Assemblée nationale a fixé l’ordre du jour de la session parlementaire actuelle, en mettant l’accent sur l’examen de la loi de finances et la modernisation de la législation économique.',
        'المصادقة على مشروع الدستور الجديد': 'Adoption du projet de nouvelle Constitution',
        'صادق أعضاء المجلس الوطني الانتقالي بأغلبية ساحقة على مشروع الدستور الجديد، مما يمهد الطريق لإجراء استفتاء شعبي والعودة إلى النظام الدستوري.': 'Les membres du Conseil national de transition ont adopté à une large majorité le projet de nouvelle Constitution, ouvrant la voie à un référendum populaire et au rétablissement de l’ordre constitutionnel.',
        'مناقشة قانون الانتخابات الجديد': 'Examen de la nouvelle loi électorale',
        'بدأت اللجنة القانونية في البرلمان دراسة مشروع قانون الانتخابات الجديد، الذي يهدف إلى ضمان نزاهة وشفافية الاستحقاقات الانتخابية القادمة.': 'La commission juridique du Parlement a commencé l’examen du projet de nouvelle loi électorale, qui vise à garantir l’intégrité et la transparence des prochaines élections.',
        'جلسة استماع لوزير الطاقة': 'Audition du ministre de l’Énergie',
        'عقد البرلمان جلسة استماع لوزير الطاقة لمناقشة خطط الحكومة لحل أزمة الكهرباء وتطوير مشاريع الطاقة المتجددة في البلاد.': 'Le Parlement a auditionné le ministre de l’Énergie afin de discuter des plans du gouvernement pour résoudre la crise de l’électricité et développer les énergies renouvelables dans le pays.',
        'مناقشة قانون التحول الرقمي في الإدارة الحكومية': 'Examen de la loi sur la transformation numérique de l’administration',
        'بدأت لجنة التكنولوجيا والابتكار في البرلمان سلسلة من الجلسات لمناقشة مشروع قانون التحول الرقمي، الذي يهدف إلى تحديث الخدمات الحكومية وتسهيل الإجراءات على المواطنين والشركات.': 'La commission parlementaire de la technologie et de l’innovation a entamé une série de séances consacrées au projet de loi sur la transformation numérique, visant à moderniser les services publics et à simplifier les démarches des citoyens et des entreprises.',
        'إطلاق منصة الرقابة الشعبية الإلكترونية': 'Lancement d’une plateforme numérique de contrôle citoyen',
        'أعلنت الجمعية الوطنية عن إطلاق منصة إلكترونية جديدة تتيح للمواطنين متابعة أداء النواب وتقديم مقترحاتهم وشكاويهم مباشرة، في خطوة لتعزيز الشفافية والمشاركة المجتمعية.': 'L’Assemblée nationale a annoncé le lancement d’une nouvelle plateforme permettant aux citoyens de suivre l’activité des députés et de soumettre directement leurs propositions et réclamations, renforçant ainsi la transparence et la participation citoyenne.',
        'البرلمان يقر خطة التنمية المستدامة 2030': 'Le Parlement adopte le plan de développement durable 2030',
        'في جلسة تاريخية، صادقت الجمعية الوطنية على الخطة الوطنية للتنمية المستدامة التي تهدف إلى تحقيق نقلة نوعية في مجالات التعليم والصحة والبنية التحتية بحلول عام 2030.': 'Lors d’une séance historique, l’Assemblée nationale a adopté le plan national de développement durable, qui vise à transformer l’éducation, la santé et les infrastructures d’ici 2030.',
        'جلسة علنية لمناقشة الميزانية': 'Séance publique consacrée à l’examen du budget',
        'عقدت الجمعية الوطنية اليوم جلسة علنية لمناقشة مشروع قانون المالية للسنة الجديدة، بحضور عدد كبير من النواب والوزراء. تركزت المناقشات حول أولويات الإنفاق الحكومي وتوزيع الموارد.': 'L’Assemblée nationale a tenu aujourd’hui une séance publique consacrée au projet de loi de finances pour la nouvelle année, en présence de nombreux députés et ministres. Les débats ont porté sur les priorités des dépenses publiques et la répartition des ressources.',
        'رئيس الجمعية يستقبل وفداً دولياً': 'Le président de l’Assemblée reçoit une délégation internationale',
        'استقبل رئيس الجمعية الوطنية وفداً من الاتحاد الأفريقي لبحث سبل التعاون المشترك وتعزيز العلاقات البرلمانية بين تشاد ودول القارة.': 'Le président de l’Assemblée nationale a reçu une délégation de l’Union africaine afin d’examiner les possibilités de coopération et de renforcer les relations parlementaires entre le Tchad et les pays du continent.',
        'المصادقة على قانون الاستثمار': 'Adoption de la loi sur l’investissement',
        'وافق النواب بالأغلبية على مشروع قانون الاستثمار الجديد لتشجيع الاقتصاد الوطني وجذب الاستثمارات الأجنبية، مما يعزز فرص العمل والتنمية.': 'Les députés ont adopté à la majorité le projet de loi sur l’investissement afin de stimuler l’économie nationale et d’attirer les investissements étrangers, favorisant ainsi l’emploi et le développement.',
        'ورشة عمل حول التشريع البيئي': 'Atelier sur la législation environnementale',
        'نظمت الجمعية الوطنية ورشة عمل متخصصة لمناقشة التحديات البيئية في تشاد وسبل تطوير التشريعات لحماية البيئة والموارد الطبيعية.': 'L’Assemblée nationale a organisé un atelier consacré aux défis environnementaux au Tchad et à l’évolution de la législation pour protéger l’environnement et les ressources naturelles.',
        'زيارة تفقدية لمشاريع التنمية': 'Visite de suivi de projets de développement',
        'قام وفد برلماني بزيارة ميدانية لعدد من مشاريع التنمية في المناطق الريفية للاطلاع على سير العمل والاستماع لمطالب المواطنين.': 'Une délégation parlementaire s’est rendue sur plusieurs projets de développement en milieu rural afin d’en suivre l’avancement et d’écouter les demandes des citoyens.',
        'آخر منشورات الجمعية على فيسبوك': 'Dernières publications de l’Assemblée sur Facebook',
        'تابع أحدث أخبار وأنشطة الجمعية من صفحتها الرسمية.': 'Suivez les dernières actualités et activités de l’Assemblée sur sa page officielle.',
        'آخر منشورات الجمعية الوطنية التشادية على فيسبوك': 'Dernières publications de l’Assemblée nationale du Tchad sur Facebook',
        'زيارة صفحة الجمعية على فيسبوك': 'Visiter la page Facebook de l’Assemblée',
        'أفكار للمستقبل': 'Idées pour l’avenir',
        'مقترحات لتطوير المنصة': 'Suggestions pour améliorer la plateforme',
        'تابع مشاريع القوانين ومواعيد الجلسات المنشورة، واكتشف مقترحات مستقبلية أخرى لتعزيز الشفافية وتسهيل وصول المواطنين إلى أعمال الجمعية.': 'Suivez les projets de loi et les dates des séances, et découvrez d’autres idées pour renforcer la transparence et faciliter l’accès des citoyens aux travaux de l’Assemblée.',
        'متابعة مشاريع القوانين': 'Suivi des projets de loi',
        'تابع المراحل والتواريخ والنسخ المنشورة والتعديلات ونتيجة التصويت المرتبطة بكل مشروع.': 'Suivez les étapes, les dates, les versions publiées, les amendements et le résultat du vote associé à chaque projet.',
        'عرض مشاريع القوانين': 'Voir les projets de loi',
        'جدول الجلسات والتنبيهات': 'Calendrier des séances et rappels',
        'اطلع على المواعيد والبث المباشر، ثم ارجع إلى التسجيل وملخص الجلسة ومحضرها بعد انعقادها.': 'Consultez le calendrier et le direct, puis retrouvez l’enregistrement, le résumé et le procès-verbal après la séance.',
        'عرض جدول الجلسات': 'Voir le calendrier des séances',
        'تفاصيل نتائج التصويت': 'Détails des résultats des votes',
        'اطلع على تفاصيل التصويتات المغلقة، وفترة التصويت، وعدد الأصوات المؤيدة والمعارضة والممتنعة.': 'Consultez les votes clôturés, leur période ainsi que le nombre de voix favorables, défavorables et d’abstentions.',
        'عرض النتائج النهائية': 'Voir les résultats définitifs',
        'متابعة مقترحات المواطنين': 'Suivi des propositions citoyennes',
        'أرسل مقترحك، أو اشترك بتنبيهات واتساب لمشاريع القوانين والجلسات واللجان التي تهمك.': 'Envoyez une proposition ou abonnez-vous aux alertes WhatsApp sur les projets de loi, les séances et les commissions qui vous intéressent.',
        'إرسال مقترح أو ضبط التنبيهات': 'Envoyer une proposition ou configurer les alertes',
        'مكتبة الوثائق البرلمانية': 'Bibliothèque des documents parlementaires',
        'تصفح محاضر الجلسات ومشاريع القوانين والتقارير المنشورة، وابحث عنها ونزّلها.': 'Consultez, recherchez et téléchargez les procès-verbaux, projets de loi et rapports publiés.',
        'تصفح مكتبة الوثائق': 'Consulter la bibliothèque',
        'متابعة عمل اللجان': 'Suivi des commissions',
        'تعرّف على اختصاص كل لجنة وأعضائها، وتابع اجتماعاتها وتقاريرها المنشورة.': 'Découvrez les compétences et les membres de chaque commission, ainsi que ses réunions et rapports publiés.',
        'عرض أنشطة اللجان': 'Voir les activités des commissions',
        'بيانات برلمانية مفتوحة': 'Données parlementaires ouvertes',
        'نزّل جداول الجلسات ومشاريع القوانين ونتائج التصويت بصيغة CSV أو اطبع تقرير PDF.': 'Téléchargez les calendriers, projets de loi et résultats des votes en CSV, ou imprimez un rapport PDF.',
        'استعراض الإحصاءات وتنزيل البيانات': 'Consulter les statistiques et télécharger les données',
        'تنبيهات برلمانية مخصصة عبر واتساب': 'Alertes parlementaires personnalisées sur WhatsApp',
        'إشعارات الجلسات والوثائق عبر واتساب': 'Alertes des séances et documents sur WhatsApp',
        'تم حفظ اشتراكك. تُرسل التنبيهات عند تفعيل تكامل واتساب على الخادم.': 'Votre abonnement est enregistré. Les alertes seront envoyées lorsque WhatsApp sera configuré sur le serveur.',
        'تم إلغاء اشتراكك.': 'Votre abonnement a été annulé.',
        'شاركنا اقتراحك': 'Partagez votre suggestion',
        'مشاهد من تشاد ومقر الجمعية الوطنية.': 'Images du Tchad et du siège de l’Assemblée nationale.',
        'العلاقات البرلمانية': 'Relations parlementaires',
        'روابط إلى مؤسسات برلمانية إقليمية ودولية.': 'Liens vers des institutions parlementaires régionales et internationales.',
        'البرلمان الأفريقي': 'Parlement panafricain',
        'الاتحاد البرلماني الدولي': 'Union interparlementaire',
        'اتحاد مجالس الدول الأعضاء في منظمة التعاون الإسلامي': 'Union des Conseils des États membres de l’Organisation de la coopération islamique',
        'اتحاد مجالس التعاون الإسلامي': 'Union des Conseils de l’OCI',
        'مبنى الجمعية الوطنية': 'Bâtiment de l’Assemblée nationale',
        'صورة من أنشطة الجمعية': 'Photo des activités de l’Assemblée',
        'أرشيف صور الجمعية': 'Archives photos de l’Assemblée',
        'موقع الجمعية': 'Adresse de l’Assemblée',
        'عرض الموقع على الخريطة': 'Voir l’adresse sur la carte',
        'أرسل استفسارك أو رسالتك إلى الجمعية.': 'Envoyez votre question ou votre message à l’Assemblée.',
        'الاسم': 'Nom',
        'البريد الإلكتروني': 'Adresse e-mail',
        'نوع الرسالة': 'Type de message',
        'استفسار': 'Question',
        'اقتراح': 'Suggestion',
        'أخرى': 'Autre',
        'الموضوع': 'Objet',
        'الرسالة': 'Message',
        'إرسال الرسالة': 'Envoyer le message',
        'جميع الحقوق محفوظة © الجمعية الوطنية التشادية': 'Tous droits réservés © Assemblée nationale du Tchad',
        '2024 الجمعية الوطنية التشادية. جميع الحقوق محفوظة.': '2024 Assemblée nationale du Tchad. Tous droits réservés.',
        '2024 الجمعية الوطنية التشادية': '2024 Assemblée nationale du Tchad',
        'الجمعية الوطنية التشادية، انجمينا': 'Assemblée nationale du Tchad, N’Djamena',
        'ابحث عن عضو بالاسم أو الدائرة...': 'Rechercher un membre par nom ou circonscription…',
        'جاري التحميل...': 'Chargement…',
        'لم يتم العثور على أعضاء يطابقون بحثك.': 'Aucun membre ne correspond à votre recherche.',
        'عرض التفاصيل': 'Voir le profil',
        'أعضاء الجمعية الوطنية': 'Membres de l’Assemblée nationale',
        'تعرف على ممثلي الشعب في الدورة التشريعية الحالية': 'Découvrez les représentants du peuple pour la législature en cours.',
        'تفاصيل العضو': 'Profil du membre',
        'شعار الجمعية': 'Logo de l’Assemblée',
        'الدائرة الانتخابية:': 'Circonscription :',
        'عضو غير موجود': 'Membre introuvable',
        'الرجاء التأكد من الرابط.': 'Veuillez vérifier le lien.',
        'عذراً، لم يتم العثور على تفاصيل هذا العضو.': 'Désolé, le profil de ce membre est introuvable.',
        'تعذر تحميل بيانات العضو.': 'Impossible de charger les informations du membre.',
        'تعذر الاتصال بالخادم لتحميل مشاريع القوانين. يرجى المحاولة لاحقًا.': 'Impossible de contacter le serveur pour charger les projets de loi. Veuillez réessayer plus tard.',
        'لا توجد مشاريع قوانين منشورة للمتابعة حاليًا.': 'Aucun projet de loi à suivre n’est publié pour le moment.',
        'تقديم المشروع': 'Dépôt du projet',
        'دراسة اللجنة المختصة': 'Examen par la commission compétente',
        'المناقشة في الجلسة العامة': 'Débat en séance plénière',
        'التصويت': 'Vote',
        'تمت المصادقة': 'Adopté',
        'لم تتم المصادقة': 'Rejeté',
        'سحب المشروع': 'Projet retiré',
        'مرحلة غير محددة': 'Étape non précisée',
        'رقم المشروع:': 'Numéro du projet :',
        'سجل المراحل': 'Historique des étapes',
        'لم يتم تسجيل مراحل لهذا المشروع بعد.': 'Aucune étape n’a encore été enregistrée pour ce projet.',
        'تابع مراحل كل مشروع قانون من تقديمه وحتى صدور القرار النهائي.': 'Suivez chaque projet de loi, de son dépôt jusqu’à la décision finale.',
        'جاري تحميل مشاريع القوانين...': 'Chargement des projets de loi…',
        'مواعيد الجلسات والفعاليات البرلمانية القادمة.': 'Dates des prochaines séances et activités parlementaires.',
        'جاري تحميل جدول الجلسات...': 'Chargement du calendrier des séances…',
        'لا توجد جلسات مجدولة حاليًا.': 'Aucune séance n’est programmée pour le moment.',
        'تعذر الاتصال بالخادم لتحميل جدول الجلسات. يرجى المحاولة لاحقًا.': 'Impossible de contacter le serveur pour charger le calendrier des séances. Veuillez réessayer plus tard.',
        'انتهت': 'Terminée',
        'تذكير: توجد جلسة خلال الـ24 ساعة القادمة': 'Rappel : une séance aura lieu dans les prochaines 24 heures.',
        'تذكير: توجد جلسات خلال الـ24 ساعة القادمة': 'Rappel : des séances auront lieu dans les prochaines 24 heures.',
        'مكتبة الوثائق البرلمانية ومحاضر الجلسات.': 'Bibliothèque des documents parlementaires et procès-verbaux des séances.',
        'محاضر الجلسات ومشاريع القوانين والتقارير والوثائق المنشورة.': 'Procès-verbaux des séances, projets de loi, rapports et documents publiés.',
        'البحث في الوثائق': 'Rechercher dans les documents',
        'ابحث بعنوان الوثيقة': 'Rechercher par titre',
        'نوع الوثيقة': 'Type de document',
        'جميع الأنواع': 'Tous les types',
        'محاضر الجلسات': 'Procès-verbaux des séances',
        'تقارير': 'Rapports',
        'وثائق أخرى': 'Autres documents',
        'جارٍ تحميل الوثائق...': 'Chargement des documents…',
        'لا توجد وثائق مطابقة لبحثك.': 'Aucun document ne correspond à votre recherche.',
        'محضر جلسة': 'Procès-verbal de séance',
        'وثيقة أخرى': 'Autre document',
        'تاريخ الوثيقة:': 'Date du document :',
        'عرض أو تنزيل PDF': 'Consulter ou télécharger le PDF',
        'أرسل مقترحك وتابع مستجداته باستخدام رقم المتابعة السري.': 'Envoyez votre proposition et suivez son évolution à l’aide du code confidentiel.',
        'مقترحات المواطنين': 'Propositions citoyennes',
        'إرسال مقترح جديد': 'Envoyer une nouvelle proposition',
        'لا تشارك معلومات حساسة. سيظهر رقم المتابعة مرة واحدة بعد الإرسال؛ احتفظ به لمراجعة الحالة.': 'Ne partagez pas d’informations sensibles. Le code de suivi ne sera affiché qu’une seule fois après l’envoi ; conservez-le pour consulter le statut.',
        'عنوان المقترح': 'Titre de la proposition',
        'تفاصيل المقترح': 'Détails de la proposition',
        'الاسم (اختياري)': 'Nom (facultatif)',
        'وسيلة تواصل (اختياري)': 'Coordonnées (facultatif)',
        'لا تُعرض بيانات التواصل للعامة.': 'Vos coordonnées ne seront pas visibles du public.',
        'إرسال المقترح': 'Envoyer la proposition',
        'تم إرسال مقترحك بنجاح. احتفظ برقم المتابعة التالي، فلن نتمكن من استعادته لاحقاً:': 'Votre proposition a été envoyée. Conservez le code de suivi ci-dessous ; il ne pourra pas être récupéré ultérieurement :',
        'متابعة مقترح': 'Suivre une proposition',
        'أدخل رقم المتابعة الذي حصلت عليه بعد إرسال المقترح.': 'Saisissez le code de suivi reçu après l’envoi de la proposition.',
        'رقم المتابعة': 'Code de suivi',
        'عرض الحالة': 'Consulter le statut',
        'تم الاستلام': 'Reçue',
        'قيد الدراسة': 'En cours d’examen',
        'مقبول': 'Acceptée',
        'غير مقبول': 'Rejetée',
        'تم التنفيذ': 'Mise en œuvre',
        'تحديث': 'Mise à jour',
        'تاريخ الإرسال:': 'Date d’envoi :',
        'سجل التحديثات': 'Historique des mises à jour',
        'لا توجد تحديثات بعد.': 'Aucune mise à jour pour le moment.',
        'لا توجد وثائق منشورة.': 'Aucun document publié.',
        'عذراً، لم يتم العثور على الخبر المطلوب.': 'Désolé, l’actualité demandée est introuvable.',
        'جاري تحميل العنوان...': 'Chargement du titre…',
        'جاري تحميل التفاصيل...': 'Chargement des détails…',
        'أخبار ذات صلة': 'Actualités liées',
        'عودة للأخبار': 'Retour aux actualités',
        'التعليقات (': 'Commentaires (',
        'لا توجد تعليقات بعد. كن أول من يعلق!': 'Aucun commentaire pour le moment. Soyez le premier à commenter !',
        'أضف تعليقك': 'Ajouter un commentaire',
        'اسمك الكريم': 'Votre nom',
        'التعليق': 'Commentaire',
        'اكتب تعليقك هنا...': 'Écrivez votre commentaire ici…',
        'نشر التعليق': 'Publier le commentaire',
        'اقرأ المزيد': 'Lire la suite',
        'لا توجد أخبار لعرضها حالياً.': 'Aucune actualité à afficher pour le moment.',
        'تعذر تحميل بيانات التصويت.': 'Impossible de charger les données du vote.',
        'لا توجد نتائج نهائية منشورة حاليًا.': 'Aucun résultat définitif n’est publié pour le moment.',
        'إجمالي الأصوات:': 'Total des voix :',
        'فترة التصويت:': 'Période de vote :',
        'موافق': 'Pour',
        'معارض': 'Contre',
        'ممتنع': 'Abstention',
        'نتائج التصويت المباشرة': 'Résultats des votes en direct',
        'النتائج النهائية للتصويت': 'Résultats définitifs des votes',
        'تفاصيل التصويتات المغلقة المنشورة رسميًا.': 'Détails des votes clôturés et officiellement publiés.',
        'العودة إلى الرئيسية': 'Retour à l’accueil',
        'جاري جلب بيانات الجلسة...': 'Chargement des données de la séance…',
        'لا توجد جلسة تصويت نشطة حالياً': 'Aucun vote n’est actuellement en cours.',
        'جارٍ تحميل النتائج النهائية...': 'Chargement des résultats définitifs…',
        'تعذر الاتصال بالخادم لتحميل النتائج النهائية.': 'Impossible de contacter le serveur pour charger les résultats définitifs.',
        'صورة الخبر': 'Image de l’actualité',
        'تعذر إرسال الرسالة. يرجى المحاولة لاحقاً.': 'Impossible d’envoyer le message. Veuillez réessayer plus tard.',
        'بحث شامل': 'Recherche globale',
        'البحث الشامل': 'Recherche globale',
        'ابحث في الأخبار والوثائق ومحاضر الجلسات ومشاريع القوانين.': 'Recherchez dans les actualités, les documents, les procès-verbaux et les projets de loi.',
        'كلمات البحث': 'Mots-clés',
        'اكتب كلمة أو عبارة للبحث': 'Saisissez un mot ou une expression',
        'ابحث في': 'Rechercher dans',
        'جميع الأقسام': 'Toutes les rubriques',
        'الوثائق ومحاضر الجلسات': 'Documents et procès-verbaux',
        'جارٍ تحميل محتوى الموقع...': 'Chargement du contenu du site…',
        'عدد النتائج:': 'Nombre de résultats :',
        'لا توجد نتائج مطابقة لعبارة البحث.': 'Aucun résultat ne correspond à votre recherche.',
        'اكتب عبارة للبحث في محتوى الموقع.': 'Saisissez un terme pour rechercher dans le contenu du site.',
        'خبر': 'Actualité',
        'وثيقة': 'Document',
        'مشروع قانون': 'Projet de loi',
        'جلسة': 'Séance',
        'عرض الوثيقة': 'Consulter le document',
        'متابعة المشروع': 'Suivre le projet',
        'عرض الخبر': 'Consulter l’actualité',
        'إشعارات الجلسات والوثائق عبر واتساب': 'Alertes WhatsApp pour les séances et documents',
        'اشترك لتصلك رسالة عند نشر جلسة أو وثيقة جديدة. أدخل الرقم بالصيغة الدولية، مثل ‎+235XXXXXXXX.': 'Abonnez-vous pour recevoir une alerte lors de la publication d’une séance ou d’un document. Saisissez le numéro au format international, par exemple +235XXXXXXXX.',
        'رقم واتساب': 'Numéro WhatsApp',
        'أنواع التنبيهات': 'Types d’alertes',
        'الجلسات الجديدة': 'Nouvelles séances',
        'الوثائق الجديدة': 'Nouveaux documents',
        'أوافق على تلقي هذه التنبيهات عبر واتساب، ويمكنني إلغاء الاشتراك في أي وقت.': 'J’accepte de recevoir ces alertes par WhatsApp et peux me désabonner à tout moment.',
        'اشتراك في التنبيهات': 'S’abonner aux alertes',
        'إلغاء اشتراكي': 'Annuler mon abonnement',
        'تم حفظ اشتراكك. ستصل التنبيهات عند إعداد واتساب على الخادم.': 'Votre abonnement est enregistré. Les alertes seront envoyées lorsque WhatsApp sera configuré sur le serveur.',
        'تم إلغاء اشتراكك.': 'Votre abonnement a été annulé.',
        'لاشتراك واتساب استخدم الصيغة الدولية مثل ‎+235XXXXXXXX.': 'Pour WhatsApp, utilisez le format international, par exemple +235XXXXXXXX.',
        'أوافق على تلقي تحديثات حالة هذا المقترح عبر واتساب على الرقم أعلاه.': 'J’accepte de recevoir les mises à jour de cette proposition par WhatsApp au numéro indiqué.',
        'المشاركة في التصويت': 'Participation aux votes',
        'جارٍ تحميل اللجان...': 'Chargement des commissions…',
        'جارٍ تحميل بيانات التصويت...': 'Chargement des données de vote…',
        'لا توجد بيانات لجان مسجلة لهذا العضو.': 'Aucune commission n’est enregistrée pour ce membre.',
        'رابط البث المباشر (اختياري)': 'Lien du direct (facultatif)',
        'رابط التسجيل (اختياري)': 'Lien de l’enregistrement (facultatif)',
        'مشاهدة البث المباشر': 'Regarder le direct',
        'مشاهدة التسجيل': 'Voir l’enregistrement',
        'استطلاعات الرأي': 'Consultations publiques',
        'الإحصاءات': 'Statistiques',
        'استطلاعات الرأي العامة': 'Consultations publiques',
        'استطلاعات استشارية حول مشاريع القوانين قبل مناقشتها، وليست تصويتاً برلمانياً رسمياً.': 'Consultations indicatives sur les projets de loi avant leur examen ; elles ne constituent pas un vote parlementaire officiel.',
        'يُحفظ مع كل استطلاع معرّف عشوائي لهذا المتصفح لمنع تكرار التصويت. لا نطلب اسماً أو رقم هاتف، ويمكن تجاوز هذا الحد بحذف بيانات المتصفح أو استخدام جهاز آخر.': 'Un identifiant aléatoire du navigateur est utilisé pour limiter les votes multiples. Aucun nom ni numéro de téléphone n’est demandé. Cette limite peut être contournée en effaçant les données du navigateur ou en utilisant un autre appareil.',
        'مفتوح للاستشارة': 'Consultation ouverte',
        'انتهى الاستطلاع': 'Consultation clôturée',
        'مشروع القانون:': 'Projet de loi :',
        'تم تسجيل صوتك من هذا المتصفح': 'Votre réponse est enregistrée sur ce navigateur',
        'إرسال الرأي': 'Envoyer mon avis',
        'إجمالي المشاركات:': 'Total des réponses :',
        'تم تسجيل رأيك. ستظهر النتائج بعد إغلاق الاستطلاع.': 'Votre avis a été enregistré. Les résultats seront publiés à la clôture du sondage.',
        'جارٍ تحميل الاستطلاعات...': 'Chargement des consultations…',
        'عدد الاستطلاعات المنشورة:': 'Consultations publiées :',
        'لا توجد استطلاعات منشورة حالياً.': 'Aucune consultation n’est publiée pour le moment.',
        'الإحصاءات البرلمانية': 'Statistiques parlementaires',
        'مؤشرات تفاعلية عن الجلسات ومشاريع القوانين والتصويتات المغلقة.': 'Indicateurs interactifs sur les séances, les projets de loi et les votes clôturés.',
        'الجلسات': 'Séances',
        'التصويتات المغلقة': 'Votes clôturés',
        'مراحل مشاريع القوانين': 'Étapes des projets de loi',
        'نتائج التصويتات المغلقة': 'Résultats des votes clôturés',
        'حالة الجلسات': 'État des séances',
        'جارٍ تحميل الإحصاءات...': 'Chargement des statistiques…',
        'تُحدّث البيانات من السجلات المنشورة.': 'Les données sont mises à jour à partir des registres publiés.',
        'تحقق من توفر الخادم وقاعدة البيانات.': 'Vérifiez que le serveur et la base de données sont disponibles.',
        'قادم': 'À venir',
        'منتهية': 'Terminées',
        'أصوات مسجلة': 'Suffrages exprimés',
        'مشروع القانون المرتبط': 'Projet de loi associé',
        'تعذر تحميل مشاركة العضو في التصويت.': 'Impossible de charger la participation du membre aux votes.',
        'تم إيقاف تنبيهات واتساب لهذا المقترح': 'Les alertes WhatsApp pour cette proposition ont été désactivées.',
        'البحث في': 'Rechercher dans',
        'رسم مراحل مشاريع القوانين': 'Graphique des étapes des projets de loi',
        'رسم نتائج التصويتات المغلقة': 'Graphique des résultats des votes clôturés',
        'رسم حالة الجلسات': 'Graphique de l’état des séances',
        'تعذر تحميل الإحصاءات البرلمانية.': 'Impossible de charger les statistiques parlementaires.',
        'تنزيل البيانات بصيغة CSV': 'Télécharger les données au format CSV',
        'طباعة أو حفظ PDF': 'Imprimer ou enregistrer en PDF',
        'التصويت العام غير متاح حالياً.': 'Le vote public n’est pas disponible pour le moment.',
        'تم تسجيل صوت من هذا المتصفح مسبقاً.': 'Une réponse a déjà été enregistrée depuis ce navigateur.',
        'هذا الاستطلاع غير مفتوح للتصويت.': 'Cette consultation n’est pas ouverte au vote.',
        'استجابة الخادم للاستطلاعات غير صالحة.': 'La réponse du serveur pour les consultations est invalide.'
    };

    const attributeNames = ['placeholder', 'title', 'aria-label', 'alt'];
    const language = localStorage.getItem('siteLanguage') === 'fr' ? 'fr' : 'ar';

    function translateTextNode(node) {
        const source = node.nodeValue;
        const normalized = source.trim();
        const translated = translations[normalized];
        if (!translated) return;
        const leading = source.match(/^\s*/)[0];
        const trailing = source.match(/\s*$/)[0];
        node.nodeValue = `${leading}${translated}${trailing}`;
    }

    function translateElement(element) {
        if (element.nodeType === Node.TEXT_NODE) {
            translateTextNode(element);
            return;
        }
        if (element.nodeType !== Node.ELEMENT_NODE || ['SCRIPT', 'STYLE'].includes(element.tagName)) return;

        attributeNames.forEach((attribute) => {
            const value = element.getAttribute(attribute);
            if (value && translations[value]) element.setAttribute(attribute, translations[value]);
        });
        if (element.tagName === 'META' && element.getAttribute('name') === 'description') {
            const value = element.getAttribute('content');
            if (value && translations[value]) element.setAttribute('content', translations[value]);
        }
        element.childNodes.forEach(translateElement);
    }

    function applyLanguage() {
        document.documentElement.lang = language;
        document.documentElement.dir = language === 'fr' ? 'ltr' : 'rtl';
        document.querySelectorAll('link[rel="stylesheet"]').forEach((link) => {
            if (!link.href.includes('bootstrap')) return;
            if (language === 'fr' && link.href.includes('bootstrap.rtl')) {
                link.href = link.href.replace('bootstrap.rtl.min.css', 'bootstrap.min.css');
            } else if (language === 'ar' && link.href.includes('bootstrap.min.css')) {
                link.href = link.href.replace('bootstrap.min.css', 'bootstrap.rtl.min.css');
            }
        });

        if (language === 'fr') translateElement(document.documentElement);
        addLanguageButton();
    }

    function addLanguageButton() {
        const target = document.querySelector('.navbar-collapse') || document.body;
        if (document.getElementById('language-switch')) return;
        if (!document.getElementById('theme-switch')) {
            const themeButton = document.createElement('button');
            themeButton.id = 'theme-switch';
            themeButton.type = 'button';
            themeButton.className = 'btn btn-sm btn-outline-light ms-2';
            const applyThemeLabel = () => {
                const dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
                themeButton.innerHTML = dark ? '☀ <span class="visually-hidden">الوضع الفاتح</span>' : '☾ <span class="visually-hidden">الوضع الداكن</span>';
                themeButton.setAttribute('aria-label', dark ? 'تفعيل الوضع الفاتح' : 'تفعيل الوضع الداكن');
            };
            themeButton.addEventListener('click', () => {
                const dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
                const nextTheme = dark ? 'light' : 'dark';
                document.documentElement.setAttribute('data-bs-theme', nextTheme);
                localStorage.setItem('darkMode', nextTheme === 'dark' ? 'enabled' : 'disabled');
                applyThemeLabel();
            });
            target.append(themeButton);
            applyThemeLabel();
        }
        if (!document.getElementById('site-search-link')) {
            const searchLink = document.createElement('a');
            searchLink.id = 'site-search-link';
            searchLink.href = 'search.html';
            searchLink.className = 'btn btn-sm btn-outline-light ms-2';
            searchLink.textContent = language === 'fr' ? 'Recherche globale' : 'بحث شامل';
            if (target === document.body) {
                searchLink.style.cssText = 'position:fixed;top:3.75rem;inset-inline-end:1rem;z-index:1100';
            }
            target.append(searchLink);
        }
        const button = document.createElement('button');
        button.id = 'language-switch';
        button.type = 'button';
        button.className = 'btn btn-sm btn-outline-light language-switch';
        button.textContent = language === 'fr' ? 'العربية' : 'Français';
        button.setAttribute('aria-label', language === 'fr' ? 'Passer en arabe' : 'Switch to French');
        if (target === document.body) {
            button.classList.add('language-switch-floating');
            button.style.cssText = 'position:fixed;top:1rem;inset-inline-end:1rem;z-index:1100';
        } else {
            button.classList.add('ms-2');
        }
        button.addEventListener('click', () => {
            localStorage.setItem('siteLanguage', language === 'fr' ? 'ar' : 'fr');
            window.location.reload();
        });
        target.append(button);
    }

    window.SITE_LANGUAGE = language;
    window.translateSiteText = (text) => translations[text] || text;
    applyLanguage();
    new MutationObserver((mutations) => {
        if (language !== 'fr') return;
        mutations.forEach((mutation) => {
            if (mutation.type === 'characterData') translateElement(mutation.target);
            mutation.addedNodes.forEach(translateElement);
        });
    }).observe(document.documentElement, {
        subtree: true,
        childList: true,
        characterData: true
    });
})();
# İstifadə şərtləri və məxfilik

Versiya 2 · 25 dekabr 2026

**Qısaca:** Seyf sizin haqqınızda heç bir məlumat toplamır. Hər şey sizin kompüterinizdə, sizin açarlarınızla baş verir. Buna görə məlumatlara, parola və nəticəyə görə məsuliyyət də sizindir. Seyf pulsuz və açıq mənbəlidir, heç bir zəmanət verilmir.

## 1. Seyf nədir və rəsmi nüsxə hansıdır

Seyf verilənlər bazasının və ona aid faylların şifrələnmiş ehtiyat nüsxəsini çıxaran proqramdır. Müəllifi Said Sarukhanovdur (GitHub-da srxnvseid).

- Yeganə rəsmi nüsxə müəllifin öz səhifəsindədir: github.com/srxnvseid/seyf
- Mənbə kodu hamıya açıqdır. MIT lisenziyasına görə hər kəs onu götürüb dəyişə və yaya bilər.
- Başqasının dəyişdiyi və ya başqa yerdən endirilən nüsxəyə müəllif nəzarət etmir və cavabdeh deyil. Belə nüsxə məlumatlarınızı oğurlaya da bilər.
- Endirdiyiniz faylın SHA-256 kodunu rəsmi səhifədəki kodla tutuşdurun.

## 2. Seyf nə toplayır? Heç nə

Hesab, server, statistika, reklam, xəta hesabatı yoxdur. Müəllif sizin kim olduğunuzu, hansı bazanı saxladığınızı, nüsxələrin içini, parolunuzu və açarlarınızı görmür və görə bilməz.

Seyf internetdə yalnız bunlara qoşulur:

- **Sizin bazanıza və fayl saxlancınıza.** Məlumatı oxumaq üçün. Bərpa zamanı isə göstərdiyiniz yeni yerə yazmaq üçün.
- **Sizin bulud nüsxənizə,** əgər onu özünüz qurmusunuzsa. Ora yalnız şifrələnmiş fayllar gedir.
- **GitHub-a.** Yeni versiyanı soruşmaq və arxa planda endirmək üçün. O, yalnız siz razı olanda quraşdırılır. GitHub-a qoşulmaq alınmasa, Seyf hər 15 dəqiqədən bir yenidən cəhd edir. GitHub hər sayt kimi IP ünvanınızı görür. Endirməni və ya yoxlamanı da ayarlardan söndürmək olar.

Bu xidmətlərin öz qaydaları var, Seyf onlara cavabdeh deyil. GitHub müəllifə yalnız ümumi endirmə sayını göstərir.

## 3. Kompüterinizdə necə işləyir

1. Seyf bazanı oxuyur və məlumatı **diskə yazmadan əvvəl** yaddaşda şifrələyir (açıq age formatı, X25519 və ChaCha20-Poly1305).
2. Şifrələnmiş fayllar sizin seçdiyiniz qovluğa yazılır. Faylların əsl adları da şifrələnir.
3. Nüsxə çıxarmaq üçün yalnız «bağlayan» açar lazımdır. «Açan» açar sizin parolunuzla kilidlənib, parolun özü heç yerdə saxlanmır.
4. Baza parolu və saxlanc açarları Windows Credential Manager-də, sizin Windows hesabınızın qorumasında saxlanır.
5. Nüsxə açılanda açar yalnız yaddaşda olur. Bərpa səhifəsindən çıxanda və ya 10 dəqiqədən sonra yenidən kilidlənir.

**Kompüterinizdə şifrələnmədən qalanlar:** ayarlar (layihənin adı, qovluq, xidmətlərin ünvanı, vaxt cədvəli), cədvəl və saxlanc adları, sətir və fayl sayları, faylı yükləyən istifadəçinin daxili nömrəsi (Supabase) və jurnal. Nüsxə qovluğunu ələ keçirən adam tarixləri, sayları və ölçüləri görə bilər, məzmunu yox.

**Açıq məlumat diskə nə vaxt yazılır?** Yalnız siz istəyəndə: məlumatı qovluğa çıxaranda, bir nəfərin məlumatını saxlayanda, kompüterdəki yeni bazaya və ya qovluğa bərpa edəndə.

## 4. Şifrələməni siz edirsiniz

Seyf bir alətdir. Açar cütü sizin kompüterinizdə yaranır, parolu siz seçirsiniz, bərpa açarını siz saxlayırsınız. Müəllifdə surət, ehtiyat giriş və ya parolu sıfırlamaq yolu yoxdur. Bu sizi qoruyur, amma o deməkdir ki, açarları itirsəniz, müəllif də kömək edə bilməz.

## 5. Nəyə siz cavabdehsiniz

- Köçürdüyünüz məlumat üzərində haqqınız və ya icazəniz olmasına.
- Parolu və bərpa açarını kompüterdən kənarda, təhlükəsiz yerdə saxlamağa.
- Nüsxələrin həqiqətən çıxarıldığına baxmağa və boş bazaya bərpanı vaxtaşırı sınamağa.
- İkinci nüsxəni başqa yerdə saxlamağa.
- Kompüterin, Windows hesabının və nüsxə qovluğunun qorunmasına.
- Mümkün qədər yalnız oxuya bilən açarlar verməyə.
- İstifadəçilərinizin şəxsi məlumatları ilə bağlı qanunlara. Bu məlumatların nə üçün və necə işləndiyinə siz qərar verirsiniz. Müəllif onlara əli çatmadığı üçün sizin adınızdan məlumat emal etmir.

## 6. Yarana biləcək hallar

**Parol da, bərpa açarı da itib.** Nüsxələr həmişəlik bağlı qalır. Heç kim aça bilməz.

**Bərpa açarı və ya parol başqasının əlinə keçib.** Nüsxə qovluğuna əli çatırsa, hamısını oxuya bilər. Parolu dəyişmək kömək etmir. Yeni nüsxə yeri qurun, köhnəsini silin və bazanın parolunu dəyişin.

**Kompüter oğurlanıb və ya disk xarab olub.** Yeganə nüsxə orada idisə, itib. Məzmun parolsuz oxunmur, amma Windows hesabınıza girən adam saxlanmış baza parolundan istifadə edə bilər.

**Kompüterdə virus var.** Sizin adınızdan işləyən zərərli proqram yazdığınız parolu, saxlanmış açarları oxuya, nüsxələri silə bilər. Şifrələmə bundan qorumur.

**Kompüterdən başqaları da istifadə edir.** Eyni Windows hesabını bölüşən və ya administrator olan adam bazanın saxlanmış açarlarına çata bilər.

**Nüsxə çıxmayıb.** Kompüter sönülü, internet kəsik, disk dolu, parol dəyişmiş ola bilər. Seyf xəbər verməyə çalışır, amma siz də vaxtaşırı baxmalısınız.

**Nüsxə natamamdır.** Bəzi fayllar oxunmaya bilər, bəzi şeylər isə ümumiyyətlə nüsxəyə düşmür (siyahı README faylındadır). Seyf bildiyini göstərir, amma hər halı görə bilməz.

**Bərpa gözlədiyiniz kimi olmayıb.** Yeni bazanın versiyası, icazələri, əlavələri fərqli ola bilər. Seyf nəticəni müqayisə edir, son yoxlama yenə sizindir. İşlək bazanı yalnız yoxladıqdan sonra dəyişin.

**Sınaq üçün bərpa edilmiş baza açıq qalıb.** Orada həqiqi insanların məlumatı var. Sınaqdan sonra silin.

**Şifrələnməmiş nüsxə unudulub.** Qovluğa çıxarılan məlumatı hər kəs oxuya bilər. İşiniz bitəndə silin. Bulud qovluğuna və ya zibil qutusuna düşdüyünü də yoxlayın.

**İstifadəçi məlumatının silinməsini istəyib.** Onu bazadan silsəniz də, köhnə nüsxələrdə vaxtı bitənə qədər qalır. Bunu istifadəçiyə demək və saxlama müddətini seçmək sizin işinizdir. Köhnə nüsxəni bərpa etsəniz, silinmiş məlumat qayıdar, onu yenidən silmək lazımdır.

**Köhnə nüsxələr silinib.** Seçdiyiniz müddət bitəndə Seyf onları silir. Daha uzun saxlamaq lazımdırsa, müddəti əvvəlcədən dəyişin.

**Məlumat sızıb.** Kimə və nə vaxt xəbər vermək lazım olduğunu qanun müəyyən edir və bu, sizin öhdəliyinizdir.

**Məlumat sizin deyil.** İşəgötürənin və ya müştərinin bazasını köçürmək üçün onların icazəsi lazımdır.

**Xidmət haqqı və limitlər.** Oxuma, endirmə və saxlama üçün baza və bulud xidmətləri sizdən pul ala bilər. Cloudflare D1 nüsxə çıxarılarkən başqa sorğulara cavab vermir. Sakit saat seçin.

**Yeni versiyada problem var.** Əvvəlki versiyaya qayıtmaq olar, amma yeni formatlı nüsxəni köhnə versiya açmaya bilər. Bu, buraxılış qeydlərində yazılır.

**Seyf-də səhv tapılıb.** Hər proqramda səhv ola bilər və Seyf hələ müstəqil təhlükəsizlik yoxlamasından keçməyib. Bir nüsxəyə, bir proqrama güvənməyin.

**Layihə dayanıb.** Müəllif dəstək, düzəliş və ya yeni versiya vəd etmir. Nüsxələriniz itmir: onları açıq age proqramı və bərpa açarı ilə Seyf olmadan da açmaq olar.

**Kimsə müəllifdən məlumatınızı tələb edib.** Müəllifdə heç nə yoxdur, verə biləcəyi bir şey də yoxdur.

**GitHub-da kömək istəmisiniz.** Oraya yazdığınız hamıya görünür. Açar, ünvan, ad və ya həqiqi məlumat yazmayın.

**Həyati vacib sistemlər.** Səhiyyə, maliyyə və oxşar sahələrdə Seyf yeganə nüsxələmə üsulunuz olmamalıdır.

## 7. Məsuliyyət

Seyf «olduğu kimi» verilir. Onun fasiləsiz, səhvsiz işləyəcəyinə və ya müəyyən məqsədə uyğun olduğuna zəmanət yoxdur.

Seyf-dən istifadə qərarı və bunun nəticələri sizin üzərinizdədir. Qanunun icazə verdiyi həddə müəllif məlumat itkisinə, məlumat sızmasına, işin dayanmasına, itirilmiş gəlirə, cərimələrə, xidmət haqlarına və üçüncü şəxslərin tələblərinə görə cavabdeh deyil.

Bu şərtlər qanunun istisna etməyə icazə vermədiyi məsuliyyəti və hüquqları məhdudlaşdırmır. MIT lisenziyasının verdiyi hüquqlar olduğu kimi qalır.

## 8. Razılıq və dəyişikliklər

- «Qəbul edirəm» düyməsini basmaqla bu şərtləri oxuduğunuzu və qəbul etdiyinizi bildirirsiniz. Şirkət adından istifadə edirsinizsə, buna səlahiyyətiniz olduğunu təsdiqləyirsiniz.
- Razı deyilsinizsə, Seyf-dən istifadə etməyin.
- Qəbul tarixi yalnız sizin kompüterinizdə saxlanır, heç yerə göndərilmir.
- Şərtlər mühüm şəkildə dəyişsə, Seyf onları yenidən göstərir. Əvvəl qurduğunuz avtomatik nüsxələr bu vaxt dayanmır ki, məlumatlarınız qorunmasız qalmasın.
- Seyf-i sildikdə nüsxələr, ayarlar və açarlar qalır. Onları da silmək üçün nüsxə qovluğunu, %LOCALAPPDATA%\Seyf qovluğunu və Windows Credential Manager-də adında «Seyf/» olan yazıları silin.

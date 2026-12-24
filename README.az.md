<p align="center"><img src="src/seyf/ui/qml/icons/app.svg" width="88" alt=""></p>
<h1 align="center">Seyf</h1>
<p align="center"><b>Verilənlər bazanızın və ona aid faylların şifrələnmiş ehtiyat nüsxəsi, öz kompüterinizdə.</b><br>
PostgreSQL · MySQL və MariaDB · SQLite · Cloudflare D1 · Supabase<br>
<a href="README.md">English</a> · Azərbaycanca · <a href="README.ru.md">Русский</a></p>

Bir səhv `DELETE`, bir oğurlanmış parol və ya bağlanmış bir hesab illərin işini silə bilər.

Seyf verilənlər bazanızı, ona aid şəkil və sənədləri seçdiyiniz qovluğa köçürür, şifrələyir, yoxlayır və lazım
olanda hamısını yeni bazaya geri qaytarır. Windows üçün adi proqramdır: server qurmaq, hesab açmaq, aylıq ödəniş
etmək lazım deyil.

![Seyf-in əsas ekranı: son nüsxənin vəziyyəti, dörd həftəlik təqvim və nüsxənin içindəkilər](docs/images/home.png)

> **Bu, ilk versiyadır (0.1).** Nüsxələr həqiqi PostgreSQL, MySQL, MariaDB və SQLite bazalarına bərpa olunub və
> orijinalla müqayisə edilib. Supabase və Cloudflare D1 isə hələ öz serverlərində yox, yalnız onları əvəz edən
> sınaq serverlərində yoxlanılıb. Seyf-ə arxayın olmazdan əvvəl öz məlumatlarınızı bir dəfə bərpa edib baxın, o vaxta
> qədər hazırkı nüsxələmə üsulunuzdan imtina etməyin.
>
> İstifadə şərtləri proqramda Azərbaycan dilindədir, qalan interfeys hələ ingiliscədir. Azərbaycan dili növbəti işlər siyahısındadır.

## Həqiqətən bərpa olunan nüsxə

İstifadəçinin profili var, profilin elanları, elanın şəkilləri və baxışları. Yalnız cədvəlləri köçürsəniz, elanlar
qayıdar, şəkilləri yox. Seyf bunların hamısına bir bütöv kimi baxır.

**Hamısı eyni andan.** Bütün cədvəllər eyni anın vəziyyətində köçürülür. Ona görə heç bir sətir mövcud olmayan başqa
sətrə istinad etmir.

**Sətirlər öz faylları ilə.** Seyf hansı sütunlarda fayl adı saxlandığını özü tapır. Adı bazada olan, özü isə
saxlancda olmayan fayl varsa, bunu deyir.

**Təkcə sətirlər yox.** Görünüşlər (view), funksiyalar, triggerlər, indekslər, giriş qaydaları və cədvəllər arasındakı
əlaqələr də nüsxəyə düşür.

**Yeni bazaya bərpa.** Bir düymə cədvəlləri, sətirləri və faylları yerinə qaytarır. Sonra Seyf nəticəni nüsxə çıxarılan
anda yazdığı siyahı ilə tutuşdurur: hər cədvəl, sətirlərin sayı, əlaqələr, fayllar.

**İşlək bazanın üstünə yazmır.** Yeni baza boş deyilsə, Seyf bərpaya başlamır.

## Nə ilə işləyir?

| Baza | Sınaqdan keçib | Hara bərpa olunur |
|---|---|---|
| PostgreSQL | 16, 17 | Eyni və ya daha yeni versiyalı PostgreSQL |
| MySQL, MariaDB | MySQL 9.7, MariaDB 13.1 | Hansından götürülübsə, ona |
| SQLite | 3 | Yeni SQLite faylı və ya Cloudflare D1 |
| Cloudflare D1 | Sınaq serverində | Yeni D1 bazası və ya SQLite faylı |
| Supabase | Sınaq serverində, PostgreSQL 17 ilə | Yeni Supabase layihəsi, istifadəçilər və Storage ilə birlikdə |

Seyf-in içindəki PostgreSQL alətləri 17-ci versiyadır. Serveriniz daha yenidirsə, həmin versiyanın komanda sətri
alətlərini quraşdırın, Seyf onları özü tapacaq.

**Fayllar** Supabase Storage-də, S3 ilə işləyən istənilən saxlancda (Cloudflare R2, Amazon S3, Backblaze B2, Google Cloud
Storage, MinIO) və ya adi qovluqda ola bilər. **Məlumatlar bir xidmətdə, şəkillər başqasındadır?** Məsələn, baza
Supabase-də, şəkillər Cloudflare R2-də. Onları necə qoşmaq və birlikdə bərpa etmək
[bu təlimatda](docs/GUIDE.md) addım-addım yazılıb (ingiliscə).

Hələ yoxdur: SQL Server, Oracle və S3 dəstəkləməyən saxlanclar, məsələn Cloudflare Images və Azure Blob.
[Növbəti işlər](docs/ROADMAP.md).

## Daha nə edir?

**Kompüter sönülü idi? Problem deyil.** Gecə 02:00-da buraxılmış nüsxə kompüter açılan kimi çıxarılır.

**Məlumat itəndə xəbər verir.** Cədvəl yoxa çıxıbsa və ya sətirlərinin yarısını itiribsə, Seyf bunu dərhal
bildirir və siz «belə də olmalı idi» deyənə qədər köhnə nüsxələrin heç birini silmir. Yəni səhvi bir ay
sonra görsəniz belə, sağlam nüsxə yerində olur.

**Bir nəfəri tapır.** E-poçt, telefon nömrəsi və ya ID yazın: həmin adamın yazıları, onlara bağlı hər şey və
faylları nüsxədən ayrıca çıxarılsın. Kimsə öz məlumatlarını istəyəndə və ya hesab səhvən silinəndə
karınıza gələcək.

**Yeri qənaətlə işlədir.** Dəyişməyən şəkil ikinci dəfə köçürülmür.

**Böyük bazadan çəkinmir.** Sətirlər axınla oxunur, ona görə cədvəl nə qədər böyük olsa da, yaddaş sərfi təxminən
eyni qalır.

**Yenilənir, lazım olsa geri qayıdır.** Yeni versiya çıxanda Seyf sizə deyir, amma icazəniz olmadan heç nə
quraşdırmır. Yeni versiya xoşunuza gəlməsə, ayarlardan əvvəlkinə qayıda bilərsiniz. Yeni versiyaları GitHub-dan
soruşur və arxa planda endirir, bunu söndürmək olar.

## Məxfilik: Seyf heç nə toplamır

Hesab, server, statistika, xəta hesabatı yoxdur. Müəllif sizin kim olduğunuzu, nəyi saxladığınızı, parolunuzu və
açarlarınızı görmür və görə bilməz. Seyf yalnız bunlara qoşulur:

| Hara | Nə üçün |
|---|---|
| Sizin bazanıza və fayl saxlancınıza | Oxumaq üçün. Bərpa zamanı isə göstərdiyiniz yeni yerə yazmaq üçün |
| Sizin bulud nüsxənizə, əgər qurmusunuzsa | Ora yalnız şifrələnmiş fayllar gedir |
| GitHub-a | Yeni versiyanı soruşmaq və endirmək üçün. GitHub hər sayt kimi IP ünvanınızı görür. Bunu söndürmək olar |

### Məlumatlarınız kompüterinizdə necə qorunur?

1. Seyf bazanı oxuyur və məlumatı **diskə yazmadan əvvəl** yaddaşda şifrələyir.
2. Şifrələnmiş fayllar seçdiyiniz qovluğa yazılır. Faylların əsl adları da şifrələnir.
3. Nüsxə çıxarmaq üçün yalnız «bağlayan» açar lazımdır. «Açan» açar sizin parolunuzla kilidlənib, parolun özü heç
   yerdə saxlanmır.
4. Baza parolu və saxlanc açarları faylda yox, Windows Credential Manager-də saxlanır.
5. Açılmış nüsxə 10 dəqiqədən sonra və ya səhifədən çıxanda yenidən kilidlənir.

| Şifrələnir | Kompüterinizdə açıq qalır |
|---|---|
| Sətirlər, istifadəçilər, fayllar, fayl adları, bazanın quruluşu | Ayarlar, cədvəl və saxlanc adları, sətir və fayl sayları, tarixlər, ölçülər, faylı yükləyənin daxili nömrəsi (Supabase), jurnal |

Açıq məlumat diskə yalnız siz istəyəndə yazılır: məlumatı qovluğa çıxaranda və ya kompüterdəki bazaya, qovluğa bərpa
edəndə. Seyf-dən də asılı qalmırsınız: nüsxələr açıq [age](https://age-encryption.org) formatındadır, onları Seyf olmadan
da açmaq olar.

> **Vacib:** quraşdırma zamanı sizə bir dəfə **bərpa açarı** göstərilir. Onu kağıza yazın və ya parol
> menecerində saxlayın. Həm parolu, həm də bu açarı itirsəniz, nüsxələri heç kim aça bilməz, müəllif də.

## Məsuliyyət kimdədir?

**Şifrələməni siz edirsiniz, məsuliyyət də sizdədir.** Açarlar sizin kompüterinizdə yaranır, parolu siz seçirsiniz, bərpa
açarını siz saxlayırsınız. Müəllifdə nə surət, nə də gizli giriş var. Seyf pulsuzdur, mənbə kodu hamıya açıqdır və zəmanətsiz
verilir. Qanunun icazə verdiyi həddə istifadənin nəticələrinə görə istifadəçi cavabdehdir.

**Yeganə rəsmi nüsxə [bu səhifədədir](https://github.com/srxnvseid/seyf).** Kodu hər kəs dəyişib yaya bilər. Müəllif belə
nüsxələrə nəzarət etmir və cavabdeh deyil.

| Nə baş verə bilər | Bu nə deməkdir |
|---|---|
| Parol da, bərpa açarı da itib | Nüsxələri heç kim aça bilməz, müəllif də |
| Bərpa açarı başqasının əlindədir | Əli çatan hər nüsxəni oxuya bilər. Yeni nüsxə yeri qurun, bazanın parolunu dəyişin |
| Kompüter oğurlanıb və ya disk xarab olub | Yalnız orada saxlanan nüsxə itib. İkinci nüsxə saxlayın |
| Virus var və ya Windows hesabınızdan başqası istifadə edir | Saxlanmış açarlara çata bilər. Şifrələmə bundan qorumur |
| Kompüter sönülü, disk dolu, parol dəyişmiş olub | Yeni nüsxə çıxmaya bilər. Vaxtaşırı baxın |
| Sınaq bazası və ya şifrələnməmiş nüsxə unudulub | Orada həqiqi insanların məlumatı var. Silin |
| İstifadəçiniz məlumatının silinməsini istəyib | Köhnə nüsxələrdə vaxtı bitənə qədər qalır, bərpa etsəniz, geri qayıdar |
| Məlumat sızıb və ya sizin deyilmiş | Lazımi yerlərə xəbər vermək və icazə almaq qanunla sizin öhdəliyinizdir |
| Xidmət oxuma və saxlama üçün pul alır | Bu xərclər sizindir |
| Seyf-də səhv tapılıb və ya layihə dayanıb | Dəstək vəd olunmur. Nüsxələriniz Seyf olmadan da açılır |

Seyf ilk dəfə açılanda tam mətni göstərir, sonra onu ayarlarda da oxumaq olar:
**[İstifadə şərtləri və məxfilik](src/seyf/terms/az.md)** · [English](src/seyf/terms/en.md)

## Quraşdırın

[Releases](https://github.com/srxnvseid/seyf/releases) səhifəsindən `Seyf-Setup` faylını endirib açın. 64 bitlik
Windows 10 və ya 11 bəs edir: Python da, PostgreSQL alətləri də içindədir. Proqram yalnız sizin üçün quraşdırılır,
administrator parolu istəmir.

**Windows «Windows protected your PC» yaza bilər.** Quraşdırıcı hələ rəqəmsal imza ilə imzalanmayıb, ona görə
Windows onu kimin hazırladığını bilmir. Faylı bu səhifədən endirmisinizsə və SHA-256 kodu buraxılışda yazılanla
eynidirsə, **More info**, sonra **Run anyway** seçin. Bunu etmək istəmirsinizsə, proqramı
[mənbə kodundan işə salın](#mənbə-kodundan-işə-salmaq).

## İstifadə edin

1. Seyf-i açın, [şərtləri](src/seyf/terms/az.md) oxuyub qəbul edin, bazanızın növünü seçin və beş addımı keçin. Açarları `.env` faylından da götürmək olar.
2. Bərpa açarını kompüterdən kənarda saxlayın.
3. Bir dəfə boş bazaya **Restore** edib baxın. Nüsxənin işlədiyini bilməyin başqa yolu yoxdur.

## Mənbə kodundan işə salmaq

[Python 3.11 və ya daha yeni versiya](https://www.python.org/downloads/) lazımdır.

```powershell
git clone https://github.com/srxnvseid/seyf
cd seyf
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\seyf demo
```

`demo` uydurma məlumatlarla sınaq rejimidir, heç yerə qoşulmur. Bərpanı da orada sınaya bilərsiniz. PostgreSQL və
Supabase üçün [PostgreSQL-in komanda sətri alətlərini](https://www.postgresql.org/download/windows/) də quraşdırın:
versiyası bazanızın versiyası ilə eyni və ya ondan yeni olmalıdır.

| Əmr | Nə edir |
|---|---|
| `seyf` | Proqramı açır |
| `seyf run` | Elə indi nüsxə çıxarır |
| `seyf status` | Hər bazanın vəziyyətini göstərir |
| `seyf demo` | Sınaq rejimini açır |

## Nüsxəyə nə düşmür?

- **Bazanın öz istifadəçiləri və onların parolları.** Onlar bazaya yox, serverə aiddir.
- **Supabase:** Edge Functions və onların gizli açarları, Vault, paneldəki ayarlar və açıq sessiyalar. Bərpadan
  sonra istifadəçilərin parolları dəyişmir, sadəcə yenidən daxil olmalıdırlar.
- **MySQL:** InnoDB olmayan cədvəllər də köçürülür, amma qalanları ilə tam eyni anda yox. Seyf hansılar olduğunu qeyd edir.
- **Vaxtla işə düşən tapşırıqlar** saxlanılır, amma bərpadan sonra özbaşına işə düşmür.

## Ətraflı (ingiliscə)

[Bazanı və faylları qoşmaq](docs/GUIDE.md) · [Necə şifrələnir və nədən qorumur](docs/ENCRYPTION.md) · [Necə işləyir](docs/DESIGN.md) ·
[Növbəti işlər](docs/ROADMAP.md) · [Təhlükəsizlik problemi bildirin](SECURITY.md)

## Lisenziya

[MIT](LICENSE). Pulsuzdur, kodu açıqdır, istədiyiniz kimi dəyişə bilərsiniz. Seyf LGPL lisenziyalı PySide6 (Qt)
və psycopg-dən istifadə edir ([tam siyahı](docs/THIRD-PARTY.md)). Seyf-in burada adı çəkilən bazalar və xidmətlərlə
əlaqəsi yoxdur.

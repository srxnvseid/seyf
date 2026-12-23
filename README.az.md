<p align="center"><img src="src/seyf/ui/qml/icons/app.svg" width="88" alt=""></p>
<h1 align="center">Seyf</h1>
<p align="center"><b>Supabase layihənizin şifrələnmiş ehtiyat nüsxəsi, öz kompüterinizdə.</b><br>
<a href="README.md">English</a> · Azərbaycanca</p>

Bir səhv `DELETE`, bir oğurlanmış parol və ya bağlanmış bir hesab illərin işini silə bilər.

Seyf verilənlər bazanızı, istifadəçilərinizi və fayllarınızı seçdiyiniz qovluğa köçürür, hamısını
şifrələyir və hər şeyin qaydasında olub-olmadığını bir cümlə ilə deyir. Windows üçün adi proqramdır:
server qurmaq, hesab açmaq, aylıq ödəniş etmək lazım deyil.

![Seyf-in əsas ekranı: son nüsxənin vəziyyəti, dörd həftəlik təqvim və nüsxənin içindəkilər](docs/images/home.png)

> **Bu, ilk versiyadır (0.1).** Nüsxə çıxarmaq, yoxlamaq və geri açmaq işləyir. Boş PostgreSQL 17 bazasına
> bərpa etdikdə məlumatlar orijinalla eyni alınıb. Supabase-in öz serverində bərpa isə hələ sınaqdan
> keçməyib. Ona görə hazırda istifadə etdiyiniz nüsxələmə üsulundan hələlik imtina etməyin.
>
> Proqramın interfeysi hələ ingiliscədir. Azərbaycan dili növbəti işlər siyahısındadır.

## Niyə Seyf?

**Heç nə yaddan çıxmır.** Cədvəllər, funksiyalar, giriş qaydaları, istifadəçilər (parolları heşlənmiş halda),
Supabase Storage, hətta ayrıca R2 və ya S3-də saxladığınız şəkillər də nüsxəyə düşür.

**Kompüter sönülü idi? Problem deyil.** Gecə 02:00-da buraxılmış nüsxə kompüter açılan kimi çıxarılır.

**Məlumat itəndə xəbər verir.** Cədvəl yoxa çıxıbsa və ya sətirlərinin yarısını itiribsə, Seyf bunu dərhal
bildirir və siz «belə də olmalı idi» deyənə qədər köhnə nüsxələrin heç birini silmir. Yəni səhvi bir ay
sonra görsəniz belə, sağlam nüsxə yerində olur.

**Bir nəfəri tapır.** E-poçt, telefon nömrəsi və ya ID yazın: həmin istifadəçinin hesabı, yazıları və
faylları nüsxədən ayrıca çıxarılsın. Kimsə öz məlumatlarını istəyəndə və ya hesab səhvən silinəndə
karınıza gələcək.

**Nüsxəni yoxlayır.** Bütün faylları açır, bazanın nüsxəsini əvvəldən axıradək oxuyur. Layihənizə toxunmur.

**Yeri qənaətlə işlədir.** Dəyişməyən şəkil ikinci dəfə köçürülmür.

**Yenilənir, lazım olsa geri qayıdır.** Yeni versiya çıxanda Seyf sizə deyir, amma icazəniz olmadan heç nə
quraşdırmır. Yeni versiya xoşunuza gəlməsə, ayarlardan əvvəlkinə qayıda bilərsiniz. Yeni versiyaları GitHub-dan
soruşur, bunu söndürmək olar.

## Məlumatlarınızı kim aça bilər?

Yalnız siz.

- Nüsxə çıxarmaq üçün parol lazım deyil, açmaq üçün lazımdır. Avtomatik nüsxələmə ancaq «bağlayan» açardan
  istifadə edir. «Açan» açar isə sizin parolunuzla kilidlənib.
- Nüsxə çıxarılarkən açıq məlumat diskə heç vaxt yazılmır: baza şəbəkədən birbaşa şifrələməyə ötürülür.
- İstəsəniz, ikinci nüsxə buludda (R2, S3, B2) saxlanılır. O da kompüterinizdən şifrələnmiş çıxır, bulud
  xidməti içini oxuya bilmir.
- Seyf-dən asılı qalmırsınız. Fayllar açıq [age](https://age-encryption.org) formatındadır, baza isə adi
  `pg_dump` faylıdır. Hər ikisini Seyf olmadan da açmaq mümkündür.

> **Vacib:** quraşdırma zamanı sizə bir dəfə **bərpa açarı** göstərilir. Onu kağıza yazın və ya parol
> menecerində saxlayın. Həm parolu, həm də bu açarı itirsəniz, nüsxələri heç kim aça bilməz, biz də.

## Quraşdırın

[Releases](https://github.com/srxnvseid/seyf/releases) səhifəsindən `Seyf-Setup` faylını endirib açın. 64 bitlik
Windows 10 və ya 11 bəs edir: Python da, PostgreSQL alətləri də içindədir. Proqram yalnız sizin üçün quraşdırılır,
administrator parolu istəmir.

**Windows «Windows protected your PC» yaza bilər.** Quraşdırıcı hələ rəqəmsal imza ilə imzalanmayıb, ona görə
Windows onu kimin hazırladığını bilmir. Faylı bu səhifədən endirmisinizsə və SHA-256 kodu buraxılışda yazılanla
eynidirsə, **More info**, sonra **Run anyway** seçin. Bunu etmək istəmirsinizsə, proqramı
[mənbə kodundan işə salın](#mənbə-kodundan-işə-salmaq).

## Öz layihənizə qoşun

1. Seyf-i açın və beş addımı keçin. Açarları `.env` faylından da götürmək olar.
2. Bərpa açarını kompüterdən kənarda saxlayın.

## Mənbə kodundan işə salmaq

[Python 3.11 və ya daha yeni versiya](https://www.python.org/downloads/) lazımdır.

```powershell
git clone https://github.com/srxnvseid/seyf
cd seyf
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\seyf demo
```

`demo` uydurma məlumatlarla sınaq rejimidir, heç yerə qoşulmur. Öz layihəniz üçün
[PostgreSQL-in komanda sətri alətlərini](https://www.postgresql.org/download/windows/) də quraşdırın: versiyası
bazanızın versiyası ilə eyni və ya ondan yeni olmalıdır.

| Əmr | Nə edir |
|---|---|
| `seyf` | Proqramı açır |
| `seyf run` | Elə indi nüsxə çıxarır |
| `seyf status` | Hər layihənin vəziyyətini göstərir |
| `seyf demo` | Sınaq rejimini açır |

## Nüsxəyə nə düşmür?

Edge Functions və onların gizli açarları, Vault, Supabase panelindəki ayarlar və açıq sessiyalar. Bərpadan
sonra istifadəçilərin parolları dəyişmir, sadəcə yenidən daxil olmalıdırlar.

## Ətraflı (ingiliscə)

[Necə şifrələnir və nədən qorumur](docs/ENCRYPTION.md) · [Necə işləyir](docs/DESIGN.md) ·
[Növbəti işlər](docs/ROADMAP.md) · [Təhlükəsizlik problemi bildirin](SECURITY.md)

## Lisenziya

[MIT](LICENSE). Pulsuzdur, kodu açıqdır, istədiyiniz kimi dəyişə bilərsiniz. Seyf LGPL lisenziyalı PySide6 (Qt)
və psycopg-dən istifadə edir ([tam siyahı](docs/THIRD-PARTY.md)). Seyf-in Supabase şirkəti ilə əlaqəsi yoxdur.

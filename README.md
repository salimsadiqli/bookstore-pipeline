# Kitab mağazası: CSV → PostgreSQL

Python dörd giriş faylını oxuyur, məlumatı təmizləyib PostgreSQL-ə yükləyir və beş analitik SQL sorğusunun nəticəsini çıxarır. İlk üç fayl əsas yükləmə, `orders_2026_11_01.csv` isə ayrıca inkremental yükləmə üçündür. `data/` qovluğundakı giriş faylları tapşırığın uydurma məlumatlarıdır və dəyişdirilməyib.

## İşə salmaq

### Docker ilə

Layihə qovluğunda Docker Engine (və ya Docker Desktop) və Docker Compose ilə:

```bash
docker compose up
```

`db` hazır olduqdan sonra `pipeline` konteyneri əsas yükləməni, inkremental yükləməni, keyfiyyət yoxlamalarını və SQL hesabatlarını işlədib dayanır. PostgreSQL işləməyə davam edir. Prosesi bitirəndə `Ctrl+C` basın. Avtomatlaşdırmada pipeline-ın çıxış kodunu almaq və sonda verilənlər bazası konteynerini də dayandırmaq üçün `docker compose up --build --exit-code-from pipeline` istifadə edin.

Mərhələləri ayrı-ayrılıqda yoxlamaq üçün:

```bash
docker compose up -d --wait db
docker compose run --rm pipeline python pipeline.py --mode base
docker compose run --rm pipeline python pipeline.py --mode incremental
```

`docker compose down` konteynerləri silir, verilənlər bazasının diskini isə saxlayır. Yalnız sıfırdan başlamaq istədikdə `docker compose down -v` istifadə edin: bu əmr saxlanmış məlumatı da silir.

### Docker olmadan

Python 3.10+ və yerli PostgreSQL lazımdır. PostgreSQL işlədikdən sonra klaster administratoru ilə (məsələn, Ubuntu-da `sudo -u postgres psql`) yalnız ilk dəfə xüsusi rol və baza yaradın:

```sql
CREATE ROLE bookstore LOGIN PASSWORD 'bookstore';
CREATE DATABASE bookstore OWNER bookstore;
```

Layihə qovluğunda:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

export PGHOST=127.0.0.1 PGPORT=5432 PGDATABASE=bookstore PGUSER=bookstore PGPASSWORD=bookstore
python pipeline.py --mode all
python -m unittest discover -s tests
```

Nümunə parol yalnız yerli test üçündür. Mövcud yerli baza istifadə edirsinizsə, bağlantı parametrlərini uyğunlaşdırın və pipeline üçün ayrıca boş baza seçin. `python pipeline.py` (və ya `--mode base`) yalnız əsas yükləməni edir. `--mode incremental` hazır baza tələb edir.

## Məlumatda aşkar olunan problemlər və qərarlar

| Müşahidə | Qərar və səbəb |
| --- | --- |
| Sahələrin kənarında boşluq: 75 şəhər və 4 kateqoriya dəyərində | Oxuyanda kənar boşluqları silirik ki, eyni dəyərlər ayrı qruplar yaratmasın. |
| 326 müştəri sətrində 320 fərqli ID; 6 ID-də ad fərqli, digər sahələr eynidir | Etibarlı ilk sətri saxlayırıq. Hansı adın yeni olduğunu göstərən sahə yoxdur, ona görə təkrarlanan giriş hər dəfə eyni nəticəni verir. |
| Beş boş olmayan e-poçt iki dəfə görünür, amma hər biri eyni müştəri ID-sinə aiddir; 21 e-poçt boşdur | Müştəri açarı e-poçt deyil, ID-dir. Təkrar müştəri sətirləri çıxandan sonra qalan 20 boş e-poçtu `NULL` qoyuruq; bu məlumat analitika üçün vacib deyil. |
| Şəhər variantları: `Bakı/Baki/BAKU/baku`, `Gəncə/Gence/GANJA`, `Sumqayıt/Sumqayit/SUMGAIT`, `Şəki/Sheki`, `Lənkəran/Lenkeran` | Variantları müvafiq olaraq **Bakı**, **Gəncə**, **Sumqayıt**, **Şəki**, **Lənkəran** kimi birləşdiririk ki, eyni şəhərin nəticələri parçalanmasın. |
| Qeydiyyat tarixləri: `yyyy-mm-dd` (180), `dd.mm.yyyy` (77), `dd/mm/yyyy` (69) | Üç formatı açıq şəkildə oxuyub PostgreSQL `date` tipinə çeviririk. Nöqtəli və kəsr xətli formatlarda gün əvvəldədir. |
| Kitab qiymətlərində onluq vergülü (16), `AZN` sonluğu (14), boş qiymət (2) | Vergülü nöqtəyə çeviririk, valyuta sonluğunu silirik, məbləği `Decimal` və PostgreSQL `numeric` kimi saxlayırıq. Boş kataloq qiyməti `NULL` qalır; kitabın özü və etibarlı satışları saxlanır. |
| Kateqoriyalar: `TARIX`, `biznes `, `usaq kitablari`, `BƏDİİ`, `IT` və başqa yazılışlar | Vahid adlar: **Tarix**, **Biznes**, **Uşaq kitabları**, **Bədii ədəbiyyat**, **Texnologiya**. Bu kiçik kataloqda `IT`-ni Texnologiyanın alt mövzusu, `BƏDİİ`-ni isə Bədii ədəbiyyatın qısa adı sayırıq; ayrıca təsnifat verilməyib. |
| Əsas sifariş faylında 25 tam təkrar sətir | Hər tam təkrardan birini emal edirik və sayını jurnala yazırıq. Eyni ID ilə fərqli məzmunlu sətirlər bu faylda yoxdur; bir faylda belə hal olsa, hansı sətrin doğru olduğu bilinmədiyinə görə variantları karantinə göndəririk. |
| Status müxtəlif registrdədir: məsələn, `Completed`, `COMPLETED`, `completed` | Hamısını kiçik hərflə saxlayırıq; yalnız `completed`, `cancelled`, `refunded` qəbul edilir. |
| Tam təkrarlar çıxarılandan sonra əsas sifarişlərdə 18 mənfi miqdar, 44 boş müştəri ID-si, 26 naməlum `P999` məhsulu var | Sətirləri `rejected_rows` cədvəlinə səbəbləri ilə yazırıq; miqdarın işarəsini dəyişmirik və uydurma müştəri və ya məhsul yaratmırıq. Bir sətirdə həm mənfi miqdar, həm də `P999` var: 88 səbəb, 87 sətir. İnkremental faylda ayrıca 1 boş müştəri ID-si var. Boş olmayan bütün müştəri ID-ləri kataloqda tapıldı. |
| Sifariş vaxtı üç formatdadır: `yyyy-mm-dd HH:MM:SS`, `yyyy-mm-ddTHH:MM:SS`, `dd.mm.yyyy HH:MM`; saat qurşağı göstərilməyib | Formatları açıq oxuyuruq, saniyə verilməyibsə `00` götürürük. `timestamp without time zone` mənbənin yerli vaxtını dəyişmədən saxlayır; hesabatda Bakı yerli vaxtını nəzərdə tuturuq, UTC-yə çevirmirik. |
| Əsas sifarişlər 1 avqust–31 oktyabr 2026 aralığındadır; inkremental faylda həm köhnə tarixli status dəyişiklikləri, həm də 1 noyabr sifarişləri var | İnkremental seçim vaxt möhürünə deyil, `order_id`-yə əsaslanır. Maşının cari vaxtına görə filtr yoxdur: bunlar sabit ssenari tarixləridir. |
| Kataloq qiyməti məlum olan sifarişlərdə `unit_price` ilə fərq tapılmadı; kataloq qiyməti olmayan kitablara aid 83 əsas və 2 inkremental sətir var | Gəlir üçün həmişə sifarişdə qeyd olunan `unit_price` istifadə edilir. Kataloq qiyməti sonradan dəyişsə də, əvvəlki satışın məbləği dəyişməməlidir. |

## Model və yükləmə strategiyası

Ulduz sxemində `fact_orders` cədvəlinin hər sətri bu mənbədə bir sifarişə uyğundur. `order_id` əsas açardır; sətirdə vaxt, tarix, müştəri, məhsul, miqdar, sifarişdəki vahid qiymət və cari status saxlanır. Fakt cədvəli üç ölçüyə xarici açarlarla bağlanır:

| Cədvəl | Açar və məzmun |
| --- | --- |
| `dim_customer` | `customer_id`: ad, şəhər, qeydiyyat tarixi, e-poçt |
| `dim_product` | `product_id`: kitab adı, kateqoriya, kataloq qiyməti |
| `dim_date` | `date_key`: etibarlı sifarişlərin təqvim günü; aylıq qruplaşdırma bu tarixdən alınır |
| `rejected_rows` | `(source_file, source_row)`: karantinə düşmüş CSV qeydinin sıra nömrəsi (başlıq 1 sayılır), səbəblər və xam sətir; hesabatlara daxil deyil |

Bu struktur eyni şəhər və kateqoriya dəyərlərini hər sifarişdə təkrarlamadan tarix, məhsul və müştəri üzrə qruplaşdırmağa imkan verir.

- **Əsas yükləmə** beş cədvəli bir tranzaksiyada təmizləyir (`TRUNCATE`) və ilk üç fayldan yenidən qurur. Eyni fayllarla nəticə eynidir. Əsas rejim əvvəl tətbiq edilmiş artımı da sıfırlayır; yenidən tətbiq etmək üçün `--mode incremental` və ya birbaşa `--mode all` istifadə edin.
- **İnkremental yükləmə** ayrıca tranzaksiyada öz faylının karantin qeydlərini yeniləyir və `INSERT … ON CONFLICT (order_id) DO UPDATE` işlədir. Yeni ID əlavə olunur; etibarlı mövcud ID-də fərqli sahələr yenilənir; eyni sətir dəyişdirilmir. Faylda olmayan sifarişlər silinmir.
- **Keyfiyyət yoxlamaları** hər yükləmədən sonra, həmin tranzaksiya təsdiqlənməmiş işləyir. Fakt cədvəlində sıfır/mənfi miqdar, naməlum məhsul, boş və ya naməlum müştəri, uyğunsuz tarix və təkrar ID sayılır. Sıfırdan fərqli nəticə xəta yaradır və mərhələ geri qaytarılır. Cədvəldə `PRIMARY KEY`, `FOREIGN KEY`, `NOT NULL` və `CHECK` məhdudiyyətləri də var. Hər iki mərhələdə bütün fakt yoxlamalarının nəticəsi 0 oldu; xam sətirlərdəki karantin səbəbləri ayrıca jurnala yazıldı.

| Göstərici | Əsas yükləmə | İnkrementaldan sonra |
| --- | ---: | ---: |
| Müştəri | 320 | 320 |
| Məhsul | 60 | 60 |
| Tarix | 92 | 93 |
| Sifariş | 2313 | 2372 |
| Karantin sətri | 87 | 88 |

İlk inkremental icra 59 sifariş əlavə etdi və 8 köhnə sifarişin statusunu `completed`-dən `refunded`-a dəyişdi. İkinci icrada yeni və ya yenilənən sifariş olmadı, 67 etibarlı sətir dəyişməz qaldı. Əsas və inkremental rejimləri ikişər dəfə icra etdikdə cədvəl sayları və məzmun yoxlama cəmləri müvafiq olaraq eyni qaldı; tam Compose icrasının hesabatları iki icrada eyni oldu.

## SQL nəticələri

**Gəlir:** yalnız hazırkı statusu `completed` olan etibarlı sifarişlərdə `quantity × unit_price` hesablanır. `cancelled` və `refunded` sifarişlər gəlirə daxil edilmir, amma sifariş sayına daxildir. Geri qaytarma köhnə sifarişin ayındakı gəliri azaldır: mənbədə ayrıca geri qaytarma vaxtı və ya ödəniş tarixçəsi yoxdur. Şəhər üzrə müştəri sayı və təkrar sifariş faizi üçün bütün qeydiyyatdan keçmiş müştərilər, o cümlədən sifarişsiz olanlar nəzərə alınır.

### 1. Aylıq gəlir və sifariş sayı — [SQL](sql/01_monthly_sales.sql)

| Ay | Əsas gəlir (AZN) | Əsas sifariş sayı | Son gəlir (AZN) | Son sifariş sayı |
| --- | ---: | ---: | ---: | ---: |
| 2026-08 | 15136.80 | 786 | 15099.80 | 786 |
| 2026-09 | 14396.40 | 731 | 14347.90 | 731 |
| 2026-10 | 14839.60 | 796 | 14788.60 | 796 |
| 2026-11 (yalnız 1 noyabr) | — | — | 935.10 | 59 |

### 2. Gəlirə görə ilk 5 kitab — [SQL](sql/02_top_books.sql)

| Məhsul | Kitab | Əsas gəlir (AZN) | Son gəlir (AZN) |
| --- | --- | ---: | ---: |
| P038 | Kitab 38 | 2100.00 | 2135.00 |
| P022 | Kitab 22 | 1680.00 | 1680.00 |
| P007 | Kitab 7 | 1505.00 | 1540.00 |
| P006 | Kitab 6 | 1345.50 | 1435.20 |
| P053 | Kitab 53 | 1315.60 | 1315.60 |

### 3. Şəhər üzrə gəlir və müştəri sayı — [SQL](sql/03_city_sales.sql)

| Şəhər | Əsas gəlir (AZN) | Son gəlir (AZN) | Müştəri sayı (hər iki mərhələ) |
| --- | ---: | ---: | ---: |
| Bakı | 25098.40 | 25535.70 | 182 |
| Gəncə | 7404.40 | 7470.90 | 55 |
| Sumqayıt | 6885.00 | 7072.50 | 51 |
| Şəki | 3358.20 | 3387.20 | 21 |
| Lənkəran | 1626.80 | 1705.10 | 11 |

### 4. Birdən çox sifariş verən müştərilərin faizi — [SQL](sql/04_repeat_customers.sql)

| Mərhələ | Təkrar sifariş verənlər | Bütün müştərilər | Faiz |
| --- | ---: | ---: | ---: |
| Əsas | 318 | 320 | 99.38% |
| İnkrementaldan sonra | 318 | 320 | 99.38% |

### 5. Hər kateqoriyada gəlirə görə birinci kitab — [SQL](sql/05_category_leaders.sql)

Sorğu `ROW_NUMBER()` pəncərə funksiyasından istifadə edir. Yalnız tamamlanmış sifarişi olan kitablar yarışır. Gəlir bərabərdirsə, sıralamada kiçik məhsul ID-si əvvəl gəlir.

| Kateqoriya | Məhsul | Kitab | Əsas gəlir (AZN) | Son gəlir (AZN) |
| --- | --- | --- | ---: | ---: |
| Bədii ədəbiyyat | P029 | Kitab 29 | 1210.00 | 1188.00 |
| Biznes | P007 | Kitab 7 | 1505.00 | 1540.00 |
| Tarix | P038 | Kitab 38 | 2100.00 | 2135.00 |
| Texnologiya | P022 | Kitab 22 | 1680.00 | 1680.00 |
| Uşaq kitabları | P003 | Kitab 3 | 1144.00 | 1188.00 |

## Daha çox vaxtım olsaydı

- Faylın yoxlama cəmini, yükləmə vaxtını və qəbul/rədd saylarını ayrıca icra jurnalında saxlayardım.
- Mənbədən status dəyişikliyinin vaxtını və ödəniş hadisələrini istəyərdim ki, geri qaytarmanı baş verdiyi ayda ayrıca göstərmək mümkün olsun.
- Fərqli adla təkrarlanan müştərilər üçün mənbə sistemində etibarlı yenilənmə vaxtı və ya düzəliş qaydası müəyyənləşdirərdim.

Sərf olunan vaxt: təxminən 6 saat (datanın araşdırılması, kod, test və README daxil).

AI alətlərindən istifadə: AI-dan (Devin) datadakı problemləri tapmaq, pipeline kodunun və SQL sorğularının ilk variantını yazmaq, README-ni tərtib etmək üçün istifadə etdim; kodu oxuyub başa düşdüm, lokal Docker-də işlədib nəticələri yoxladım.

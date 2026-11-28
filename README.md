# Sistemi për Menaxhimin e Shkollave

## Nisja lokale

1. Instalo Python 3.9+ dhe MySQL 8.0.16+.
2. Krijo një databazë/përdorues MySQL me leje për krijimin dhe ndryshimin e tabelave.
3. Kopjo `.env.example` në `.env`, plotëso kredencialet e MySQL dhe vendos fjalëkalimin fillestar të administratorit. Gjenero një çelës me `python -c "import secrets; print(secrets.token_urlsafe(32))"` dhe vendose te `FLASK_SECRET_KEY`.
4. Instalo varësitë: `python -m pip install -r requirements.txt`.
5. Krijo skemën me `python setup_db.py`.
6. Nise aplikacionin me `python app.py` dhe hape `http://127.0.0.1:5000`.

Fjalëkalimi fillestar i administratorit përdoret vetëm kur ekzekutohet `python setup_db.py`. Pas krijimit të llogarisë, hiqe nga `.env` dhe hyr me kredencialet e konfiguruara. `.env` nuk duhet të publikohet. Për prodhim, përdor HTTPS, cakto `SESSION_COOKIE_SECURE=1`, vendos `FLASK_ENV=production` dhe përdor një server WSGI në vend të serverit të integruar të Flask.

Gjatë kyçjes zgjidhet roli, por serveri e përputh atë me rolin e ruajtur për llogarinë. Regjistrimi i nxënësit krijon llogari menjëherë; aplikimi për mësues nuk ruan fjalëkalim dhe nuk jep qasje derisa administratori ta miratojë. Llogaritë e prindërve nuk regjistrohen publikisht: administratori verifikon prindin, krijon llogarinë dhe lidh vetëm nxënësit përkatës. Prindi sheh vetëm notat, prezencën dhe kalendarin e fëmijëve të lidhur. Fjalëkalimet e përkohshme shfaqen vetëm një herë dhe duhet ndryshuar në hyrjen e parë. Administratori cakton secilin mësues te klasat dhe lëndët përkatëse; paneli dhe API-të e mësuesit kufizohen te këto caktime.

`database_schema.sql` është skema bazë; ekzekuto `python setup_db.py` shprehimisht gjatë konfigurimit ose deployment-it për të aplikuar migrimet. `app.py` dhe importimi WSGI nuk kryejnë DDL. Migrimi `005_security_and_attendance_audit.sql` shton MFA-në, llogaritë aktive, versionimin e sesioneve, rikuperimin e fjalëkalimit dhe historikun e prezencës. Versionet ruhen në tabelën `schema_migrations`, prandaj setup-i përsëritet pa riaplikuar migrimet e përfunduara. Para migrimit të një databaze ekzistuese, krijo një kopje rezervë.

Prezenca e skanuar nga QR lidhet me sesionin konkret të orës; një nxënës mund të ketë disa prezenca në të njëjtën lëndë dhe datë, por vetëm një në secilin sesion. Evidenca manuale ruan kufizimin një regjistrim për lëndë/ditë. Regjistrimet e mëparshme migrrohen pa ndryshuar dhe nuk lidhen prapaveprueshëm me sesione që nuk dihen.

Transferimet e klasës ruhen në `student_class_enrollments`, me emrin e klasës dhe vitin akademik si fotografi historike. Orari javor ruhet në `lesson_schedules`; paneli gjeneron datat e ardhshme për 30 ditë, ndërsa pushimet, anulimet dhe provimet publikohen si ngjarje të veçanta. Mësuesit mund të krijojnë orar vetëm për caktimet e tyre; administratorët mund të caktojnë edhe mësuesin.

### Kopje rezervë dhe verifikim MySQL

Instalo MySQL client tools (duhet të jetë i disponueshëm `mysqldump`) dhe krijo një kopje manuale me `python backup_database.py`. Kopjet vendosen në dosjen lokale të përdoruesit (`%LOCALAPPDATA%\SchoolManagement\backups` në Windows), jo pranë kodit/OneDrive; përdor `--output-dir` vetëm në një destinacion të mbrojtur. Parazgjedhja ruan 30 ditët e fundit dhe pastron vetëm skedarët `.sql` të databazës përkatëse; vendos `BACKUP_RETENTION_DAYS=0` ose përdor `--retention-days 0` për ta çaktivizuar.

Për kopje automatike ditore në Windows, krijo një detyrë në Task Scheduler: Trigger `Daily`; Action `Start a program`, ku `Program/script` është rruga e plotë e `python.exe`, `Add arguments` është `backup_database.py --retention-days 30` dhe `Start in` është dosja e projektit. Krijo detyrë të dytë me Trigger `Every 5 minutes`, Action `send_notification_emails.py`, dhe vendos `If the task is already running: Do not start a new instance`. Konfiguro SMTP vetëm në `.env` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`); TLS është aktiv si parazgjedhje. Pa SMTP, njoftimet brenda panelit vazhdojnë të ruhen, ndërsa dërgimi me email nuk funksionon. Worker-i provon dërgimin deri në pesë herë dhe ruan gabimet e fundit te outbox. Mbaji kopjet në disk të mbrojtur dhe jashtë pajisjes për rikuperim nga humbja e pajisjes.

Dump-i përmban skemën/të dhënat por jo komandat `CREATE DATABASE`/`USE`; kjo ndihmon që prova e rikthimit të mos shkruajë pa dashje në databazën origjinale. Provo rikthimin periodikisht vetëm në një databazë të veçantë testuese: krijoje fillimisht me MySQL, pastaj ngarko dump-in duke specifikuar emrin e databazës testuese te `mysql --defaults-extra-file=... school_restore_test < backup.sql`. Verifiko tabelat, migrimet dhe disa të dhëna të njohura; mos e drejto ndaj databazës aktive.

Testet e zakonshme përdorin DB të simuluar: `python -m unittest discover -s tests -v`. Për provën reale të MySQL, krijo një DB të hedhshme me emër që mbaron në `_test`, vendos kredencialet në `.env` dhe ekzekuto nga PowerShell:

```powershell
$env:DB_NAME = "school_management_test"
$env:RUN_MYSQL_INTEGRATION = "1"
$env:MYSQL_INTEGRATION_CONFIRM = "I_UNDERSTAND_TEST_DATABASE"
python -m unittest discover -s tests -p test_mysql_integration.py -v
```

Prova reale kërkon leje krijimi/migrimi tabelash; ajo shton fixture të përkohshme dhe i pastron pas testit, por ruan migrimet në DB-në e caktuar. Mos e drejto ndaj databazës së prodhimit.

Arsimtari, nxënësi dhe administratori mund të gjenerojnë QR hyrjeje nga një sesion i autentikuar dhe ta skanojnë në pajisje tjetër. Tokeni ka 256 bit entropi, ruhet vetëm si hash në databazë, skadon pas 60 sekondash dhe përdoret vetëm një herë. QR-ja e prezencës është veçmas nga QR-ja e hyrjes.

Administratori dhe arsimtari mund të publikojnë orare mësimore, pushime/festa, anulime, provime dhe njoftime. Publikimet krijojnë njoftime në panel për nxënësit e synuar dhe prindërit e lidhur; email-i dërgohet nga worker-i sipas konfigurimit SMTP. Përdoruesit shohin vetëm njoftimet e llogarisë së tyre, me rifreskim automatik çdo minutë kur paneli është i hapur.

Krijimi, ndryshimi dhe fshirja e notës shkruhen në `grade_change_log` në të njëjtin transaksion me ndryshimin. Ndryshimi/fshirja kërkon arsyetim; administratori mund të shohë historikun e fundit në panelin e administrimit. Prezenca ka audit append-only në `attendance_change_log`; korrigjimet dhe fshirjet kërkojnë arsye, ndërsa QR-ja e nxënësit nuk mund të ndryshojë një prezencë ekzistuese.

API-të që ndryshojnë të dhëna kërkojnë token CSRF. Hyrjet e dështuara kufizohen për llogari dhe adresë IP, ndërsa veprimet administrative ruhen te `audit_logs`. Administratori mund të aktivizojë MFA TOTP me aplikacion autentifikues; sekreti ruhet i enkriptuar me `FLASK_SECRET_KEY`, e cila duhet të jetë e qëndrueshme dhe të ruhet në mënyrë të sigurt. Ndryshimi i këtij çelësi pa migrim të sekreteve bllokon verifikimin MFA. Sesionet skadojnë pas 8 orësh. Çaktivizimi e bllokon sesionin në kërkesën e ardhshme private dhe anulon tokenët aktivë QR/rikuperimit.

Nëse administratori humb pajisjen TOTP, nuk ka anashkalim MFA nga faqja e kyçjes; pas verifikimit të identitetit, administratori i MySQL duhet të pastrojë konfigurimin MFA të atij përdoruesi dhe administratori duhet ta regjistrojë përsëri.

Rikuperimi i fjalëkalimit përdor token hash njëpërdorimësh me afat 30 minuta dhe kufizim kërkesash. Lidhja dërgohet nga `send_notification_emails.py`; vendos `PUBLIC_BASE_URL` në `.env` te origjina publike e aplikacionit dhe konfiguro SMTP. Për reset-email, worker-i ruan payload-in e radhës të enkriptuar dhe e fshin pas dërgimit.

## Stack-u dhe organizimi i kodit

- `app.py`: hyrja e aplikacionit dhe nisja lokale; nuk ekzekuton migrime.
- `school_app/__init__.py`: konfigurimi i Flask-it, middleware dhe regjistrimi i blueprint-eve.
- `school_app/routes/`: endpoint-et e autentikimit, paneleve, menaxhimit dhe QR/prezencës.
- `school_app/routes/notifications.py` dhe `school_app/notification_service.py`: inbox-i i përdoruesit dhe radhitja e njoftimeve.
- `school_app/common.py`: validimet, autentikimi dhe ndihmësit e përbashkët.
- `school_app/database_setup.py`: krijimi/migrimi fillestar i tabelave; `database.py` mban lidhjen dhe konfigurimin MySQL.
- `setup_db.py`: komandë eksplicite për setup/migrime para deployment-it.
- `send_notification_emails.py`: worker-i i veçantë për dërgimin me SMTP dhe riprovimet.
- `backup_database.py`: kopjet MySQL dhe pastrimi i kopjeve përtej afatit të ruajtjes.
- `templates/index.html`: struktura HTML; `static/css/app.css`: stilet; `static/js/`: JavaScript-i i ndarë sipas funksionit.

## Stack-u i implementuar

- **Backend:** Flask dhe API JSON.
- **Frontend:** HTML, JavaScript dhe Tailwind CSS.
- **Databaza:** MySQL/InnoDB.
- **Autentikimi:** Sesione Flask me cookie HTTP-only/SameSite dhe fjalëkalime të hash-uara me bcrypt.
- **Organizimi:** `database.py` centralizon konfigurimin e DB-së; `permissions.py` kontrollon caktimet e mësuesve; ndryshimet e roleve ruhen te `migrations/`.

Testet automatike ekzekutohen me `python -m unittest discover -s tests -v`. Ato përdorin databaza të simuluara për endpoint-et; verifikimi i plotë me MySQL kërkon kredenciale lokale të vlefshme në `.env`.


---

## 1. Përshkrimi i Problemit dhe Përdoruesve

### 1.1 Përshkrimi i Problemit
Instancat arsimore përballen me sfida të shumta logjistike dhe administrative për shkak të përdorimit të sistemeve të fragmentuara ose proceseve manuale në letër. Mungesa e një platforme të centralizuar sjell vonesa në përpunimin e të dhënave, gabime njerëzore në vlerësim dhe mungesë transparence mes stafit akademik, nxënësve dhe prindërve.

Sistemi për Menaxhimin e Shkollave (SMS) adreson dhe zgjidh specifikisht këto problematika:
* **Mungesa e transparencës:** Prindërit nuk kanë qasje në kohë reale te notat, mungesat dhe ecuria e fëmijëve.
* **Mbingarkesa administrative:** Mësimdhënësit shpenzojnë kohë të çmuar duke menaxhuar regjistra fizikë dhe procese manuale.
* **Vështirësia në komunikim:** Komunikimi mes shkollës dhe familjes mbështetet në metoda jo-zyrtare dhe jo-efektive.
* **Menaxhimi i pasigurt i të dhënave:** Arkivimi fizik rrit rrezikun e humbjes ose dëmtimit të të dhënave akademike.

### 1.2 Përdoruesit Kryesorë (Rolet)
* **Administratori:** Menaxhon përdoruesit (shton/fshin mësues, nxënës, prindër), definon strukturën e shkollës, krijon klasat dhe lëndët përkatëse.
* **Arsimtari / Mësuesi:** Regjistron dhe përditëson notat, vendos mungesat ditore dhe publikon njoftime zyrtare për klasat që mbulon.
* **Nxënësi / Prindi:** Shikon në kohë reale pasqyrën e notave, evidencën e mungesave, orarin e mësimit dhe ecurinë e përgjithshme akademike.

---

## 2. Kërkesat e Sistemit

### 2.1 Kërkesat Funksionale (FR)
* **FR-01 (Autentikimi dhe Autorizimi - RBAC):** Përdoruesi i autentikuar (Admin, Mësues, Nxënës, Prind) mund të kyçet me email/password dhe ridrejtohet automatikisht te dashboard-i përkatës sipas rolit.
* **FR-02 (Menaxhimi i Të Dhënave Bazë):** Mundëson regjistrimin, përditësimin dhe fshirjen e profilit të nxënësve, arsimtarëve, klasave dhe lëndëve mësimore.
* **FR-03 (Menaxhimi i Notave dhe Mungesave):** Arsimtari ka të drejtë të regjistrojë, ndryshojë dhe arkivojë notat si dhe të evidencojë mungesat (të arsyetuara / paarsyetuara).
* **FR-04 (Pasqyra dhe Raportet):** Nxënësi dhe prindi mund të shohin pasqyrën e notave, mesataren dhe historikun e mungesave në kohë reale.

### 2.2 Kërkesat Jofunksionale (NFR)
* **NFR-01 (Siguria):** Fjalëkalimet ruhen të hash-uara me bcrypt; endpoint-et private kërkojnë sesion të autentikuar dhe rolet kontrollohen në server.
* **NFR-02 (Performanca):** Koha e përgjigjes së API-së (response time) duhet të jetë nën 200ms për kërkesat standarde në kushte normale ngarkese.
* **NFR-03 (Usability & Responsiveness):** Ndërfaqja e përdoruesit duhet të jetë responsive dhe plotësisht e përdorshme në pajisje mobile për të gjitha funksionet kryesore.

---

## 3. Dizajni Teknik (Tech Stack & Arkitektura)

### Stack-u Teknologjik i Implementuar
* **Frontend:** HTML, JavaScript dhe Tailwind CSS.
* **Backend:** Python 3 dhe Flask.
* **Databaza:** MySQL/InnoDB.

### Arkitektura e Sistemit (3 shtresa)
1. **Presentation Layer:** HTML në `templates/index.html`, stilet në `static/css/app.css` dhe modulet JavaScript në `static/js/`.
2. **Application Layer:** aplikacioni Flask dhe endpoint-et REST/JSON në `school_app/`, të ndara në blueprints sipas funksionit.
3. **Data Layer:** konfigurimi/lidhja MySQL në `database.py`, inicializimi në `school_app/database_setup.py` dhe skema në `database_schema.sql`.

---

## 4. Modeli Fillestar i Databazës

### Entitetet Kryesore dhe Fushat
* **`Users`**
  * `id`: PK
  * `email`, `password_hash`, `role` (Admin, Teacher, Student, Parent), `created_at`
* **`Profiles`**
  * `id`: PK
  * `user_id`: FK (references Users.id)
  * `first_name`, `last_name`, `phone`, `address`
* **`Classes`**
  * `id`: PK
  * `class_name`, `grade_level`, `academic_year`
* **`Subjects`**
  * `id`: PK
  * `title`, `code`
* **`Grades`**
  * `id`: PK
  * `student_id`: FK (references Users.id)
  * `subject_id`: FK (references Subjects.id)
  * `grade_value`, `date_assigned`
* **`Attendances`**
  * `id`: PK
  * `student_id`: FK (references Users.id)
  * `subject_id`: FK (references Subjects.id)
  * `date`, `status` (Present/Absent)

### Arsyetimi i Relacioneve
* **`Users` -> `Grades` / `Attendances` (Relacion 1:N):** Një User (Student) mund të ketë shumë nota dhe evidenca mungesash të lidhura me profilin e tij.
* **`Subjects` -> `Grades` (Relacion 1:N):** Një Subject mund të ketë shumë nota të caktuara për nxënës të ndryshëm përgjatë vitit shkollor.

---

## 5. Plani i Punës dhe Milestones

* **Faza 1 - Analiza & Dizajni:** Specifikimi i kërkesave, arkitektura e sistemit, modeli i databazës dhe konfigurimi i GitHub Repository.
* **Faza 2 - Backend & Databaza:** Skema MySQL, autentikimi me sesione dhe endpoint-et CRUD.
* **Faza 3 - Frontend & Integrimi:** Ndërfaqja HTML/JavaScript, integrimi me REST API dhe demonstrimi i rrjedhës kryesore të punës.
* **Faza 4 - Testimi & Deploy:** Testimi i sistemit, rregullimi i bug-eve, kontrollet e sigurisë dhe deployment në mjedisin e prodhimit.

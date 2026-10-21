# Sistemi për Menaxhimin e Shkollave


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
* **NFR-01 (Siguria):** Fjalëkalimet e përdoruesve ruhen në databazë vetëm në formë të hash-uar (Bcrypt) dhe endpoint-et private kërkojnë verifikim strikt me JWT.
* **NFR-02 (Performanca):** Koha e përgjigjes së API-së (response time) duhet të jetë nën 200ms për kërkesat standarde në kushte normale ngarkese.
* **NFR-03 (Usability & Responsiveness):** Ndërfaqja e përdoruesit duhet të jetë responsive dhe plotësisht e përdorshme në pajisje mobile për të gjitha funksionet kryesore.

---

## 3. Dizajni Teknik (Tech Stack & Arkitektura)

### Stack-u Teknologjik
* **Frontend:** React.js (TypeScript) & Tailwind CSS – Për ndërtimin e ndërfaqeve dinamike, interaktive dhe të përshtatshme për çdo ekran.
* **Backend:** Node.js (Express.js) – Për ndërtimin e një REST API të shpejtë, të sigurt dhe modular.
* **Databaza:** PostgreSQL / MySQL – Databazë relacionale me integritet të lartë për ruajtjen e të dhënave me struktura dhe relacione të qarta.

### Arkitektura e Sistemit (3-Tier Architecture)
1. **Presentation Layer (Frontend):** React.js / TypeScript + Tailwind CSS
2. **Application Layer (Backend):** Node.js / Express.js API Gateway (Auth Module | Academic Module | Reports Module)
3. **Data Layer (Database):** PostgreSQL / MySQL Relational DB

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
* **Faza 2 - Backend & Databaza:** Krijimi i skemës reale të databazës, implementimi i autentikimit me JWT dhe zhvillimi i endpoint-eve CRUD.
* **Faza 3 - Frontend & Integrimi:** Ndërtimi i ndërfaqes (UI) në React, integrimi i plotë me REST API dhe demonstrimi i rrjedhës kryesore të punës.
* **Faza 4 - Testimi & Deploy:** Testimi i sistemit, rregullimi i bug-eve, kontrollet e sigurisë dhe deployment në mjedisin e prodhimit.

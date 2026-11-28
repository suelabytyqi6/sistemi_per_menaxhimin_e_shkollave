# Sistemi për Menaxhimin e Shkollave

Ky projekt është një aplikacion web i menaxhimit të shkollës, i zhvilluar me Python, Flask dhe MySQL. Sistemi përdoret nga administratori, mësuesit, nxënësit dhe prindërit dhe mbështet proceset kryesore të shkollës në një platformë të vetme.

## Fazat e zhvillimit

### Faza e parë - Bazat e sistemit

Në fazën e parë u realizua struktura bazë e aplikacionit dhe lidhja me MySQL. U krijuan tabelat për përdoruesit, klasat, lëndët, nxënësit, orarin dhe prezencën. U implementua gjithashtu regjistrimi i përdoruesve dhe hynja në sistem me role të ndryshme.

### Faza e dytë - Menaxhimi shkollor

Në fazën e dytë u shtuan funksionalitetet për menaxhimin e lëndëve, klasave dhe nxënësve. U realizua paneli i administratorit, menaxhimi i notave dhe prezencës, lidhja e prindit me nxënësin dhe shfaqja e të dhënave sipas rolit të përdoruesit.

### Faza e tretë - Automatizimi dhe raportimi

Në fazën e tretë sistemi u zgjerua me funksionalitete të avancuara. U implementua regjistrimi i prezencës përmes QR, kalendari shkollor, orari i klasave, orët e anuluara dhe të zhvendosura, detyrat e shtëpisë, nënshkrimet digjitale dhe njoftimet me email.

Në këtë fazë u realizua edhe eksportimi i raporteve në CSV dhe PDF. Pjesa e sigurisë u përmirësua me hashimin e fjalëkalimeve, kontrollimin e qasjes sipas roleve dhe regjistrimin e veprimeve kryesore në audit log.

### PWA për pajisje celulare

Aplikacioni përfshin një PWA (Progressive Web App) dhe mund të hapet në një dritare të pavarur si aplikacion celular. Përdoruesi mund ta instalojë nga Chrome ose Safari, ndërsa ndërfaqja për celularët përfshin butona dhe tabela më të lehta për përdorim me prekje.

PWA përmban manifest, ikonë aplikacioni, konfigurim standalone dhe service worker për cache të pamjeve kryesore. Të dhënat nga API-të nuk ruhen offline; për të funksionuar me të dhëna të freskëta, pajisja duhet të ketë lidhje me serverin.

## Punimet e realizuara

### Përdoruesit dhe autentikimi

- Regjistrimi i përdoruesve me rolet administrator, mësues, nxënës dhe prind
- Hyrja në sistem me email dhe fjalëkalim
- Shndërrimi i fjalëkalimeve në hash para ruajtjes në bazën e të dhënave
- Aktivizimi i llogarive të reja nga administratori
- Kufizimi i veprimeve sipas rolit të përdoruesit
- Regjistrimi i veprimeve kryesore në tabelën e auditimit

### Administrimi i shkollës

- Krijimi, ndryshimi dhe fshirja e klasave
- Krijimi, ndryshimi dhe fshirja e lëndëve
- Shtimi dhe menaxhimi i nxënësve
- Menaxhimi i roleve dhe statusit të përdoruesve
- Lidhja e prindërve me nxënësit
- Menaxhimi i orarit shkollor
- Menaxhimi i kalendarit dhe ngjarjeve shkollore
- Menaxhimi i orëve të anuluara ose të zhvendosura

### Prezenca

- Regjistrimi manual i prezencës
- Krijimi i një sesioni prezence me QR për një klasë dhe lëndë
- Regjistrimi i nxënësve si të pranishëm, me vonesë ose të munguar
- Shënimi i metodës së prezencës: QR ose manual
- Shfaqja e prezencës sipas nxënësit, klasës, lëndës dhe datës

### Notat dhe detyrat

- Futja e notave nga mësuesi
- Lidhja e notës me nxënësin, lëndën dhe mësuesin
- Vendosja e llojit të vlerësimit dhe të komentit
- Krijimi i detyrave të shtëpisë për klasë dhe lëndë
- Vendosja e datës së dorëzimit
- Dorëzimi i detyrave nga nxënësi me tekst ose link
- Vlerësimi i dorëzimit nga mësuesi dhe dhënia e përshtypjes

### Funksionalitete shtesë

- Ruajtja e planprogramit vjetor për lëndët
- Shfaqja e orarit dhe të ngjarjeve
- Nënshkrimi digjital i dokumenteve
- Njoftimet në panel dhe dërgimi i njoftimeve me email përmes SMTP
- Eksportimi i notave në CSV
- Eksportimi i prezencës në CSV
- Gjenerimi i raporteve individuale dhe përmbledhëse në PDF

## Rolet e sistemit

| Roli | Aksesi kryesor |
|---|---|
| Administrator | Menaxhon përdoruesit, klasat, lëndët, nxënësit, orarin dhe raportet |
| Mësues | Regjistron prezencën, jep nota dhe menaxhon detyrat e shtëpisë |
| Nxënës | Shikon notat, prezencën, detyrat dhe informacionet e klasës |
| Prind | Shikon të dhënat dhe njoftimet e nxënësit të lidhur me të |

## Teknologjitë

- Python
- Flask
- MySQL
- HTML5
- CSS3
- JavaScript
- MySQL Connector for Python
- Werkzeug
- ReportLab

## Struktura e projektit

```text
app.py              Backend-i, API-të dhe logjika kryesore
auth.py             Kontrollimet e autentikimit
notifier.py         Njoftimet dhe dërgimi i email-it
schema.sql          Strukturat dhe tabelat e databazës
seed_admin.py       Të dhënat fillestare dhe llogaritë demo
test_app.py         Testet e aplikacionit
requirements.txt    Varësitë e Python-it
templates/index.html Ndërfaqja kryesore
static/app.js        JavaScript-i i aplikacionit
static/style.css     Stilet e ndërfaqes
```

## Kërkesat

- Python 3.10 ose më i ri
- MySQL ose MariaDB
- XAMPP, MySQL Workbench ose një server tjetër MySQL
- Kamerë vetëm për testimin e identifikimit me QR

## Instalimi

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Konfigurimi

Krijoni `.env` në rrënjë të projektit:

```dotenv
SECRET_KEY=vendosni-nje-celes-të-forte

DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=school_management_db

LOW_GRADE_THRESHOLD=50
ADMIN_NOTIFICATION_EMAIL=administratori@example.com

SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=
SMTP_FROM=
```

Importoni fillimisht skedarin `schema.sql` në MySQL.

## Krijimi i të dhënave demo

```powershell
python seed_admin.py
```

Skedari krijon llogari demo për të katër rolet, së bashku me klasa, lëndë, orar, nxënës, nota, prezenca dhe ngjarje demonstrimi.

Llogaria kryesore e administratorit:

```text
Email: admin@shkolla.edu
Fjalëkalimi: Admin12345!
```

## Nisja

```powershell
python app.py
```

Hapni në browser:

```text
http://127.0.0.1:5000
```

Kontrolli i databazës:

```text
http://127.0.0.1:5000/api/health/db
```

## Testimi

```powershell
python -m unittest -v test_app.py
```

Testet kontrollojnë hyrjen në sistem, raportet CSV dhe PDF, menaxhimin e klasave, operacionet CRUD dhe autorizimin sipas roleve.

## Siguria

- Fjalëkalimet ruhen të koduara
- Aksesi kontrollohet sipas rolit
- Sesionet përdorin kontroll të HTTP-only dhe SameSite
- Veprimet kryesore ruhen në logun e auditimit
- Kredencialet lokale ruhen në `.env`
- Kredencialet demo duhet të ndryshohen para përdorimit real
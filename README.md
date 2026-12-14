# KIRI publiskā karte

GitHub Pages karte rāda KIRI 1 × 1 km režģi, sniega prognozi, augsnes sasalumu un izkliedes riska skatu. **Kāpēc? → Mitrums** sadaļā ir H SAF H28 virskārtas mitruma novērojumi un atsevišķi ieslēdzama LVĢMC nokrišņu prognoze. Šie mitruma dati vēl netiek izmantoti kopējā izkliedes riska aprēķinā.

## H SAF H28 virskārtas mitrums

Avots: [H SAF H28 ASCAT surface soil moisture](https://user.eumetsat.int/catalogue/EO%3AEUM%3ADAT%3A1032). `KIRI_2/scripts/build_moisture_archive.py` paraugo faktiskos H28 novērojumus KIRI šūnu centros, saglabājot apstrādes un zemes seguma karodziņus. `scripts/import_hsaf.py` pārnes atvasinātos pārlidojumu failus un vēsturi uz `data/hsaf/`. Jauni pārlidojumi tiek publicēti pēc importēšanas un commit.

Noklusējuma kartē redzams katras šūnas jaunākais novērojums no pēdējām 72 stundām, kā arī izvēlētās šūnas iepriekšējais pārlidojums. Var izvēlēties saglabātu pārlidojumu un apskatīt H28 vēsturi. Vērtības ir **relatīvais augsnes piesātinājums procentos**. Karte rāda kvalitātes karodziņu, zemes seguma klasi, satelītu un novērojuma laiku. H28 vērtībām netiek lietota cita produkta SWI010 klimatoloģija.

## LVĢMC nokrišņu prognoze

Mitruma sadaļā var ieslēgt atsevišķu [LVĢMC “Nokrišņi, 1 st.”](https://dati.gov.lv/dati/dataset/telpiskas-meteorologiskas-prognozes/resource/26130597-5c83-4e9c-a75a-ef448ea1e9fe) slāni. Izvēle rāda 24, 48, 72 vai 120 stundu kumulatīvo daudzumu milimetros no norādītā pilnās stundas sākuma. Slānis neietekmē H28 novērojumus vai izkliedes riska aprēķinu.

`scripts/update_precipitation.py` lejupielādē vienu pilnu `tp.csv` versiju, pārbauda parametru, punktus, laika rindas un vērtības, tad publicē kompaktu četru periodu datni `data/precipitation/forecast.json`. KIRI šūnas sasaista ar tuvāko LVĢMC punktu, atkārtoti izmantojot sniega prognozes punktu izkārtojumu un ģeometriju `data/snow/layouts/<hash>`. Neapstrādātais CSV netiek publicēts.

LVĢMC pirmajām aptuveni 60 stundām dod stundas vērtības, vēlāk tikai vienu vērtību ik pēc trīs stundām. Parametrs joprojām ir nosaukts par **vienas stundas nokrišņu daudzumu**. Aprēķinā katras pieejamās vērtības intervāls tiek ņemts vērā pēc pārklāšanās ar izvēlēto periodu; trīs stundu posmā pieņem nemainīgu intensitāti starp prognozes laikiem. Tādēļ garāko periodu summas ir aplēses. CSV nedod atsevišķu meteoroloģiskā cikla identifikatoru: katrs avota fails tiek apstrādāts atomāri, un sniega un nokrišņu versijas netiek matemātiski apvienotas. Kartes “izdošanas” laiks ir avota datnes `Last-Modified` publicēšanas laiks.

`.github/workflows/lvgmc-forecasts.yml` ik pēc trim stundām vienā darbplūsmā atjaunina sniegu un nokrišņus. Ja viena avota pārbaude neizdodas, tā pēdējais derīgais fails paliek publicēts. `data/precipitation/status.json` nodod atjaunošanas kļūdas brīdinājumu kartei. Pārbaudes: `python scripts/test_update_precipitation.py`, `python scripts/audit_public.py` un `python scripts/build_pages.py`.

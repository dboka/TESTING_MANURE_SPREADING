# KIRI publiskā karte

GitHub Pages karte rāda KIRI 1 × 1 km režģi, sniega prognozi, augsnes sasalumu un izkliedes riska skatu. **Kāpēc? → Mitrums** sadaļā ir H SAF H28 virskārtas mitruma novērojumi un atsevišķi ieslēdzama LVĢMC nokrišņu prognoze. Šie mitruma dati vēl netiek izmantoti kopējā izkliedes riska aprēķinā.

## H SAF H28 virskārtas mitrums

Avots: [H SAF H28 ASCAT surface soil moisture](https://user.eumetsat.int/catalogue/EO%3AEUM%3ADAT%3A1032). `scripts/update_hsaf_h28.py` katru nakti paņem jaunās Latviju pārklājošās E054N024 un E060N024 NetCDF datnes no H SAF FTP, paraugo tās KIRI šūnu centros un saglabā apstrādes un zemes seguma karodziņus. Jaunie pārlidojumi tiek saspiesti un pievienoti `data/hsaf/overpasses/`; jau publicētie netiek dzēsti. Dienu novērojumu rindas tiek papildinātas `data/hsaf/recent_history/`. Darbplūsmai vajadzīgi GitHub repozitorija noslēpumi `HSAF_USER` un `HSAF_PASSWORD`.

Noklusējuma kartē redzams katras šūnas jaunākais novērojums no pēdējām 72 stundām, kā arī izvēlētās šūnas iepriekšējais pārlidojums. Var izvēlēties saglabātu pārlidojumu un apskatīt H28 vēsturi. Vērtības ir **relatīvais augsnes piesātinājums procentos**. Karte rāda kvalitātes karodziņu, zemes seguma klasi, satelītu un novērojuma laiku. H28 vērtībām netiek lietota cita produkta SWI010 klimatoloģija.

Mitruma sadaļas slēdzis **Rādīt H SAF H28 kartē** ļauj paslēpt satelīta slāni. Ieslēdzot nokrišņu prognozi, H28 slānis tiek izslēgts; ieslēdzot H28, nokrišņu slānis tiek izslēgts. Tādējādi kartē redzams izvēlētais datu slānis.

## LVĢMC nokrišņu prognoze

Mitruma sadaļā var ieslēgt atsevišķu [LVĢMC “Nokrišņi, 1 st.”](https://dati.gov.lv/dati/dataset/telpiskas-meteorologiskas-prognozes/resource/26130597-5c83-4e9c-a75a-ef448ea1e9fe) slāni. Izvēle rāda 24, 48, 72 vai 120 stundu kumulatīvo daudzumu milimetros no norādītā pilnās stundas sākuma. Slānis neietekmē H28 novērojumus vai izkliedes riska aprēķinu.

`scripts/update_precipitation.py` lejupielādē vienu pilnu `tp.csv` versiju, pārbauda parametru, punktus, laika rindas un vērtības, tad publicē kompaktu četru periodu datni `data/precipitation/forecast.json`. KIRI šūnas sasaista ar tuvāko LVĢMC punktu, atkārtoti izmantojot sniega prognozes punktu izkārtojumu un ģeometriju `data/snow/layouts/<hash>`. Neapstrādātais CSV netiek publicēts.

LVĢMC pirmajām aptuveni 60 stundām dod stundas vērtības, vēlāk tikai vienu vērtību ik pēc trīs stundām. Parametrs joprojām ir nosaukts par **vienas stundas nokrišņu daudzumu**. Aprēķinā katras pieejamās vērtības intervāls tiek ņemts vērā pēc pārklāšanās ar izvēlēto periodu; trīs stundu posmā pieņem nemainīgu intensitāti starp prognozes laikiem. Tādēļ garāko periodu summas ir aplēses. CSV nedod atsevišķu meteoroloģiskā cikla identifikatoru: katrs avota fails tiek apstrādāts atomāri, un sniega un nokrišņu versijas netiek matemātiski apvienotas. Kartes “izdošanas” laiks ir avota datnes `Last-Modified` publicēšanas laiks.

`.github/workflows/lvgmc-forecasts.yml` katru nakti plkst. 02.35 UTC (04.35 Latvijas ziemas laikā, 05.35 vasaras laikā) atjaunina sniegu, nokrišņus un H28 neatkarīgi. Prognožu avota versijas glabājas saspiestā veidā `data/forecast_history/versions/`, nakts ieraksti — `data/forecast_history/index.json`; tie apskatāmi arī [prognožu vēstures lapā](forecast-history.html). H28 pārlidojumi un dienu rindas paliek `data/hsaf/`. Ja kāds avots neizdodas, publicētie dati saglabājas un `data/nightly/status.json` reģistrē kļūdu; karte brīdina par novecojušu prognozi vai H28 novērojumu. Privātās CLIDATA datubāzes sasaluma novērojumi šajā plūsmā netiek atjaunināti. Pārbaudes: `python scripts/test_update_precipitation.py`, `python scripts/audit_public.py` un `python scripts/build_pages.py`.

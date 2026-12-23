# Saglabāta KIRI arhīva versija

Automātiskā datu iegūšana un publicēšana ir izslēgta. Kartes vērtējuma laiks ir fiksēts saglabāšanas brīdī.

Operatīvā vietne: https://dboka.github.io/Izstrade_kutsmesli/

---

# KIRI publiskā karte

GitHub Pages karte rāda KIRI 1 × 1 km režģi, sniega prognozi, augsnes sasalumu un izkliedes riska skatu. **Sasalums / Sniegs → Izpētes un papildu slāņi → Mitruma datu slāņi** sadaļā ir ECMWF IFS 0–7 cm mitruma prognoze, H SAF H28 novērojumi un LVĢMC nokrišņu prognoze. Šie mitruma dati vēl netiek izmantoti kopējā izkliedes riska aprēķinā. Četras operatīvās pārbaudes dienā un to arhīvs ir aprakstīti [darbības dokumentācijā](docs/OPERATIONS.md).

## Saskarne un īsā pamācība

Ievads katrā lapas atvēršanā un pārlādē apkopo izkliedes ierobežojumus un piedāvā īsu pamācību. Sniegam un sasalumam ir atsevišķas pogas; mitruma skats ir bloķēts izstrādes stadijā; datu avotu aktualitāte pieejama katrā skatā. Satelītu mitruma slāņi ir saglabāti izpētei. Mitruma skata nokrišņu realizācija ir saglabāta, bet aktivizācija pagaidām ir bloķēta. Agrāko operatīvo arhīvu vērtējumi saglabāti sākotnējā versijā. [Saskarne, tvērums un pārbaudes](docs/INTERFACE.md).

## V4 sasaluma modelis un riska laika slīdnis

Kartē ieviests V4 ar **atkušanas koeficientu 3** un **sasaluma indeksa griestiem 436 °C·h**. Apakšējais **Riska laiks** slīdnis rāda kopējo izkliedes risku no **2026. gada 1. novembra**, četrus stāvokļus dienā (00:00, 06:00, 12:00 un 18:00 Latvijas laikā). Pēdējā pozīcija un poga **Aktuāli** atgriež jaunāko karti. Novērojumu integrācija un iesildīšana sākas 1. augustā.

Vēstures kartē sasalums ir V4 pārrēķins no novērojumiem līdz izvēlētajam termiņam. Sniegam pievieno jaunāko saglabāto prognozi, kura bija pieejama līdz šim laikam, satur izvēlēto stundu un nav novecojusi. Ja sniega prognozes nav, sasaluma ierobežojums joprojām iekrāso šūnu sarkanu; bez zināma ierobežojuma vai brīdinājuma kopējais risks ir pelēks. Trūkstoša prognoze netiek uzskatīta par 0 cm. **Sasalums** rāda tā paša V4 termiņa kategoriju un šūnas aprēķinus.

2026. gada 22. decembra ieviešanā pārrēķināti **207 sešu stundu termiņi** visām **64 579 šūnām**, līdz 22.12. plkst. 12:35. Agrākie dienas termiņi un izvēlnes sasaistes arī pārrēķinātas V4; operatīvo avotu nemaināmie arhīvi saglabāti. Turpmāk autorizētās darbstacijas `publish_thermal_local.py` turpina ar V4 konfigurāciju un kontrolpunktu. GitHub saņem atvasinātus rezultātus; tam nav vajadzīgs novērojumu datubāzes pieslēgums.

[Metodoloģija](FROST_METHODOLOGY.md). Modeļa versijas maiņai paredzēts `scripts/rebuild_thermal_history.py --start 2026-11-01T00:00:00+02:00`: viena nepārtraukta stundas integrācija, konfigurācijai atbilstošs kontrolpunkts un atsevišķa versijas mape. Skripts atsakās pārrakstīt jau pabeigtu šīs versijas pārrēķinu.

## Copernicus SSM klimatoloģija

**Sasalums / Sniegs → Izpētes un papildu slāņi → Mitruma datu slāņi** noklusējumā rāda vienu Copernicus SSM v1 novērojumu pārklājumu — jaunāko dienu ar derīgiem mērījumiem Latvijā. Izvēlnē var pārslēgt dienas produktus **no 2026. gada 3. decembra**; nav dažādu dienu salikuma, un šūna bez izvēlētās dienas mērījuma paliek tukša. Klikšķis uz grida salīdzina tieši izvēlēto novērojumu ar **2016–2025** P10–P90/P25–P75 joslām un sezonālo mediānu, izceļot izvēlēto datumu grafikā. Atsauce ir fiksēti desmit gadi; ±15 dienu logs un vismaz 20 paraugi no 5 gadiem. Dienas produkts nenorāda precīzu pārlidojuma laiku.

Ārējais arhīvs glabā tikai Latvijas režģī paraugotas sākotnējās vērtības un avotu kontrolsummas. Vietne ielādē saspiestas klimatoloģijas un mēnešu rindas tikai izvēlētajai pašvaldībai. `scripts/ssm_archive.py` nodrošina atsākamu pilno iegūšanu, `scripts/update_ssm.py` papildina nesenos novērojumus esošajā operatīvajā darbplūsmā ar `CDSE_USER` un `CDSE_PASSWORD` Actions noslēpumiem. Pilns apraksts un binārie formāti: [SSM metodoloģija](SSM_METHODOLOGY.md).

## ECMWF IFS augsnes mitruma prognoze

Avots: [ECMWF Open Data IFS](https://www.ecmwf.int/en/forecasts/datasets/open-data), parametrs `vsw`, `levtype=sol`, `levelist=1` (0–7 cm), izšķirtspēja `0p1` (0,1°). `scripts/update_ifs.py` ar `ecmwf-opendata` lejupielādē jaunāko pilno 00, 06, 12 vai 18 UTC ciklu GRIB2 formātā — 0–72 h ik pēc 3 h. Dekodēšana ar ecCodes atlasa tikai Latvijai vajadzīgos sākotnējos 0,1° punktus. Vērtības ir **volumetriskais augsnes mitrums procentos** (`m³/m³ × 100`), atšķirībā no H28 relatīvā piesātinājuma. `-1` apzīmē NoData, nevis 0 %.

`data/ifs/grid.json` satur KIRI šūnu un IFS punktu sasaisti. Robeža ir veidota no `data/municipalities.geojson`; tiek iekļauta **katra 1 km šūna ar pozitīvu pārklājumu ar Latviju**, arī tās, kuru centrs atrodas ārpus robežas. Attēlojamie poligoni ir nogriezti pie valsts robežas. Esošajiem KIRI šūnu ID ir saglabāta atbilstība; papildu robežšūnām ir negatīvi slāņa ID. Katru šūnu piesaista tuvākajam sākotnējā 0,1° režģa punktam. Tas ir tikai attēlošanas režģis, **nevis fiziska prognozes izšķirtspējas paaugstināšana**.

Slāni ieslēdz ar **Rādīt IFS prognozi kartē**. Slīdnis izvēlas prognozes laiku; šūnas izvēle rāda 72 h diagrammu. Papildu robežšūnai diagramma atveras kartes uznirstošajā logā. H28, IFS un nokrišņu slāņi ir atsevišķi, un vienlaikus kartē redzams viens no tiem. Centrālā operatīvā darbplūsma pārbauda jaunu IFS ciklu četras reizes dienā. `data/ifs/forecast.json` tiek aizstāts tikai pēc pilnas 25 laika soļu un vērtību validācijas. Neveiksmes gadījumā paliek pēdējā derīgā prognoze. Manuāli: `python scripts/update_ifs.py`. Režģa pārbaudei: `python scripts/update_ifs.py --grid-only`.

Kartes veiktspējai aptuveni 63 tūkstošus vienkāršu, pie robežas nogrieztu četrstūru zīmē esošais WebGL slānis; aptuveni 2,4 tūkstošus sarežģītu robežpoligonu zīmē atsevišķs Canvas slānis. Prognozes slīdnis maina krāsu buferi, nepārbūvējot ģeometriju. Ja WebGL nav pieejams, pārskata mērogā Canvas rezerves slānis zīmē šūnas pikseļu taisnstūros, bet tuvākā mērogā izmanto precīzus četrstūrus.

## H SAF H28 virskārtas mitrums

Avots: [H SAF H28 ASCAT surface soil moisture](https://user.eumetsat.int/catalogue/EO%3AEUM%3ADAT%3A1032). `scripts/update_hsaf_h28.py` katru nakti paņem jaunās Latviju pārklājošās E054N024 un E060N024 NetCDF datnes no H SAF FTP, paraugo tās KIRI šūnu centros un saglabā apstrādes un zemes seguma karodziņus. Jaunie pārlidojumi tiek saspiesti un pievienoti `data/hsaf/overpasses/`; jau publicētie netiek dzēsti. Dienu novērojumu rindas tiek papildinātas `data/hsaf/recent_history/`. Darbplūsmai vajadzīgi GitHub repozitorija noslēpumi `HSAF_USER` un `HSAF_PASSWORD`.

Noklusējuma kartē redzams katras šūnas jaunākais novērojums no pēdējām 72 stundām, kā arī izvēlētās šūnas iepriekšējais pārlidojums. Var izvēlēties saglabātu pārlidojumu un apskatīt H28 vēsturi. Vērtības ir **relatīvais augsnes piesātinājums procentos**. Karte rāda kvalitātes karodziņu, zemes seguma klasi, satelītu un novērojuma laiku. H28 vērtībām netiek lietota cita produkta SWI010 klimatoloģija.

Mitruma sadaļas slēdzis **Rādīt H SAF H28 kartē** ļauj paslēpt satelīta slāni. Ieslēdzot citu mitruma vai nokrišņu slāni, H28 slānis tiek izslēgts; ieslēdzot H28, pārējie slāņi tiek izslēgti.

## LVĢMC nokrišņu prognoze

Mitruma sadaļā var ieslēgt atsevišķu [LVĢMC “Nokrišņi, 1 st.”](https://dati.gov.lv/dati/dataset/telpiskas-meteorologiskas-prognozes/resource/26130597-5c83-4e9c-a75a-ef448ea1e9fe) slāni. Izvēle rāda 24, 48, 72 vai 120 stundu kumulatīvo daudzumu milimetros no norādītā pilnās stundas sākuma. Slānis neietekmē H28 novērojumus vai izkliedes riska aprēķinu.

`scripts/update_precipitation.py` lejupielādē vienu pilnu `tp.csv` versiju, pārbauda parametru, punktus, laika rindas un vērtības, tad publicē kompaktu četru periodu datni `data/precipitation/forecast.json`. KIRI šūnas sasaista ar tuvāko LVĢMC punktu, atkārtoti izmantojot sniega prognozes punktu izkārtojumu un ģeometriju `data/snow/layouts/<hash>`. Neapstrādātais CSV netiek publicēts.

LVĢMC pirmajām aptuveni 60 stundām dod stundas vērtības, vēlāk tikai vienu vērtību ik pēc trīs stundām. Parametrs joprojām ir nosaukts par **vienas stundas nokrišņu daudzumu**. Aprēķinā katras pieejamās vērtības intervāls tiek ņemts vērā pēc pārklāšanās ar izvēlēto periodu; trīs stundu posmā pieņem nemainīgu intensitāti starp prognozes laikiem. Tādēļ garāko periodu summas ir aplēses. CSV nedod atsevišķu meteoroloģiskā cikla identifikatoru: katrs avota fails tiek apstrādāts atomāri, un sniega un nokrišņu versijas netiek matemātiski apvienotas. Kartes “izdošanas” laiks ir avota datnes `Last-Modified` publicēšanas laiks.

`.github/workflows/operations.yml` plāno četras pārbaudes dienā pēc Latvijas vietējā laika. LVĢMC sniegs un nokrišņi, H28 un IFS tiek atjaunoti neatkarīgi. GitHub serveris nevar sasniegt CLIDATA datubāzi, tādēļ pēdējais derīgais augsnes temperatūras novērtējums tiek saglabāts un tā novecošana ir redzama kartē. Prognožu avota versijas glabājas saspiestā veidā `data/forecast_history/versions/`, H28 pārlidojumi — `data/hsaf/`, un četri nemaināmi operatīvie momentuzņēmumi dienā — `data/operational/`. Trūkstošs vai novecojis avots netiek pārvērsts par nulles risku. Pārbaudes: `python scripts/test_operational.py`, `node scripts/test_risk_parity.js`, `python scripts/test_update_precipitation.py`, `python scripts/audit_public.py` un `python scripts/build_pages.py`.

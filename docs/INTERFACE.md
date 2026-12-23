# Kartes saskarne · 23.12.2026.

Pieejamie galvenie skati ir **Riska karte**, **Sasalums** un **Sniegs**. Poga **Mitrums** un ievada rinda **Pārmitra augsne** ir bloķētas ar norādi par izstrādes stadiju. Nokrišņu prognozes realizācija ir saglabāta, bet tās aktivizāciju bloķē arī skatu maiņas apstrādātājs. Kartes laika josla saglabā V4 vēsturi. Klikšķis Latvijā pietuvina līdz 1 km režģim un atver izvēlēto šūnu; tās informāciju aizver ar krustiņu vai Escape.

Katrā atvēršanā un pārlādē redzams īss ievads ar augsnes stāvokļiem un izkliedes noteikumiem; aizvēršana netiek saglabāta `localStorage`. Poga **Īsā pamācība** rāda tikai pieejamos skatus un izlaiž bloķēto mitruma modeli. Poga **Pamācība** ievadu atver atkārtoti. Ievada virsraksts sākas ar izkliedes aizliegumiem, bez papildu uzraksta “PIRMS DARBA KARTĒ”.

**Datu atjaunošana** ir pieejama katrā skatā. Atjaunošanas laiks, nākamā pārbaude un avotu laiki nāk no `data/operational/status.json`. Aktualitātes sliekšņus pārbauda arī pret pārlūka pašreizējo laiku. Novecojis statusa fails netiek rādīts kā jauna veiksmīga pārbaude. GitHub darbplūsmu pieprasa, kad lietotājs atver šo sadaļu; ārējā servisa kļūda neaptur vietni.

Satelītu mitruma, IFS, zemes seguma un ūdeņu slāņi saglabāti sadaļā **Izpētes un papildu slāņi**. Nokrišņu skats pagaidām nav aktivizējams. Stundu dati glabājas `hours` un `hourly_points` laukos kopā ar iepriekšējām periodu summām. Trīs stundu avota posms netiek pārvērsts izdomātās stundu vērtībās. Vecs arhīvs ar summām vien nesniedz stundu karti; šādā gadījumā parāda datu trūkumu.

## Šūnas skaidrojums un Word atskaite

`src/risk-summary.js` pārveido esošo vērtējumu īsā skaidrojumā, nemainot statusu vai riska sliekšņus. Panelī ir rezultāts, izvēlētais laiks un divas nospiežamas rindas par sniegu un sasalumu. Rindas atver attiecīgā modeļa datus. Ierobežojumam parāda konkrēto cēloni; brīdinājumam nošķir plānu sniega segu, nākotnē gaidāmu sniegu, sasalšanu un daļēju atkušanu. Pie nulles sniega un vēlākas snigšanas redzams gan “Sniegs nav prognozēts” izvēlētajā stundā, gan laiks līdz gaidāmajai segai. Trūkstošs avots nekad netiek aprakstīts kā riska neesamība. Avotu laiki un šūnas identifikators ir izvēršamajā aprēķina sadaļā.

Telefonā riska rezultāta atvēršana saloka leģendas paneli, lai abi iemesli un rezultāts ietilptu ekrānā. Aizverot rezultātu, vadības panelis atgriežas.

Sasaluma metodoloģijas saite ved uz `reports/Sasaluma_modela_metodologija_V4_ar_atsaucem.docx` — sākotnējās V4 Word atskaites ar atsaucēm nemainītu kopiju. Saite ir marķēta “Word”, un atskaite ir iekļauta arī vietnes būves failu sarakstā.

## Lokālais stundas aprēķins un četri stāvokļi

`scripts/update_local_hourly.py` nolasa CLIDATA stundu novērojumus un izpilda esošo V4 modeli, nemainot tā parametrus. Rezultāts ir tikai `data/local/thermal`; parastie publicētie rezultāti un operatīvie arhīvi netiek pārrakstīti. `data/local/runtime.json` pieslēdz vietējo rezultātu priekšskatījumam. Šī datu mape ir izslēgta lokālajā `.git/info/exclude` un neietilpst Pages būvē.

Windows uzdevums **KIRI 2 Local Hourly Frost** darbojas katru stundu plkst. `:20`, lai attiecīgās stundas novērojumi būtu paspējuši pienākt. Žurnāls ir `data/local/thermal/hourly.log`; manuālai izpildei: `python scripts/update_local_hourly.py`. Uzdevumu uzstāda ar `scripts/install_local_hourly.ps1`. Tas neko nepublicē un nelejupielādē prognozes vai satelītu datus. Esošie ārējo prognožu/satelītu četri dienas atjauninājumi nav mainīti.

Saglabāto stāvokļu atsauces ir **00:00, 06:00, 12:00 un 18:00 Europe/Riga**. Jauno lokālo stāvokli saglabā tikai tad, ja modelim ir novērojumi tieši attiecīgajai stundai. Laika joslas vasaras/ziemas pārejas tiek ņemtas vērā. Iepriekšējo `:35` vēsturi var attēlot uz pilnas stundas tikai pēc pārbaudes, ka aprēķinā nav vēlākas stundas datu; saglabā arī sākotnējo avota atsauci. Oriģinālie arhīva faili paliek vietā.

**Aktuāli** izvēlas pašreizējo pilno stundu sniega prognozei un izmanto pēdējo derīgo sasaluma rezultātu. Stundas maiņa pati par sevi nepadara sasaluma avotu nepieejamu. Piemēram, plkst. 11:03 apvieno sniegu uz 11:00 ar sasaluma novērtējumu pēc 10:00 novērojumiem, līdz pienāk jaunais aprēķins. Faktiskais sasaluma datu laiks saglabājas metadatos, kartes paziņojumā un šūnas rindā; tas netiek pārsaukts par 11:00.

Izmanto esošo modeļa `stale_after_hours: 9` robežu, rēķinot vecumu no **novērojumu laika**, nevis faila izveides. Derīgs iepriekšējās stundas rezultāts ir `updating`; vairāk nekā vienas stundas atpalicība lokālajā stundas plūsmā vai pēdējās iegūšanas kļūda ir `delayed`. Šīs atzīmes apraksta avota aktualitāti un nemaina sasaluma fizisko kategoriju. Pēc deviņu stundu robežas vērtējums kļūst nepilnīgs. Turpmāku, vēl nepienākušu prognozes stundu sasalums netiek izdomāts.

Ja jauno sasaluma datni īslaicīgi nevar nolasīt vai tā nav derīga, saglabā pēdējo sekmīgi ielādēto produktu ar norādi par kavēšanos. Arī tad paliek spēkā sākotnējais novērojumu laiks un deviņu stundu derīgums. Vēsturiskos stāvokļus vērtē pret to saglabāto atsauces laiku. Pārlūks vietējo rezultātu pārbauda reizi minūtē; pēc jaunā aprēķina saņemšanas gaidīšanas norāde pazūd. Tas nav ārēju avotu lejupielādes grafiks.

## Novērtējuma tvērums

Jaunais vērtējums apvieno sniegu un sasalumu. Mitruma modelim ir `included: false`; tas nepārvērš citādi skaidru rezultātu pelēkā. Trūkstošs, novecojis vai nākotnes stundai nepieejams sniega/sasaluma avots joprojām dod nepilnīgu vērtējumu. Zināms ierobežojums un brīdinājums saglabā prioritāti. Karte nedod visaptverošu izkliedes atļauju: sezonas, vietas un pārmitruma prasības jāpārbauda atsevišķi.

Turpmāk `operational.py` publicē `risk_method_version: 2` un uzskaita arī `clear` šūnas. Agrākie nemaināmie operatīvie arhīvi netiek pārrakstīti: bez versijas lauka lieto sākotnējo mitruma tvērumu, lai šūnas skaidrojums sakristu ar saglabāto kartes krāsu. V4 laika joslas pārrēķini izmanto jauno tvērumu, bet paša sasaluma modeļa fiziskie parametri nav mainīti.

Ievada prasības pārbaudītas pret [MK noteikumiem Nr. 834](https://likumi.lv/ta/id/271376), īpaši 3.1., 3.3. un 6. punktu. Pilnais normatīvais teksts ir pieejams no ievada; īsais apraksts neaizstāj visas konkrētam laukam piemērojamās prasības.

## Veiktspēja un pārbaudes

- `src/interface.js` un `src/interface.css` pārvalda ievadu, pamācību un izkārtojumu. Nav jaunu UI bibliotēku, tīmekļa fontu vai attēlu pieprasījumu.
- Kartes krāsošana izmanto vienoto statusu prioritāšu funkciju, neveidojot detalizētu skaidrojumu katrai no 64 579 šūnām. Pilno skaidrojumu veido izvēlētajai šūnai.
- Vēstures slīdnis vilkšanas laikā rāda laiku; datus lejupielādē un karti pārrēķina pēc izvēles apstiprināšanas.
- `node scripts/benchmark_risk.js` salīdzina pilno un kartes ceļu ar reāliem lokālajiem datiem un pārbauda vienādas krāsas visās šūnās. Piecu izpildes reižu mediānas lokālajā pārbaudē: aptuveni 36 ms pret 26 ms. Tas ir aprēķina, nevis visas vietnes ielādes mērījums.
- `node scripts/test_risk_scope.js` pārbauda mitruma izslēgšanu, prioritātes, datu trūkumu, nākotnes stundas un iepriekšējā arhīva tvērumu.
- `node scripts/test_risk_continuity.js` pārbauda stundas pāreju 00., 03., 19., 20. un 59. minūtē, avota laika saglabāšanu, jaunā produkta pienākšanu, iegūšanas kļūdu, deviņu stundu beigas, nākotnes stundas un kartes/šūnas vienādību.
- `node scripts/test_risk_parity.js` pārbauda saglabātā operatīvā arhīva visas 64 579 šūnas.
- `python -m unittest discover -s scripts -p test_operational.py` pārbauda arī servera vērtējumu un metodes versiju.
- `python scripts/test_interface.py` izmanto Playwright un instalēto Edge. Pirms tam projekta mapē palaiž `python -m http.server 8001 --bind 127.0.0.1`. Pārbaudes aptver 1440 × 1000, 1280 × 720, 390 × 844 un 360 × 740 skatus, ievadu, visas pamācības pogas, slāņus, avotus un šūnas atvēršanu/aizvēršanu.

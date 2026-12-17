# KIRI-LV augsnes termiskā stāvokļa metodoloģija

## Novembra dienu arhīvs

Kartes datuma izvēlnē pieejams katras dienas **2026-11-01–2026-12-02** modeļa rezultāts **plkst. 12.00 Europe/Riga (10.00 UTC)**. Tā ir vienas stundas stāvokļa aplēse, nevis diennakts vidējais. Izvēloties šo ierakstu, karte uzreiz atver **Kāpēc? → Sasalums**; klikšķis uz šūnas rāda attiecīgās dienas kategoriju, sasaluma un atkušanas indeksus, stundu novērojumus, sniega izolāciju un pieejamo 15 cm korekciju.

Arhīvs ir **pašreizējā 3. versijas modeļa retrospektīvs pārrēķins**, nevis 2026. gada novembrī publicēta prognoze. Tās pašas formulas un sliekšņi izmantoti nemainīti, iesildot stāvokli no 1. augusta. Aprēķinā katrai dienai izmanto tikai stundas līdz 10.00 UTC un tikai iepriekš pabeigtu dienu 15 cm temperatūru. Avota ieraksti pēc novērojuma var būt pārbaudīti vai laboti; tas nav sākotnēji pieejamo datu versiju atskaņojums. Novembra sniega un mitruma prognožu versijas šajos ierakstos netiek aizstātas ar šodienas vērtībām.

Publicēti tikai atvasinātie KIRI režģa rezultāti: `data/thermal/history/YYYY-MM-DD/latest.json` un `metrics.bin.gz`, kā arī papildināts indekss. Jaunie ieraksti saglabā konfigurācijas un telpiskās interpolācijas palīgdatu SHA-256. Esošie decembra un operatīvie ieraksti saglabāti.

Atkārtošanai datorā ar CLIDATA piekļuvi: `python scripts/build_thermal_history.py --start 2026-11-01 --end 2026-12-02 --env-file <lokālās-piekļuves-fails>`. Skripts pievieno šo diapazonu esošajam indeksam. GitHub saņem kategorijas un atvasinātos šūnu rādītājus; staciju stundu izejas ieraksti un piekļuves dati netiek publicēti.

Pārrēķina rezultāti galvenajai novembra aukstuma epizodei zemāk izteikti procentos no **64 579 KIRI šūnām**, nevis izmērītas sasalušas platības. Tie parāda modeļa reakciju; neatkarīga atbilstība faktiskajam sasalumam ar šo tabulu nav pierādīta.

| Diena, plkst. 12.00 Rīgā | Augsne sasalst | Sasalusi augsne |
| --- | ---: | ---: |
| 25. novembris | 47,1 % | 0,0 % |
| 26. novembris | 69,6 % | 0,4 % |
| 27. novembris | 16,5 % | 83,0 % |
| 28. novembris | 0,9 % | 99,1 % |
| 29. novembris | 0,0 % | 100,0 % |
| 30. novembris | 0,0 % | 100,0 % |

Visiem 32 jaunajiem datumiem pārbaudīta režģa un kategoriju atbilstība, metriku izmērs un SHA-256, arhīva atskaites laiks un prognožu ievaddatu izolēšana. 25. un 27. novembra sešām telpiski izkliedētām šūnām pilna iesildīšanas pārrēķina kategorijas un visi eksportētie rādītāji sakrita ar secīgi sagatavoto arhīvu; rezultāti nemainījās, atmetot visas stundas pēc izvēlētā atskaites laika.

## Mērķis un interpretācija

KIRI klasificē katru no Latvijas 64 579 esošajām 1 × 1 km šūnām pēc meteoroloģijas un augsnes temperatūras. Rezultāts ir empīriska aplēse, kuras telpisko precizitāti nosaka staciju pārklājums. Indeksi raksturo sasalšanas, atkušanas un sniega kušanas pazīmes. Faktiskā augsnes stāvokļa novērtējumam konkrētā laukā vajadzīga pārbaude uz vietas. Modelis neaprēķina sasaluma dziļumu, augsnes ledus saturu, sniega ūdens ekvivalentu, infiltrāciju vai noteci.

## Ievades dati

Stundas un diennakts novērojumus lasa tieši no LVĢMC CLIDATA. Parametru nosaukumi, fizikālie diapazoni un mērvienības pārbaudīti elementu katalogā. Stundu rinda tiek atlasīta ar `REGULAR=Y` un pilnas stundas termiņu. Tabulā `VAL01…VAL31` glabā attiecīgā mēneša dienu vērtības fizikālajās vienībās. Kataloga solis ir mērījuma vai attēlošanas solis. Vērtību ar šo soli vēlreiz nereizina.

| Parametrs | Lietojums | Vienība un kataloga diapazons | Metodikas piezīme |
| --- | --- | --- | --- |
| HTDRY | Stundas vidējā gaisa temperatūra | °C, −50 līdz 50 | Standarta gaisa temperatūras novērojums. Stundas vērtības raksturo intervāla vidējo. |
| HSNOW | Stundas vidējais sniega segas biezums | cm, 0 līdz 150 | Vietējs stacijas sniega segas biezums ar 1 cm kataloga soli. Nulli lieto tikai tad, ja tā novērota. |
| HPRAB | Stundas nokrišņu summa | mm, 0 līdz 250 | Šķidro un cieto nokrišņu kopējais daudzums ūdens slāņa ekvivalentā. Nokrišņu veidu modelis aptuveni novērtē no gaisa temperatūras. |
| HMTHAV | Stundas vidējā temperatūra zāles augstumā | °C, −30 līdz 60 | Piezemes termiskais signāls uz atklātas virsmas. Sensora atrašanās attiecībā pret sniegu un stacijas ekspozīcija var mainīt interpretāciju. |
| TPT15A | Aramkārtas temperatūras diennakts vidējais 15 cm dziļumā | °C, −50 līdz 40 | Sešu esošo staciju diennakts rinda. Izmanto pēdējo pabeigto dienu ar vismaz pieciem derīgiem mērījumiem. Esošā papildu karte rāda jaunāko pilno sešu staciju dienu. |

HGRTT ir CLIDATA stundas vidējā augsnes virsmas temperatūra. Pārbaudītā tabula aptver 2004. gada aprīli līdz 2020. gada jūlijam. Metadatu pietrūka, lai apstiprinātu konkrēto sensoru interpretāciju zem sniega. Pēc prasības precizējuma operatīvajā modelī lieto HMTHAV. WMO metodika nošķir gaisu standarta ekspozīcijā, zāles augstumu, sniega virsmu un augsni dziļumā. WMO norādes par zāles minimuma termometru neapstiprina konkrētās HMTHAV stacijas uzstādījumu. HMTHAV korekcijai vajadzīgs novērots 0 cm stacijā un 0 cm interpolētā šūnā. Šūnas ievades panelī atsevišķi rāda HMTHAV IDW aplēsi no visām derīgajām zāles temperatūras stacijām un tuvākās stacijas stundas mērījumu ar attālumu. Šie informatīvie rādītāji ir pieejami arī sniega apstākļos. Modeļa korekcijas laukā norāda korekcijai izmantoto vērtību vai izslēgšanas iemeslu. Šūnā redzamā virskārtas un 15 cm temperatūras starpība ir termiskās aplēses un interpolētās diennakts temperatūras starpība.

Stundu perioda beigas ir CLIDATA `TIME` + 1 h UTC. Daugavpils HTDRY pārbaudē četrās vasaras un ziemas dienās katrā sakrita 23 no 23 vienā datumā salīdzināmajiem termiņiem ar LVĢMC publiskā termina definīciju. Modeļa atskaite un kalendāra grafiks ir `Europe/Riga`. TPT15A dienas beigām izmantota esošās kartes konvencija ar nākamās dienas 00.00 Rīgā. Diennakts vidējo nelieto attiecīgās dienas agrākajās stundās.

No 2026. gada 1. augusta līdz 16. decembra 12.00 UTC no CLIDATA atlasīja 3301 stundas periodu ar vismaz vienu derīgu meteoroloģisko vērtību. HTDRY bija 40 atlasītas staciju versijas ar vērtībām, HSNOW un HPRAB katram 34, HMTHAV 10. Staciju sastāvs stundā mainās. Pirmais negatīvais HTDRY šajā atlasē bija 15. oktobrī 23.00 UTC. TPT15A rinda sākas 1. septembrī, un pirms tās modelis darbojas ar meteoroloģisko vēsturi.

### Kvalitātes kontrole

Izmanto ģeogrāfijas ierakstus Latvijā, kas bija spēkā novērojuma laikā. Ja trūkst derīga LKS-92 koordinātu pāra `GAUSS1/GAUSS2`, ģeogrāfisko garumu un platumu `GEOGR1/GEOGR2` pārveido no EPSG:4326 uz EPSG:3059. Tas aptver arī Rēzeknes `RIREZEKN` un Dagdas `RIDAGDA` operatīvos novērojumus. Testa stacijas izslēdz. Noraida vērtības ārpus kataloga robežām, izlaistus mērījumus un konfliktējošus dublikātus. Vienādus dublikātus sapludina. Stundas mērījumu noraida, ja dienas karodziņos FI vai FII ir `? R N X x #`. Tie norāda uz apšaubāmu, kļūdainu, izlaistu, nenosakāmu vai no nepilnas rindas iegūtu vērtību. HPRAB `T` ir nokrišņu pēdas, un modelis saglabā skaitlisko vērtību. `REGULAR` un rindas `VALIDATION` ir atšķirīgi metadati. Piemēram, operatīvajās rindās bieži ir `VALIDATION=N`, kas pats par sevi nav pamats anulēt visus tās mērījumus. Pārējās atzīmes, ieskaitot pārbaudes vai kvalitātes statusu, netiek interpretētas kā garantija.

TPT15A kartes esošajā staciju produktā saglabāti individuālie FI un FII karodziņi jaunākajai pilnajai dienai. Termiskais modelis tai piemēro to pašu noraidīšanas sarakstu. Karodziņi `A E i` samazina attiecīgās stacijas ietekmi uz dienas korekcijas ticamību. Agrāko dienu publicētajā staciju vēsturē individuālo karodziņu nav. Visu dienu ticamības sākuma reizinātājs ir 0,75. Papildu 15 cm slānis saglabā esošā produkta attēlošanas metodi.

## Telpiskā interpolācija

Aprēķins notiek esošo šūnu centros EPSG:3059. Centrus iegūst no četriem kartes stūriem EPSG:3857 un transformē uz EPSG:3059. Vietējie atsauces dati no `kartes_funkcija_2_0.R` ir staciju ģeopakotne `Stacijas_LKS_2023.gpkg` un režģa tabula `1x1_LV_grid_2024_xy.csv`. Šūnas saista pēc ID, attālums starp abiem centriem nedrīkst pārsniegt 1 m. Visas 64 579 šūnas sakrita, lielākā novirze bija 0,32 m. Krīgingā lieto atsauces stacijas augstumu un koordinātas, ja tās atrodas ne tālāk par 1 km no attiecīgās CLIDATA stacijas pozīcijas. Tāpat kā R kodā, no šī krīginga izslēdz RIAS99PA un RIRE99MS.

### Universālais krīgings HTDRY un HPRAB

Atsauces R modeļa drifts ir `1 + x + y + x² + y² + xy + cont + h`. Python skaitliskajā risinājumā lieto ekvivalentu mērogotu bāzi

```text
x' = (x_m − 500000) / 100000, y' = (y_m − 300000) / 100000
f = (1, x', y', x'², y'², x'y', cont/30, h/100)
Cᵢⱼ = exp(−dᵢⱼ / r)
kᵢ(s) = exp(−dᵢₛ / r)
[C F; Fᵀ 0] [α; β] = [z; 0]
z*(s) = clip(k(s)ᵀα + f(s)ᵀβ, min(z), max(z))
```

Te `z` ir derīgo staciju mērījumi, `F` ir staciju bāzes vērtību matrica, `d` ir Eiklīda attālums km, `r` ir eksponenciālais mērogs, `h` ir augstums m (režģī `h5`), un `cont` ir atsauces faila kontinentalitātes kovariāts. HTDRY izmanto `cont_tas` un 39,5 km. HPRAB izmanto `cont_pr` un 41,5 km. `α` un `β` ir krīginga lineārās sistēmas koeficienti. Pie fiksēta diapazona un nulles nugget viena pozitīva sill reizinātāja vērtība prognozi nemaina. Šeit lieto vienības kovariāciju. Ja visas derīgo staciju vērtības ir vienādas, krīginga aplēse ir tā pati konstante. Prognozi ierobežo ar krīgingā izmantoto staciju diapazonu.

Krīgingu lieto ar vismaz 10 derīgām atsauces stacijām, pilnu astoņu kolonnu drifta rangu un sistēmas nosacītības skaitli līdz 10⁹. Šūnā vajag pilnus kovariātus un vismaz divas krīgingā iesaistītas stacijas parametra rādiusā. HTDRY rādiuss ir 100 km. HPRAB pamatrādiuss ir 70 km. Ja tajā ir mazāk par divām derīgām stacijām, HPRAB pārklājuma pārbaudi paplašina līdz 85 km. Šie nosacījumi ierobežo operatīvo rezultātu ārpus pietiekama pārklājuma. Ja tie neizpildās vai krīginga sistēma nav atrisināma, attiecīgais rādītājs šūnā ir nepieejams.

### IDW sniega segai, HMTHAV un 15 cm datiem

HSNOW un HMTHAV interpolē ar IDW no ne vairāk kā piecām tuvākajām derīgajām stacijām. Vismaz divām stacijām jābūt rādiusā. HSNOW pamatrādiuss ir 80 km. Ja tajā ir mazāk par divām derīgām stacijām, IDW atlasi paplašina līdz 85 km. HMTHAV rādiuss ir 75 km. Informatīvajai HMTHAV aplēsei lieto visas šādi pieejamās zāles temperatūras stacijas. Modeļa HMTHAV aplēsei atlasē atstāj tikai stacijas ar tajā pašā stundā derīgu `HSNOW=0`. Panelī tuvāko individuālo HMTHAV mērījumu nosaka pēc tā paša LKS-92 attāluma arī tad, ja IDW aplēsei rādiusā trūkst divu staciju.

Paplašināto 85 km rādiusu pamato Ludzas austrumu malas gadījums, kur tuvākā derīgā HSNOW vai HPRAB stacija 16.12.2026. 13.00 UTC atradās līdz 54,1 km attālumā un otrā līdz 82,8 km. Šūnas panelī tiek norādīts, kad aplēsei vajadzīgs paplašinātais rādiuss.

```text
qᵢ = max(dᵢ, 0,01 km)^−2
λᵢ = qᵢ / Σⱼ qⱼ
z*(s) = Σᵢ λᵢ zᵢ
```

Attāluma grīda 0,01 km novērš dalīšanu ar nulli. TPT15A modelī to pašu IDW izteiksmi lieto visām 5 vai 6 derīgajām stacijām. Kartes mantotajā 15 cm slānī IDW jauda ir 2, tiek lietota pilna sešu staciju diena un attēlošanai vērtība tiek noapaļota līdz 0,001 °C. Termiskā modeļa aprēķinā dienas temperatūru `D` rekonstruē no staciju vēstures, lai lietotu arī piecu derīgu staciju dienas un aplēstu ticamību.

```text
RMSE = sqrt(Σᵢ (D̂₋ᵢ − Dᵢ)² / n)
E = max(0,35 °C, RMSE)
w_d = 0,75 · (n/6) · exp(−d_min/80 km) · (Σᵢ λᵢ qfᵢ)
      · (1 − age/72 h) / (1 + RMSE/1,5 °C)
```

`D̂₋ᵢ` ir IDW vērtība izlaistajā stacijā, `n` ir dienas derīgo staciju skaits un `d_min` ir tuvākās stacijas attālums. `qfᵢ=0,5` atzīmēm A, E vai i, citādi 1. `age` ir stundas kopš diennakts perioda beigām. No 72 h vecuma, ja staciju ir mazāk par piecām vai ja nav nevienas pabeigtas dienas, `D` nav derīga un `w_d=0`. `E` ir temperatūras piesardzības josla, kas lielākas interpolācijas kļūdas gadījumā mazina vai izslēdz 15 cm korekciju. Tā nav statistiska ticamības intervāla robeža. Attāluma, vecuma un kvalitātes reizinātāji ir nekalibrēti.

## Stundas aprēķini

Turpmāk `T` ir HTDRY, `S` ir HSNOW, `P` ir HPRAB, `G` ir IDW interpolētais HMTHAV no stacijām ar `HSNOW=0`, un `D` ir TPT15A. `pos(a)=max(a,0)` un `clip(a,l,u)=min(max(a,l),u)`. Visi aprēķini notiek stundu solī `Δt=1 h`.

```text
B = exp(−S / 12 cm)
izolācijas koeficients = 1 − B
w_g = 0,65 · exp(−d_g / 50 km)  ja S = 0 un G pieejams, citādi 0
U = (1 − w_g) · B · T + w_g · G
virskārtas un 15 cm starpība = U − D
```

`B` ir bezdimensionāls gaisa temperatūras ietekmes reizinātājs. `d_g` ir tuvākās interpolācijā pārbaudītās HMTHAV stacijas attālums. Ja `w_g=0`, saskaitāmais `w_g·G` ir nulle arī tad, ja `G` trūkst. `U` ir efektīvās virskārtas temperatūras aplēse °C. Formula tuvināti ataino sniega izolāciju. Sniega siltumvadītspēja praksē atkarīga arī no blīvuma, graudu struktūras un mitruma. Izolācijas mērogs 12 cm un HMTHAV svars 0,65 ar attāluma mērogu 50 km ir provizoriski.

| Rādītājs | Formula un vienība |
| --- | --- |
| HTDRY vidējā, minimālā, maksimālā | `ΣTᵢ/n`, `min(Tᵢ)`, `max(Tᵢ)` pēdējās 24 h, °C |
| Temperatūras tendence | `(Tₜ−Tₜ₋ₖ)/k` pie `k=6,24,72 h`, °C/h |
| Pozitīvās un negatīvās grādstundas | `Σ pos(Tᵢ)·Δt` un `Σ pos(−Tᵢ)·Δt` pēdējās 24 h, °C·h. Otrā summa publicēta kā pozitīvs aukstuma lielums. |
| Sniega segas izmaiņas | `ΔSₖ = Sₜ−Sₜ₋ₖ` pie `k=24,48 h`, cm |
| Nokrišņu summa | `Σ Pᵢ` pēdējās 24 h, mm |

24 h loga summas un statistiku aprēķina no pieejamajām vērtībām, ja to īpatsvars ir vismaz 90 % (22 no 24). Summas līdz 24 h nepārmēro. Temperatūras tendencei un sniega izmaiņām vajag abus loga galapunktus. Galapunktu trūkums dod tukšu rādītāju. Gaisa minimums un maksimums ir stundas vidējo galējās vērtības.

### Sasaluma atmiņa un atkārtota sasalšana

```text
C = pos(−U − 0,2 °C)
W = pos(U − 0,2 °C)
D_c = pos(−D − E), D_w = pos(D − E)                 ja D derīga, citādi abi 0
a = C + 0,30 · w_d · D_c
b = 0,65 · [1 − 0,75 · w_d · 1(D_c>0)] · W + 0,20 · w_d · D_w
Fₜ = clip(Fₜ₋₁ + (a−b)·Δt, 0, 1000 °C·h)
Jₜ = clip(Jₜ₋₁ + (W−1,0·a)·Δt, 0, 1000 °C·h)     ja Fₜ>0, citādi 0
```

`a` ir stundas aukstuma ietekme, `b` ir atkušanas ietekme (abi °C). `1(…)` ir nosacījuma indikators. `F` ir uzkrātais sasaluma indekss un `J` ir dinamisks atkušanas indekss (°C·h). Pie 0,2 °C joslas mazas svārstības ap nulli neizraisa lielas stāvokļa izmaiņas. Koeficienti 0,30 un 0,20 ierobežo diennakts dziļuma rindas ietekmi vienā stundā. 0,65 palēnina atkušanas ietekmi. 0,75 samazina siltuma ietekmi, ja dziļākajam slānim ir pietiekams aukstuma signāls. Atkārtoti sasalstot, `a` samazina `J` ar koeficientu 1,0. Robeža 1000 °C·h ierobežo atmiņas apjomu. Šie skaitļi ir provizoriski. Siltas stundas sākotnēji samazina `F` pakāpeniski. Ja trūkst `T` vai `S`, abas atmiņas saglabā iepriekšējās vērtības, un stunda netiek ieskaitīta inicializācijai.

### Sniega kušanas pazīmes

```text
Mᵢ = 1(Sᵢ≥1 cm vai Sᵢ₋₁≥1 cm) ·
     [pos(Tᵢ−0,5 °C)·Δt + 1(Tᵢ≥1,5 °C) · 2 (°C·h/mm) · Pᵢ]
M₂₄ = Σ Mᵢ   pēdējās 24 h, °C·h
K₂₄ = 0,5 cm + 0,08 · Sₜ₋₂₄
```

`M₂₄` ir potenciālās kušanas indekss un `K₂₄` ir provizoriska sablīvēšanās aplēse. Stundas ieguldījumam vajag `Tᵢ, Pᵢ, Sᵢ, Sᵢ₋₁`. Pašreizējās vai iepriekšējās stundas sniega nosacījums ļauj novērtēt pēdējās segas izzušanu. Silta laika nokrišņus lieto kā papildu pazīmi. To enerģija tieši netiek mērīta. Sniega biezuma samazinājumu salīdzina ar `K₂₄` un pievieno 0,5 cm drošības rezervi pret sablīvēšanās un staciju izšķirtspējas ietekmi. Pašreizējais `T>0,5 °C`, iepriekšējais `Sₜ₋₂₄≥2 cm`, `−ΔS₂₄>K₂₄+0,5 cm`, `M₂₄≥18 °C·h` un vismaz 22 derīgas nokrišņu stundas kopā veido aktīvas kušanas pazīmi. Visi kušanas sliekšņi ir nekalibrēti. Vējš, svaigs sniegs un sniega biezuma mērījuma apstākļi var slēpt vai imitēt kušanu.

## Klasifikācijas lēmumi

`Pietiekami dati` nozīmē pieejamus pašreizējos `T,S`, inicializētu modeli, šūnā vismaz 1296 validētas `T,S` stundas uzkrāšanai un vismaz 22/24 un 65/72 nesenas stundas ar abām ievadēm. Kalendāra inicializācijas mērķis ir vismaz 1440 h (60 dienas). 90 % prasība atļauj nelielus novērojumu pārtraukumus. Pašreizējā gaisa novērojuma laiks visā kartē drīkst atpalikt mazāk par 9 h. Šis logs ļauj sešu stundu darba ciklu un nelielu aizkavēšanos. Nokrišņi nepieciešami kušanas konstatēšanai. HMTHAV un TPT15A ir korekcijas, kuru trūkums nesamazina citādi derīgu stundu skaitu.

Neatkarīgo augsnes stāvokli nosaka no augšas uz leju, apstājoties pie pirmā izpildītā nosacījuma.

| Secība | Nosacījums | Neatkarīgais stāvoklis |
| --- | --- | --- |
| 1 | Nepietiekami dati vai beidzies aktualitātes logs | **6. Nepietiekami dati**, pelēka |
| 2 | `F≥8`, `U>0,2 °C` un `J≥8` | **4. Daļēji atkususi augsne**, dzeltena |
| 3 | `F≥48` | **3. Sasalusi augsne**, tumši zila |
| 4 | `F≥8` vai `U<−0,2 °C` | **2. Augsne sasalst**, gaiši zila |
| 5 | Pārējās šūnas ar pietiekamiem datiem | **1. Nesasalusi augsne**, zaļa |

Kartē **5. Atkusnis ar aktīvu sniega kušanu** ir sarkans un aizstāj jebkuru no 1.–4. kategorijām, ja izpildās visi kušanas nosacījumi. Neatkarīgais stāvoklis paliek pieejams. Kopējā riska skatā neatkarīgā 3. kategorija dod sasaluma signālu izkliedes ierobežojumam, 2. un 4. kategorija dod brīdinājumu, un 6. kategorija saglabā datu trūkumu. Esošās sniega un pārējo moduļu vērtēšanas kārtulas izmanto kā līdz šim. Pirms jaunā modeļa izveidotie arhīva ieraksti izmanto tobrīd saglabāto 15 cm temperatūras novērtējumu. Jaunais operatīvais arhīvs glabā abas termiskās kategorijas un novērojumu laikus. Jaunajos operatīvajos ierakstos saglabā arī pilno rādītāju paketi šūnas skatam. Esošajiem 2026. gada 3.–16. decembra dienas arhīviem un 16. decembra 06.35 un 12.35 ierakstiem pievienots pašreizējā modeļa vēsturisks pārrēķins. Tas izmanto CLIDATA stundu secību līdz attiecīgajam arhīva laikam, inicializējoties no 1. augusta. Operatīvajiem ierakstiem atskaites laiks ir izvēlnē norādītais cikla laiks, dienas arhīvam tā saglabāšanas laiks, bet 5. un 6. decembrim bez saglabāta prognozes arhīva izvēlēts 12.00 UTC. Karte un šūnas panelis rāda pārrēķina atzīmi. Vēlāk labotie avota dati var atšķirties no sākotnēji novērotā ieraksta. Agrāk saglabāto kopējā riska arhīva rezultātu šis vēsturiskais sasaluma pārrēķins nepārraksta.

Sasaluma kategoriju 8, 48 un 8 °C·h sliekšņi ir provizoriski. 8 °C·h sākuma slieksnis pieļauj īsu zemnulles epizodi. 48 °C·h prasa ilgāku vai intensīvāku aukstumu. Daļēja atkušņa kategorija vienlaikus prasa aktuālu virskārtas siltumu, uzkrātu siltuma ietekmi un atlikušā aukstuma pazīmi.

## Aprēķinu piemēri

Piemēros sākotnēji `F=J=0`, ir izpildīta 60 dienu inicializācija, un nav izmantojamu HMTHAV un TPT15A korekciju, ja nav norādīts citādi. Pārējo logu stundas ir pieejamas.

1. **Nesasalusi augsne.** 24 h gaisa temperatūra ir 4 °C un `S=0`. `B=1`, `U=4`, `a=0`, `b=0,65·3,8=2,47`. Pēc ierobežošanas `F=0` un `J=0`. Gaisa vidējā/minimālā/maksimālā vērtība ir 4 °C. Pozitīvā summa ir 96 °C·h, negatīvā 0.
2. **Augsne sasalst.** Sešas stundas pie −2 °C un `S=0` dod `a=1,8` un `b=0`. `F=6·1,8=10,8 °C·h`. `J=0` un `F<48`. Ja pirms 6 h bija 4 °C, tendence ir −1 °C/h.
3. **Sasalusi augsne.** 24 h pie −4 °C bez sniega dod `F=24·3,8=91,2`. Seko 2 h pie 2 °C. `F=91,2−2·0,65·1,8=88,86` un `J=3,6`. Ar šo siltuma impulsu daļēja atkušņa slieksnis vēl nav sasniegts.
4. **Daļēji atkususi augsne.** Pēc tiem pašiem 24 h pie −4 °C seko 8 h pie 3 °C. `F=91,2−8·0,65·2,8=76,64`, `J=22,4`, `U=3`. Vēl 4 h pie −4 °C paaugstina `F` līdz 91,84 un samazina `J` līdz 7,2. Kategorija atgriežas uz sasalušu augsni.
5. **Atkusnis ar aktīvu sniega kušanu.** 48 h pie −5 °C un 10 cm sniega dod `U=−5·exp(−10/12)=−2,173` un `F≈94,70`. Tad 24 h pie 3 °C, 6 cm sniega un 0,2 mm stundā dod `U=1,820`, `J≈38,87`, `F≈69,44`. `M₂₄=24·(2,5+2·0,2)=69,6`. Segas zudums ir 4 cm. `K₂₄+0,5=0,5+0,08·10+0,5=1,8 cm`. Karte iekrāsojas sarkana, un neatkarīgais stāvoklis ir daļēji atkusis.
6. **Nepietiekami dati.** Pēc 24 derīgām siltām stundām nākamajā stundā nav HSNOW. Pašreizējais `U` nav aprēķināms, tāpēc `F,J` paliek nemainīgi, un klase ir 6 arī tad, ja 24 h logā vēl ir 23 derīgas stundas.

Korekciju piemēram pieņem `S=0`. ja `T=−2 °C`, `G=−4 °C` un `d_g=0`, tad `w_g=0,65` un `U=−3,30 °C`. Ja tajā pašā šūnā `D=−1 °C`, starpība ir −2,30 °C. Ar `E=0,35 °C` un `w_d=0,5` dziļums palielina `a` par `0,30·0,5·0,65=0,0975 °C` vienā stundā. Ja uzkrīt 12 cm sniega, `w_g=0` un `U=−2·exp(−1)≈−0,736 °C`.

## Atjaunošana un trūkstošie dati

Dators ar piekļuvi CLIDATA sāk atvasinātā produkta aprēķinu 00.25, 06.25, 12.25 un 18.25 pēc Rīgas laika. Esošā publicēšanas darbplūsma sākas 00.35, 06.35, 12.35 un 18.35. Pārbaude pieņem attiecīgajā 10 minūšu sagatavošanas logā iegūto produktu. Esošā GitHub Actions darbplūsma nolasa šo produktu no `main`, pārbauda režģi un laiku un publicē Pages. Datu atlase un aprēķini izmanto vietējo CLIDATA pieslēgumu. GitHub saņem kategorijas, režģa rādītājus, atvasinātu atmiņas kontrolpunktu un agrāk izmantotos 15 cm slāņa failus. CLIDATA pieslēguma dati, stundu izejas ieraksti un ģeodatu palīgfaili paliek datorā.

Pirmajā palaišanā sākums ir 1. augusts UTC, ja tas ļauj ieskaitīt vismaz 60 dienas un 72 h logu. Citādi lasa agrāk. Sākumu ierobežo ar 340 dienām, lai ievērotu praktisku atkārtota aprēķina apjomu. Saglabā `F,J` un derīgo stundu skaitītāju kontrolpunktā 72 h pirms jaunākā apstrādātā termina. Nākamajā ciklā turpina no stundas pēc kontrolpunkta un pārrēķina 72 h pārklājumu. Stundas vienā aprēķinā apstrādā augošā UTC secībā pa vienai reizei. Atkārtota tā paša cikla palaišana pārraksta rezultātu, neuzkrājot vienu stundu divreiz. Kontrolpunkta identitātē ir režģa, konfigurācijas un lokālo krīginga palīgdatu kontrolsummas. Ja identitāte mainās vai kontrolpunkts ir vecāks par 340 dienām, vēsturi inicializē no jauna. Stundu labojumi, kas ir vecāki par 72 h, kļūst redzami pēc pilnas atkārtotas inicializācijas.

Ja nav aktuāla novērojuma vai gadās avota kļūda, publicētais produkts saglabā pēdējo derīgo ciklu. Vecumu uzrāda lietotnē. Pēc 9 h pelēkā klase aizstāj agrākās kategorijas. Nejaukt trūkstošus mērījumus ar nulli. HMTHAV vai 15 cm novērojuma trūkuma gadījumā attiecīgās korekcijas svars ir 0. TPT15A papildu slānī var atsevišķi pārskatīt vecāko novērtējumu un tā datumu.

## Validācija un ierobežojumi

Automatizētie testi aptver visas sešas kategorijas, 2 h siltuma impulsu, atkārtotu sasalšanu, snigšanu un sablīvēšanos bez aktīvas kušanas, nokrišņu trūkumu, HMTHAV izolēšanu zem sniega, novecojušu 15 cm temperatūru, CLIDATA stundu un filtru konvenciju, kontrolpunkta un pilnas pārrēķināšanas sakritību pēc stundas labojuma. Pārbaudes aptver arī parametru piesaisti interpolācijas metodēm un HMTHAV redzamību pie sniega. Austrumlatvijas regresijas pārbaude aptver CLIDATA ģeogrāfisko koordinātu transformāciju un paplašināto rādiusu. Sākotnējā 2026. gada 11. decembra 18.00 UTC krīginga salīdzinājumā izmantoja 27 stacijas un astoņas šūnas. Salīdzinājumā ar atsauces R `gstat` krīgingu lielākā atšķirība bija 0,000002 °C HTDRY un 0,000001 mm HPRAB. Augsnes temperatūrai lieto stacijas izslēgšanas RMSE.

Vēsturisko gadījumu pārbaudē ar LVĢMC novērojumiem salīdzināja 2026. gada 25.–27. novembra sala sākšanos, 3. decembra atkusni, atkārtotu sasalšanu no 8. decembra, snigšanu 11.–12. decembrī un kušanu 16. decembrī. Precīzi rezultāti redzami zemāk. TPT15A krusteniskās pārbaudes kļūda piemēra dienās bija ap 0,45–1,69 °C. Tā vērtē temperatūras interpolāciju pie stacijām. Tā nesniedz sasaluma kategoriju precizitāti.

| UTC termiņš | Šūna | Pārbaudītā epizode | Modeļa rezultāts |
| --- | ---: | --- | --- |
| 25.11.2026. 18.00 | 1845 | Gaisa temperatūra −0,53 °C, sniega praktiski nav | 2. Sasalst, F=8,88 °C·h un virskārtā ir aukstuma signāls |
| 27.11.2026. 18.00 | 1845 | Turpinās sals, gaisa temperatūra −3,02 °C | 3. Sasalusi, F=126,85 °C·h |
| 03.12.2026. 18.00 | 1845 | Gaisa temperatūra 2,18 °C, 15 cm −0,10 °C | 4. Daļēji atkususi, F=556,29 un J=13,41 °C·h |
| 08.12.2026. 17.00 | 1845 | Gaisa temperatūra atkal −1,07 °C | 3. Sasalusi, F=488,92 °C·h |
| 11.12.2026. 18.00 | 1845 | Sniega sega 9,00 cm, pieaugums 8,00 cm, 24 h nokrišņi 9,23 mm | 3. Sasalusi, kušanas klase neaktivizējas |
| 16.12.2026. 12.00 | 22788 | Gaisa temperatūra 3,31 °C, sega sarukusi par 3,00 cm | 5. Aktīva kušana, M₂₄=19,14 °C·h. Neatkarīgā klase 4 |
| 16.12.2026. 12.00 | 17214 | Sega izzudusi, gaisa temperatūra 6,74 °C | 5. Aktīva kušana, M₂₄=79,91 °C·h. Neatkarīgā klase 1 |

Pēc staciju koordinātu un pārklājuma labojuma 16.12.2026. 13.00 UTC kartē bija 267, 0, 18 315, 28 687, 17 310 un 0 šūnu attiecīgi 1.–6. kategorijā. Ludzas novadā visas 2414 šūnas saņēma termiskā stāvokļa aplēsi. Sniega segai 85 km rādiuss bija vajadzīgs 12 šūnās, nokrišņiem 238 šūnās. Skaitļi ir konkrētā atkārtojuma izvade, un tie var mainīties pēc CLIDATA labojumiem.

Kategorijas sistemātiski jāvalidē pret neatkarīgiem lauka sasaluma dziļuma vai virskārtas fāzes novērojumiem, 15 cm temperatūru atstājot atsevišķi kalibrēšanai un pārbaudei. Ieteicamais dizains ir telpiski izlaistas stacijas un sezonāli atdalīti gadi, ar kategoriju sajaukuma matricu, katras klases precision/recall, atkušņa sākuma laika kļūdu un jūtības analīzi sliekšņiem. Aktīvu kušanu pārbaudītu pret vietas sniega dziļuma un sniega ūdens ekvivalenta secību, ja ir pieejama. Šādu neatkarīgu mērījumu kopu šajā ieviešanas posmā neizmantoja. Skaitļus par sasaluma klasifikācijas precizitāti ziņot nevar. Atšķirīga augsne, augu sega, vējš, topogrāfija, izkliedes lauka mikroreljefs un ļoti lokāli nokrišņi ierobežo vienas šūnas interpretāciju.

## Atsauces

- LVĢMC parametru definīcijas verificētas CLIDATA elementu katalogā un operatīvās datu kopas metadatos. [Hidrometeoroloģiskie novērojumi](https://data.gov.lv/dati/lv/dataset/hidrometeorologiskie-noverojumi)
- WMO. *Guide to Instruments and Methods of Observation*, WMO-No. 8, I sējums, 2. nodaļa. Gaisa, piezemes, augsnes un sniega mērījumu ekspozīcija. [WMO rokasgrāmata](https://amc.namem.gov.mn/wp-content/uploads/WMO/1.%208_I-2023_en.pdf)
- Pebesma, E. J. (2004). *Multivariable geostatistics in S: the gstat package*. Universālā krīginga aprēķina ietvars. [Computers & Geosciences](https://doi.org/10.1016/j.cageo.2004.03.012)
- Zhang, T. (2005). *Influence of the seasonal snow cover on the ground thermal regime: An overview*. Sniega segas izolācijas mehānisms. [Reviews of Geophysics](https://doi.org/10.1029/2004RG000157)
- Sturm, M., Holmgren, J., König, M., Morris, K. (1997). *The thermal conductivity of seasonal snow*. Sniega struktūras un blīvuma ietekme. [Journal of Glaciology](https://doi.org/10.3189/S0022143000002781)
- Hock, R. (2003). *Temperature index melt modelling in mountain areas*. Grādstundu pieejas pamatojums un robežas. [Journal of Hydrology](https://doi.org/10.1016/S0022-1694(03)00257-9)

Visas maināmās skaitliskās modeļa vērtības ir [konfigurācijā](data/thermal/config.json). Stundas klasifikācijas kods ir `scripts/frost_model.py`, telpiskā metode ir `scripts/frost_spatial.py` un atjaunošanas kods ir `scripts/update_thermal.py`.

Pēc sekmīgas atvasināto datu nosūtīšanas dators pats pieprasa GitHub publicēšanas darbplūsmas palaišanu. 25. minūtē sagatavotais produkts šo pieprasījumu izdara no 35. minūtes. Pārejošas pieprasījuma kļūdas atkārto līdz trim reizēm. GitHub grafika izsaukumi papildus pārbauda aktuālo Rīgas ciklu arī aizkavētas palaišanas gadījumā.

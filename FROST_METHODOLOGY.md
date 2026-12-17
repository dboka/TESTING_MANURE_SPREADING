# KIRI-LV augsnes termiskā stāvokļa metodoloģija

**Dokumenta redakcija 2026. gada 17. decembrī.** Aprakstīta konfigurācijas modeļa versija **3**. Matemātiskā loģika pārbaudīta pret `frost_observations.py`, `frost_spatial.py`, `update_thermal.py`, `frost_model.py` un `build_thermal_history.py` kodu. Šī redakcija papildina visu aprēķina ķēdi ar izvērstiem interpolācijas piemēriem, koeficientu reģistru un ieviešanas ierobežojumiem.

Dokumentu ieteicams lasīt secīgi. Ievades datu nodaļa nosaka, kāds mērījums nonāk aprēķinā. Telpiskās interpolācijas nodaļa nosaka vērtību šūnā. Stundas aprēķini veido virskārtas signālu, uzkrāto sasalumu un kušanas pazīmi. Lēmumu tabula nosaka kategoriju. Izvērstie piemēri parāda visu aprēķinu ar skaitļiem. Konfigurācijas pielikums uzskaita katru maināmo parametru.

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

`Pietiekami dati` nozīmē pieejamus pašreizējos `T,S`, inicializētu modeli, šūnā vismaz 1296 validētas `T,S` stundas uzkrāšanai un vismaz 22/24 un 65/72 nesenas stundas ar abām ievadēm. Kalendāra inicializācijas mērķis ir vismaz 1440 h (60 dienas). 90 % prasība atļauj nelielus novērojumu pārtraukumus. Pašreizējā gaisa novērojuma laiks visā kartē drīkst atpalikt mazāk par 9 h. Šis logs ļauj sešu stundu darba ciklu un nelielu aizkavēšanos. Kopējā aktuālā termina vecums tiek pārbaudīts pret jaunāko HTDRY stundu visā atlasē, kamēr konkrētas šūnas derīgumu nosaka tās paša ievades pārklājums. Nokrišņi nepieciešami kušanas konstatēšanai. HMTHAV un TPT15A ir korekcijas, kuru trūkums nesamazina citādi derīgu stundu skaitu.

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

## Aprēķina pilnā secība no sākuma

Vienas šūnas aprēķins notiek šādā secībā.

1. Nolasa konfigurāciju, esošās šūnas ģeometriju un interpolācijas palīgdatus.
2. Izvēlas aprēķina beigu termiņu un saderīgu iepriekšējās atmiņas kontrolpunktu. Pilnai inicializācijai izvēlas sākuma termiņu.
3. No CLIDATA atlasa HTDRY, HSNOW, HPRAB un HMTHAV stundas. Katrā periodā sasaista novērojumu ar tajā laikā spēkā esošo stacijas koordinātu versiju.
4. Izslēdz nederīgās vērtības un pretrunīgos dublikātus. Veido pilnu UTC stundu secību arī caur stundām, kurās novērojumu trūkst.
5. Katrai stundai atsevišķi interpolē HTDRY un HPRAB ar universālo krīgingu, HSNOW un HMTHAV ar IDW.
6. Modeļa HMTHAV atlasei atstāj bezsniega stacijas. Informatīvajam HMTHAV laukam atlase ir plašāka.
7. Atrod pēdējo pabeigto derīgo TPT15A dienu, aprēķina tās IDW temperatūru, staciju izslēgšanas RMSE un korekcijas svaru.
8. Aprēķina sniega izolāciju, efektīvo virskārtas temperatūru un stundas aukstuma un siltuma ietekmi.
9. Atjaunina `F`, `J` un derīgo inicializācijas stundu skaitītāju tikai tad, ja tajā stundā pieejami HTDRY un HSNOW.
10. No pēdējām stundām aprēķina 6/24/72 h tendences, 24 h statistiku un 24/48 h sniega izmaiņas. Atsevišķi akumulē 24 h potenciālo kušanas indeksu.
11. Pārbauda datu pietiekamību un piemēro klasifikācijas prioritātes. Saglabā gan kartes kategoriju, gan neatkarīgo augsnes stāvokli.
12. Saglabā rādītājus un atmiņas kontrolpunktu. Publicētā karte pārbauda režģa identitāti, datu vecumu un rādītāju datnes kontrolsummu.

### Kas modelī ir zinātniski pamatots un kas izvēlēts empīriski

Literatūra pamato sniega izolācijas nozīmi, temperatūras indeksu izmantošanu kušanas pazīmēm, telpiskās interpolācijas metodes un augsnes termiskās inerces nepieciešamību. Šajā lietotnē konkrētā `F` un `J` rekurence ir izstrādāta kā empīrisks klasifikators. Atsauces uz literatūru nesniedz Latvijas laukiem kalibrētus koeficientus šīm konkrētajām formulām.

39,5 km un 41,5 km krīginga mērogi, polinomiālais drifts, nulles nugget un prognozes ierobežošana pārņemti no lietotāja dotās R interpolācijas funkcijas. Metadatu fizikālās robežas un vienības pārņemtas no LVĢMC kataloga. Savukārt izolācijas 12 cm mērogs, grādstundu sliekšņi, kušanas nosacījumi, svaru vājināšana un pārklājuma rādiusi ir šīs ieviešanas provizoriskas izvēles. To pārbaudītā loģiskā darbība ir aprakstīta validācijas nodaļā. Neatkarīga lauka kalibrēšana vēl nepieciešama.

## Telpiskās matemātikas pilns izklāsts

### Režģa centrs, projekcija un attālums

Kartes šūnas četru stūru koordinātas ir `(X₁,Y₁)…(X₄,Y₄)` EPSG:3857 metros. Aprēķina

```text
Xc = (X₁ + X₂ + X₃ + X₄)/4
Yc = (Y₁ + Y₂ + Y₃ + Y₄)/4
(xc,yc) = PROJ[EPSG:3857 → EPSG:3059](Xc,Yc)
d(s,i) = sqrt((xc−xᵢ)² + (yc−yᵢ)²)/1000 km
```

Koordinātu transformāciju izpilda `pyproj/PROJ`, un Latvijas LKS-92 projekcijas parametrus nodrošina EPSG:3059 definīcija. Stacijas ģeogrāfisko koordinātu rezerves pārvēršanai izmanto `PROJ[EPSG:4326 → EPSG:3059](garums,platums)` ar argumentu kārtību `always_xy=True`. Attāluma formula izmanto plaknes LKS-92 koordinātas.

Stacijas atslēga satur identifikatoru un koordinātu versijas sākuma datumu. Ja viena stacija vēsturē pārvietota, katrs mērījums izmanto sava laika pozīciju. Krīginga palīgfails satur vienu atsauces ierakstu katram stacijas ID. Konkrētās vēsturiskās versijas atšķirība no šīs atsauces drīkst būt līdz 1 km. Lielākas atšķirības gadījumā šo versiju krīginga atlasē neiekļauj. IDW stacijas pozīciju ņem tieši no CLIDATA ģeogrāfijas atlases.

### Adaptīvais pārklājuma rādiuss

`N(R)` ir derīgo staciju skaits attālumā līdz `R`. Pie nokrišņiem un sniega izvēlas

```text
R*(s,t) = R₀, ja N(R₀) ≥ 2
R*(s,t) = 85 km, ja N(R₀) < 2
```

HSNOW gadījumā `R₀=80 km`, HPRAB gadījumā `R₀=70 km`. Ja arī rezerves rādiusā staciju ir mazāk par divām, rezultāts šūnā nav pieejams. HTDRY lieto tikai 100 km, HMTHAV tikai 75 km.

IDW gadījumā vispirms paņem piecas tuvākās stacijas un tām piemēro rādiusu. Krīginga gadījumā prognozes sistēma izmanto visas attiecīgajā stundā derīgās atsauces stacijas. Krīginga rādiuss ir publicējamās šūnas lokālā pārklājuma pārbaude. Sistēmas svari netiek pārskaitīti tikai no divām stacijām rādiusā. HSNOW un HPRAB paplašinātā pārklājuma pazīmes tiek saglabātas atsevišķi.

### Universālā krīginga matemātiskais modelis

Novērojumu sadalījums ir

```text
z(sᵢ) = f(sᵢ)ᵀ β + ε(sᵢ)
E[ε(sᵢ)] = 0
Cov(ε(sᵢ), ε(sⱼ)) = σ² exp(−dᵢⱼ/r)
```

`β` ir drifta koeficientu vektors, `ε` ir telpiski saistīts atlikums. `σ²` ir kopīgs kovariācijas mērogs konkrētā parametra kvadrāta vienībās. Aprēķinā to aizstāj ar 1, jo bez nugget kopīga pozitīva mēroga reizināšana nemaina universālā krīginga punktprognozi.

Astoņas drifta komponentes ir `1,x,y,x²,y²,xy,cont,h`. Skaitliski stabilākai risināšanai lietotā bāze ir iepriekš dotā `f=(1,x′,y′,x′²,y′²,x′y′,cont/30,h/100)`. Skaitļi 500000, 300000, 100000, 30 un 100 ir bāzes pārveides konstantes, kas saglabā sākotnējā R modeļa drifta telpu.

`cont_tas` un `cont_pr` ir dotās interpolācijas palīgdatnes kontinentalitātes kovariāti. Programma nolasa jau sagatavotas vērtības. Šajā repozitorijā nav šo kovariātu sākotnējā ģenerēšanas algoritma, un pilnai atkārtošanai vajadzīgas oriģinālās palīgdatnes. Kovariātu fizikālo mērogu nevajag patvaļīgi interpretēt kā attālumu līdz jūrai. Dalījums ar 30 ir skaitliska pārveide. `h5` ir tieši palīgrežģa lauks, ko R kods lieto kā augstumu. Tā sākotnējās sagatavošanas metode pašā sasaluma kodā nav definēta.

Ja ir `n` stacijas, `F` ir `n×8` drifta matrica, `C` ir `n×n` kovariāciju matrica un `k₀` ir `n` elementu kovariāciju vektors starp stacijām un šūnu. Ekvivalents svaru risinājums ir

```text
[C   F] [λ] = [k₀]
[Fᵀ  0] [μ]   [f₀]

Fᵀ λ = f₀
ẑ₀ = λᵀ z
```

`λ` ir bezdimensionāli interpolācijas svari. `μ` ir ierobežojumu reizinātāji. Universālajā krīgingā svari var būt negatīvi, jo tiem vienlaikus jāatjauno drifta komponentes. Kodā efektivitātes dēļ vienu reizi stundā risina ekvivalentu sistēmu ar novērojumiem labajā pusē un pēc tam prognozē visās šūnās.

```text
[C   F] [α] = [z]
[Fᵀ  0] [β]   [0]
ẑ₀ = k₀ᵀ α + f₀ᵀ β
```

Pirms rezultāta publicēšanas izpilda `clip(ẑ₀,min(z),max(z))`. Krīginga dispersija šajā ieviešanā netiek aprēķināta vai izmantota klasifikācijā. Panelī sniegtais augsnes 15 cm RMSE attiecas uz atsevišķo IDW dziļuma temperatūras interpolāciju.

### Saistība ar oriģinālā R koda variogrammu

Dotā R funkcija izmanto

```r
mod <- t ~ x + y + I(x^2) + I(y^2) + x*y + cont + h
vario <- variogram(mod, observations)
vmodel <- vgm(var(observations$t), "Exp", range=ran, nugget=0)
v.fit <- fit.variogram(vario, vmodel, fit.ranges=FALSE, fit.sills=c(FALSE,TRUE))
uk <- krige(mod, observations, pred_grid, v.fit)
```

Eksponenciālās teorētiskās pusvariogrammas izteiksme pie `h>0` ir

```text
γ(h) = σ² [1 − exp(−h/r)]
γ(0) = 0
```

`r` ir eksponenciālais mērogs. Pie `h=r` kovariācijas attiecība ir `exp(−1)≈0,368`. Aptuveni pie `h=3r` tā ir 0,050. Šie 39,5 un 41,5 km nav stingra nulles korelācijas robeža.

R kodā pielāgo vienu partial-sill pie fiksēta diapazona un nulles nugget. Python izpildījums izmanto analītiski ekvivalentu vienības kovariācijas prognozi pie derīga pozitīva sill. Empīriskās variogrammas punktus un sill pielāgošanas diagnostiku Python neizvada. Ja R pielāgošana konkrētajā stundā deģenerējas vai dod nulles sill, R kļūdas ceļš var atšķirties no Python risinājuma. Šajā dokumentā dotā ekvivalence attiecas uz regulāru sistēmu ar pozitīvu sill, fiksētu diapazonu un to pašu staciju un kovariātu komplektu. Operatīvi papildus izmanto koda ranga, staciju skaita un nosacītības pārbaudes. Kovariācijas modelis ir izotrops. Virzienatkarīga anizotropija šajā aprēķinā nav ieviesta.

### Pilns krīginga skaitliskais piemērs

Šī ir sintētiska desmit staciju tabula HTDRY aprēķinam. Tai lieto `r=39,5 km`, staciju koordinātas un augstumu metros. `cont` ir piemēra kovariāts.

| Stacija | x, m | y, m | h, m | cont | T, °C | λ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 400000 | 200000 | 20 | 20 | −2,0 | −0,11064268 |
| B | 500000 | 200000 | 60 | 21 | −1,0 | 0,25049775 |
| C | 600000 | 200000 | 90 | 25 | 0,0 | 0,07907622 |
| D | 700000 | 200000 | 180 | 28 | 1,0 | −0,09893129 |
| E | 400000 | 300000 | 30 | 18 | −1,5 | 0,01633417 |
| F | 500000 | 300000 | 90 | 23 | −0,5 | 0,40928411 |
| G | 600000 | 300000 | 120 | 26 | 0,7 | 0,43614192 |
| H | 700000 | 300000 | 200 | 30 | 1,7 | 0,09823980 |
| I | 450000 | 400000 | 55 | 17 | −1,0 | −0,00592816 |
| J | 650000 | 400000 | 150 | 29 | 1,2 | −0,07407184 |

Šūnai `(550000,280000)`, augstumam `100 m` un `cont=24` ir

```text
x′ = 0,5, y′ = −0,2
f₀ = [1; 0,5; −0,2; 0,25; 0,04; −0,1; 0,8; 1]
d(A,B) = 100 km
C(A,B) = exp(−100/39,5) ≈ 0,0795
ẑ₀ = Σᵢ λᵢTᵢ = 0,03206198 °C
clip(0,03206198, −2,0, 1,7) = 0,03206198 °C
```

Pilnā bloku sistēma ir `18×18`, un tās 2-normas nosacītības skaitlis šajā piemērā ir ap 3832,64, kas ir zem `10⁹` robežas. Summā `Σλ=1`. Pēc ierobežojuma `Fᵀλ=f₀` atjaunojas arī pārējās septiņas drifta komponentes. Tuvākās stacijas ir F un G ap 53,85 km attālumā, tādēļ šūna izpilda HTDRY divu staciju 100 km pārklājumu.

HPRAB aprēķinā aizstāj novērojumu vektoru ar stundas nokrišņiem, izmanto `cont_pr` un `r=41,5 km`. Risināšanas un apgriešanas formulas paliek tās pašas. Piemēram, ja visas atlasītās stacijas rāda `P=0 mm`, pie derīga drifta un sistēmas rezultāts ir `0 mm`.

### IDW pilns skaitliskais piemērs

Sniega mērījumi trīs derīgās stacijās ir `5, 10, 20 cm`, attālumi `10,20,40 km`. Visas ir 80 km rādiusā un ietilpst piecu tuvāko atlasē.

```text
q = [1/10²; 1/20²; 1/40²] = [0,010000; 0,002500; 0,000625]
Σq = 0,013125
λ = [16/21; 4/21; 1/21]
S = (16·5 + 4·10 + 1·20)/21 = 6,666667 cm
```

Pie 10 un 82 km staciju attālumiem 80 km pamatrādiusā ir viena stacija. Rezerves 85 km rādiuss iekļauj abas, un panelī tiek parādīta paplašinātā pārklājuma atzīme. Pie attālumiem 10 un 86 km arī rezerves rādiusā paliek viena, tādēļ šūnā sniega aplēse nav pieejama.

Temperatūrai zāles augstumā tā pati svaru formula tiek piemērota °C vērtībām. Piemēram, temperatūras `−4,−2,1 °C` tajos pašos attālumos dod `G=(16·(−4)+4·(−2)+1·1)/21=−3,380952 °C`.

### HMTHAV trīs lietotnē redzamās nozīmes

| Rādītājs | Staciju atlase | Izmantošana |
| --- | --- | --- |
| `grass` | Visas derīgās HMTHAV stacijas, IDW līdz 5 tuvākajām, vismaz 2 līdz 75 km | Informatīvā šūnas temperatūra zāles augstumā |
| `grass_nearest` | Viena tuvākā derīgā HMTHAV stacija, bez 75 km izslēgšanas | Individuālais mērījums kopā ar attālumu |
| `grass_model` | Derīgas HMTHAV stacijas, kurām tajā pašā stundā derīgs HSNOW ir 0 cm, tālāk tas pats IDW | Virskārtas korekcija, ja arī šūnā `S=0` |

No vienas attālas stacijas var būt redzams individuālais mērījums, kamēr šūnas interpolācija ir tukša. Ja šūnā ir sniegs, korekcijas svars ir 0. Informatīvais HMTHAV rādītājs joprojām var būt redzams.

### Sešu staciju dziļuma interpolācija un kļūdas piemērs

Atļautie TPT15A ID ir `RIDM99MS`, `RIDO99MS`, `RILP99PA`, `RIPR99PA`, `RISI99PA`, `RIST99PA`. Termiskajā modelī izmanto 5 vai 6 derīgo staciju dienu. Šim IDW nav stundas meteoroloģijas rādiusa un piecu kaimiņu ierobežojuma.

Dienas IDW svarus izrēķina katrai šūnai. RMSE nosaka, pa vienai izslēdzot katru staciju un prognozējot tās temperatūru no pārējām. Formāli

```text
λⱼ⁽⁻ⁱ⁾ = max(dᵢⱼ,0,01 km)^−2 / Σₖ≠ᵢ max(dᵢₖ,0,01 km)^−2
D̂₋ᵢ = Σⱼ≠ᵢ λⱼ⁽⁻ⁱ⁾Dⱼ
eᵢ = D̂₋ᵢ − Dᵢ
RMSE = sqrt(Σᵢeᵢ²/n)
```

Ja sešām stacijām izslēgšanas kļūdas ir `0,5;−0,5;0,5;−0,5;0,5;−0,5 °C`, `RMSE=0,5 °C` un `E=0,5 °C`. Ja šūna ir 20 km no tuvākās stacijas, dienai ir visas sešas stacijas, individuālās ticamības faktors ir 1 un vecums ir 12 h, tad

```text
w_d = 0,75 · 1 · exp(−20/80) · 1 · (1−12/72)/(1+0,5/1,5)
    = 0,36506287
```

Pie interpolētā `D=−1,2 °C` iegūst `D_c=max(1,2−0,5,0)=0,7 °C`. Aukstuma papildinājums vienā stundā ir `0,30·0,36506287·0,7=0,07666320 °C·h`. Pozitīvās virskārtas siltuma vājināšanas reizinātājs ir `1−0,75·0,36506287≈0,726203`.

Ja `D=+0,3 °C` pie tā paša `E=0,5 °C`, gan `D_c`, gan `D_w` ir 0. Šī dienas temperatūra atrodas piesardzības joslā un neizraisa tiešu dziļuma aukstuma vai siltuma korekciju.

## Stundas termiskās loģikas izvērsti piemēri

### Sniega izolācijas ietekme

| S, cm | B = exp(−S/12) | Izolācija 1−B | U pie T=−6 °C un w_g=0, °C |
| ---: | ---: | ---: | ---: |
| 0 | 1,000000 | 0,000000 | −6,000000 |
| 5 | 0,659241 | 0,340759 | −3,955444 |
| 10 | 0,434598 | 0,565402 | −2,607589 |
| 12 | 0,367879 | 0,632121 | −2,207277 |
| 20 | 0,188876 | 0,811124 | −1,133254 |
| 30 | 0,082085 | 0,917915 | −0,492510 |

`U` šeit ir modeļa efektīvās virskārtas termiskais signāls. Sniega biezumam palielinoties, gaisa temperatūras ietekme samazinās, tuvojoties 0 °C. Šajā formulā nav izmērīta zem sniega esošā faktiskā temperatūra.

### Vienas stundas pilns aprēķins ar dziļuma korekciju

Pieņem `T=+3 °C`, `S=0`, nav derīgas HMTHAV korekcijas, `D=−1,2 °C`, `E=0,5 °C`, `w_d=0,36506287`, sākotnēji `F=90`, `J=2 °C·h`.

```text
B = 1, w_g = 0, U = 3 °C
C = max(−3−0,2,0) = 0
W = max(3−0,2,0) = 2,8 °C
D_c = 0,7 °C, D_w = 0
 a = 0 + 0,30·0,36506287·0,7 = 0,07666320 °C
 b = 0,65·(1−0,75·0,36506287)·2,8 = 1,32168919 °C
F_nākamais = 90 + 0,07666320 − 1,32168919 = 88,75497401 °C·h
J_nākamais = 2 + 2,8 − 0,07666320 = 4,72333680 °C·h
```

Lai gan virskārta ir pozitīva, `J<8`. Kategorija ir 3, jo `F≥48`. Turpinoties siltumam, `J` var pārsniegt 8, un pie `U>0,2`, `F≥8` kategorija kļūs 4. Temperatūrai atkal nokrītot zem nulles, atjaunosies aukstuma pieaugums un mazināsies `J`.

### Temperatūras logu piemērs

Pieņem, ka pēdējās 24 h ir 12 h ar `T=−2 °C` un pēc tam 12 h ar `T=+3 °C`. Tad

```text
T_vid = (12·(−2)+12·3)/24 = 0,5 °C
T_min = −2 °C, T_max = 3 °C
GD_plus = 12·3 = 36 °C·h
GD_minus = 12·2 = 24 °C·h
```

Ja `T_t=3`, `T_t−6=1`, `T_t−24=−2` un `T_t−72=−5 °C`, tad tendences ir attiecīgi `0,333333`, `0,208333` un `0,111111 °C/h`. Tendence ir galapunktu starpība dalīta ar stundām. Tā netiek ievadīta `F` atjaunošanas formulā un pati par sevi nemaina kategoriju.

### Kušanas prioritāte un sablīvēšanās piemēri

Ja iepriekš bija `S_t−24=10 cm`, tad `K=0,5+0,08·10=1,3 cm`, un kušanai vajadzīgais zudums ir stingri lielāks par `1,3+0,5=1,8 cm`.

| Situācija | Rezultāts |
| --- | --- |
| Sega sarūk no 10 līdz 9 cm, gaiss silts | 1 cm zudums neizpilda 1,8 cm slieksni |
| Sega sarūk no 10 līdz 8,2 cm | Zudums precīzi uz sliekšņa neizpilda stingro `>` nosacījumu |
| Sega sarūk no 10 līdz 6 cm, `M₂₄≥18`, `T_t>0,5`, pārklājums pietiekams | Kartes klase 5 |
| Sega pieaug no 10 līdz 13 cm | Zuduma nosacījums neizpildās arī pie pozitīvas temperatūras |
| Sega sarūk no 10 līdz 6 cm, bet pieejamas tikai 21/24 nokrišņu stundas | Aktīvās kušanas kategorija neaktivizējas |
| Sega izzudusi līdz 0 cm, bet 24 h iepriekš bija vismaz 2 cm un pārējie nosacījumi izpildās | Aktīvas kušanas klase var saglabāties |

Sablīvēšanās aplēse piedalās kušanas lēmumā. Tā nepārveido sniega blīvumu un neizveido jaunu sniega biezuma laika rindu. Snigšanu atspoguļo pozitīva novērotās vai interpolētās segas izmaiņa. Modelis nekonvertē aukstā laikā izmērītos nokrišņu mm uz jauniem sniega cm.

## Laika rindu, atmiņas un izvades precizējumi

### Inicializācijas formula precīzi pēc koda

`L` ir jaunākais atlasītais stundas termiņš. `A(L)` ir tā paša gada 1. augusta 00.00 UTC. Sākumu aprēķina

```text
start_natural = max(L−340 dienas, min(A(L), L−(1440+72) h))
```

Stundas ir ieskaitītas ar abiem intervāla galiem. Derīgo stundu skaitītājs `V` sākas ar 0 un katrā stundā palielinās par 1, ja `T` un `S` ir derīgi un `V<1440`. Tālāk tas paliek 1440. Pilnai klasifikācijai vajag `V≥1296`, vismaz 1440 h kalendāra inicializāciju vai saderīgu kontrolpunktu, 22/24 un 65/72 nesenas derīgas stundas.

Koda atmiņa netiek automātiski dzēsta, kalendāram pārejot uz nākamo rudeni. Saderīgā kontrolpunkta `F,J` turpinās caur sezonām. Ilgstošs siltums tos ar aprakstītajām formulām var novest līdz nullei. Sākuma 1. augusta izvēle ir pilnas inicializācijas noteikums. TPT15A pieejamā vēsture sākas 2026. gada 1. septembrī, tādēļ agrākās inicializācijas stundās dziļuma korekcijas svars ir 0.

### Trūkstošas stundas un pietiekamība

| Gadījums | Precīza rīcība |
| --- | --- |
| Nav T vai S | `F,J,V` šajā stundā neizmaina. Šī stunda ir nederīga termiskās pietiekamības logā. |
| Nav HMTHAV | `w_g=0`, virskārtas signāls var būt iegūts no T un S. |
| Nav piecu derīgu TPT15A staciju vai diena ≥72 h veca | `w_d=0`, dziļuma korekcijas nav. |
| Nav HPRAB | Sasaluma atmiņa var turpināties. Kušanas stundas ieguldījums ir tukšs. |
| Logā 22 derīgas no 24 stundām | Summa ir no tām 22 stundām. Vidējo dala ar 22. Līdz 24 stundām nepārmēro. |
| Logā 21 derīga no 24 stundām | Attiecīgā summa un statistika ir tukša. |
| Nav tieši 24 h vecās sniega vērtības | `ΔS₂₄` ir tukšs, aktīvās kušanas nosacījums neizpildās. |
| Pašreizējais T,S ir derīgs, bet 72 h pārklājums <65 stundām | Abas klasifikācijas ir 6. |
| Jaunākais kopējais avota termiņš sasniedz 9 h vecumu | Aktuālās kartes kategorijas kļūst 6. |

Nokrišņu nepietiekamība pati par sevi nepārvērš citādi derīgu sasaluma kategoriju par 6. Tā atņem pierādījumu aktīvas kušanas kategorijai. Atmiņa tiek apturēta datu pārtraukumā, tādēļ gari nezināmu apstākļu intervāli ir papildu nenoteiktības avots arī pēc lokālā pārklājuma atjaunošanās.

### Kontrolpunktu atkārtotā lietošana

Kontrolpunktā ieraksta stāvokli pēc stundas `L−72 h`. Nākamajā ciklā veco stāvokli ielasa un fizisko akumulāciju atsāk no nākamās stundas. Logiem vajadzīgās agrākās stundas nolasa papildus, bet tās vēlreiz nepieskaita atmiņai. Saglabātā stāvokļa matrica ir `3×64579` ar `F,J,V`.

Kontrolpunkta pazīme satur režģa identitāti un SHA-256 no konfigurācijas baitu virknes kopā ar telpisko palīgdatu kontrolsummu. Telpisko palīgdatu kontrolsumma veidota no režģa CSV un staciju GPKG failu SHA-256 vērtībām. Konfigurācijas vai palīgdatu maiņa izraisa pilnu inicializāciju. Matemātiskā koda maiņas gadījumā jāpalielina konfigurācijas `version`, jo kods pats netiek iekļauts šajā kontrolpunkta pazīmē.

Pēdējo 72 h avota labojumus atkārtotā apstrāde var ievērot. Agrāku labojumu iekļaušanai vajadzīga pilna inicializācija vai agrāks kontrolpunkts. Tādēļ vēsturiska pārrēķina rezultāts var atšķirties no agrāk publicētā stāvokļa.

### Skaitliskā precizitāte un datnes

Lielākā daļa režģa stāvokļu tiek turēti `float32`. Krīginga sistēma tiek risināta ar NumPy dubultprecizitātes matricām. Publicējot rādītāju `x`, lieto

```text
stored = round_to_nearest_even(scale·x)
x_display = stored/scale
```

Temperatūras tendencēm `scale=1000`, pārējiem termiskā produkta rādītājiem `scale=100`. Trūkstošas vērtības kods ir `−2147483648` 32 bitu veselajā skaitlī. Skaitītāji un metožu kodi arī tiek saglabāti ar to pašu mērogošanas shēmu. Aprēķinu kategoriju nosaka pirms šīs publicēšanas noapaļošanas. Pie sliekšņa panelī noapaļotais skaitlis var izskatīties precīzi vienāds ar slieksni, lai gan iekšējais skaitlis nedaudz atšķiras.

`latest.json` satur laiku, kategorijas, režģa identitāti un rādītāju shēmu. `metrics.bin.gz` satur pa rādītājiem sakārtotu `int32` matricu. Kategoriju Base64 virknē pirmās 64 579 vērtības ir kartes kategorija, nākamās 64 579 ir neatkarīgais stāvoklis. `checkpoint.npz` saglabā atmiņu nākamajam ciklam. Pilno rādītāju datnes SHA-256 pārbaude aizsargā pret kategoriju un indeksu dažādu laidienu sajaukšanu.

### Mantotā TPT15A papildu slāņa atšķirības

Papildu 15 cm temperatūras slānis saglabā iepriekš izveidoto diennakts produktu. Tajā IDW attāluma grīda ir `10⁻⁸ m`, jauda 2, prognoze noapaļota līdz 0,001 °C. Termiskajā modelī lieto 0,01 km attāluma grīdu un publicē 0,01 °C rādītāju. Tādēļ ļoti tuvu stacijai var būt neliela skaitliska atšķirība starp šiem produktiem.

Mantotais 15 cm ieguves skripts avota temperatūrām pārbauda `−40…+40 °C`, un šajā skriptā interpolācijas kvalitātes karodziņi netiek izfiltrēti. Termiskā modeļa `DeepGrid` vēlāk lieto konfigurācijas `−50…+40 °C` un jaunākajai pilnajai dienai pieejamos karodziņus. Agrāko dienu publicētajā staciju vēsturē individuālo karodziņu nav. Turklāt dziļuma vēsturei lieto staciju produkta koordinātas, nevis katrai agrākai dienai atsevišķi atlasītu vēsturisko pozīciju. Šīs ir faktiskās ieviešanas robežas.

### Reproducējamības prasības

Pilnam atkārtojumam vajadzīga konfigurācija, modeļa kods, CLIDATA piekļuve attiecīgā perioda rindām, staciju ģeogrāfijas vēsture, esošās KIRI ģeometrijas identitāte, abu interpolācijas palīgdatņu kopijas un 15 cm staciju vēstures produkts. Tās pašas formulas ar citām kovariātu datnēm vai labotiem meteoroloģiskajiem avota datiem var dot atšķirīgu rezultātu.

Vēsturiskā pārrēķina pašreizējā komandā `--start` un `--end` izveido dienas kartes plkst. 12.00 pēc Rīgas laika. 2026. gada 1. novembra–2. decembra 32 šādi sagatavotās kartes ir atzīmētas ar `daily_model`. Agrāko atsevišķo ciklu laiki saglabā savu atskaites termiņu. Aprēķinā ievades stundas ierobežo līdz šim termiņam. TPT15A lieto tikai pabeigtu iepriekšējo dienu. Pašreiz pieejamā labotā CLIDATA vēsture nevar pierādīt, kāda precīza datu revīzija bija pieejama sākotnējā novērojuma dienā.

Konfigurācija saglabā visus maināmos termiskā klasifikatora koeficientus. Koda struktūrā fiksēti ir parametru kodi, krīginga astoņu locekļu bāze un tās skaitliskā mērogošana, sešu atļauto 15 cm staciju ID, termisko kategoriju kodi un datņu kodējums. Mantotā papildu 15 cm slāņa skriptā daži tā agrākie parametri joprojām ir koda konstantes. Mainot matemātiku, šis apraksts un konfigurācijas modeļa versija jāpārskata kopā.

## Pārbaudāms koeficientu reģistrs

Tālāk tabulā uzskaitīti visi konfigurācijas lauki šīs redakcijas sagatavošanas brīdī. Tabulas vērtības iegūtas no faktiskās konfigurācijas. Vārds “provizorisks” nozīmē ieviešanas izvēli, kurai nav veikta neatkarīga lauka kalibrēšana. Literatūras atsauces pamato procesa vai metodes izvēli, neapstiprinot katra skaitļa kalibrāciju.

| Konfigurācijas lauks | Vērtība | Vienība | Pamatojums un nozīme |
| --- | --- | --- | --- |
| `version` | `3` | — | Kontrolpunkta un konfigurācijas modeļa versija. Palielina, mainot algoritmu. |
| `initial_month` | `8` | mēnesis | Pilnas inicializācijas mērķa mēnesis augusts. Sezonāla ieviešanas izvēle. |
| `initial_day` | `1` | diena | Inicializācijas mērķa diena. Sezonāla ieviešanas izvēle. |
| `warmup_hours` | `1440` | h | 1440 h ir 60 dienas. Empīrisks minimālais kalendāra iesildīšanas apjoms. |
| `warmup_fraction` | `0.9` | daļa | Vismaz 90 % derīgo inicializācijas stundu. Provizorisks. |
| `archive_max_days` | `340` | dienas | Pilnas inicializācijas un kontrolpunkta vecuma robeža. Operatīva izvēle. |
| `revision_hours` | `72` | h | Atkārtoti aprēķināmais logs avota labojumiem. Operatīva izvēle. |
| `stale_hours` | `9` | h | Aktualitātes robeža sešu stundu darba ciklam ar rezervi. Operatīva izvēle. |
| `idw_power` | `2` | — | Apgrieztā kvadrātattāluma svars HSNOW un HMTHAV. Metodes izvēle. |
| `distance_floor_km` | `0.01` | km | Attāluma grīda IDW svara stabilizēšanai. Skaitliska izvēle. |
| `max_neighbors` | `5` | stacijas | Maksimālais tuvāko staciju skaits HSNOW un HMTHAV IDW. Provizorisks. |
| `inputs.HTDRY.bounds` | `[-50, 50]` | °C | LVĢMC kataloga fizikālās robežas. Filtrs pirms interpolācijas. |
| `inputs.HTDRY.radius_km` | `100` | km | Pamata pārklājuma rādiuss. Provizorisks. |
| `inputs.HTDRY.min_stations` | `2` | stacijas | Lokālā pārklājuma minimums. Provizorisks. |
| `inputs.HSNOW.bounds` | `[0, 150]` | cm | LVĢMC kataloga fizikālās robežas. Filtrs pirms interpolācijas. |
| `inputs.HSNOW.radius_km` | `80` | km | Pamata pārklājuma rādiuss. Provizorisks. |
| `inputs.HSNOW.min_stations` | `2` | stacijas | Lokālā pārklājuma minimums. Provizorisks. |
| `inputs.HSNOW.extended_radius_km` | `85` | km | Rezerves pārklājums retā staciju tīklā. Provizorisks. |
| `inputs.HPRAB.bounds` | `[0, 250]` | mm | LVĢMC kataloga fizikālās robežas. Filtrs pirms interpolācijas. |
| `inputs.HPRAB.radius_km` | `70` | km | Pamata pārklājuma rādiuss. Provizorisks. |
| `inputs.HPRAB.min_stations` | `2` | stacijas | Lokālā pārklājuma minimums. Provizorisks. |
| `inputs.HPRAB.extended_radius_km` | `85` | km | Rezerves pārklājums retā staciju tīklā. Provizorisks. |
| `inputs.HMTHAV.bounds` | `[-30, 60]` | °C | LVĢMC kataloga fizikālās robežas. Filtrs pirms interpolācijas. |
| `inputs.HMTHAV.radius_km` | `75` | km | Pamata pārklājuma rādiuss. Provizorisks. |
| `inputs.HMTHAV.min_stations` | `2` | stacijas | Lokālā pārklājuma minimums. Provizorisks. |
| `windows_hours` | `[6, 24, 72]` | h | Gaisa temperatūras tendenču logi. Otrais un trešais elements kodā nosaka 24/72 h statistiku un pārklājumu. |
| `window_fraction` | `0.9` | daļa | Derīgo novērojumu minimums logos. 90 % nozīmē 22/24 un 65/72. Provizorisks. |
| `snow_changes_hours` | `[24, 48]` | h | Sniega biezuma galapunktu izmaiņas. Pirmais elements kušanas algoritmā ir 24 h. |
| `snow_insulation_cm` | `12` | cm | Eksponenciālās izolācijas vājināšanās mērogs. Provizorisks. |
| `temperature_deadband_c` | `0.2` | °C | Neitrālā temperatūras josla ap nulli aukstuma/siltuma ieguldījumam. Provizorisks. |
| `deep_bounds_c` | `[-50, 40]` | °C | Dziļuma temperatūras diapazons pēc kataloga. Iepriekšējais avota skripts papildus pārbauda −40…40 °C. |
| `deep_idw_power` | `2` | — | 15 cm virsmas IDW jauda. Esošās kartes metode. |
| `deep_min_stations` | `5` | stacijas | Minimālais dienas staciju skaits termiskā modeļa dziļuma korekcijai. Provizorisks. |
| `deep_station_count` | `6` | stacijas | Pilnais esošā TPT15A tīkla staciju skaits. Ievades datu struktūra. |
| `deep_age_hours` | `72` | h | Dienas korekcijas maksimālais vecums un lineārās vājināšanās mērogs. Provizorisks. |
| `deep_distance_km` | `80` | km | Dziļuma korekcijas eksponenciālās attāluma vājināšanās mērogs. Provizorisks. |
| `deep_uncertainty_floor_c` | `0.35` | °C | Minimālā piesardzības josla D_c un D_w. Provizorisks. |
| `deep_rmse_scale_c` | `1.5` | °C | RMSE vājinājuma mērogs dziļuma svaram. Provizorisks. |
| `deep_quality_factor` | `0.75` | — | Dziļuma novērojumu kopējais kvalitātes reizinātājs. Provizorisks. |
| `deep_derived_factor` | `0.5` | — | Samazinātā ticamība stacijai ar A/E/i atzīmi. Provizorisks. |
| `deep_rejected_flags` | `"?RNXx#"` | rakstzīmes | Atzīmju kopa 15 cm jaunākās dienas noraidīšanai. Avota kvalitātes atlase. |
| `deep_derived_flags` | `"AEi"` | rakstzīmes | Atzīmes samazinātam 15 cm korekcijas svaram. Avota atlase un provizorisks svars. |
| `deep_cold_rate` | `0.3` | — | Dziļuma aukstuma ietekme sasaluma pieaugumā. Provizorisks. |
| `deep_warm_rate` | `0.2` | — | Dziļuma siltuma ietekme sasaluma indeksa samazinājumā. Provizorisks. |
| `deep_thaw_protection` | `0.75` | — | Maksimālais virskārtas siltuma vājinājums pie dziļuma aukstuma. Provizorisks. |
| `thaw_rate` | `0.65` | — | Virskārtas siltuma ieguldījuma koeficients F samazinājumā. Provizorisks. |
| `frost_cap_degree_hours` | `1000` | °C·h | F augšējā atmiņas robeža. Provizorisks. |
| `thaw_cap_degree_hours` | `1000` | °C·h | J augšējā atmiņas robeža. Provizorisks. |
| `thaw_refreeze_rate` | `1.0` | — | Aukstuma ietekmes koeficients J samazinājumā. Provizorisks. |
| `freeze_onset_degree_hours` | `8` | °C·h | Uzkrātā aukstuma sākuma slieksnis F. Provizorisks. |
| `frozen_degree_hours` | `48` | °C·h | Sasalušas kategorijas slieksnis F. Provizorisks. |
| `partial_thaw_degree_hours` | `8` | °C·h | Daļēja atkušņa slieksnis J. Provizorisks. |
| `melt_base_c` | `0.5` | °C | Pozitīvā kušanas siltuma sākuma temperatūra un pašreizējās temperatūras nosacījums. Provizorisks. |
| `rain_min_c` | `1.5` | °C | Silto nokrišņu papildsignāla sākums. Provizorisks. |
| `rain_bonus_degree_hours_per_mm` | `2` | °C·h/mm | HPRAB reizinātājs potenciālajā kušanas indeksā. Provizorisks. |
| `melt_snow_cm` | `1` | cm | Segas klātbūtnes slieksnis stundas kušanas indeksam. Provizorisks. |
| `melt_previous_snow_cm` | `2` | cm | Sniega minimums 24 h iepriekš aktīvas kušanas lēmumam. Provizorisks. |
| `melt_min_degree_hours` | `18` | °C·h | 24 h potenciālās kušanas slieksnis. Provizorisks. |
| `melt_compaction_cm` | `0.5` | cm | 24 h sablīvēšanās aplēses konstante. Provizorisks. |
| `melt_compaction_fraction` | `0.08` | — | Iepriekšējās segas daļa sablīvēšanās aplēsē. Provizorisks. |
| `melt_extra_loss_cm` | `0.5` | cm | Papildu sniega zuduma rezerve virs sablīvēšanās aplēses. Provizorisks. |
| `hourly_rejected_flags` | `"?RNXx#"` | rakstzīmes | Stundas kvalitātes atlases noraidāmās atzīmes. |
| `hourly_period_end_offset_hours` | `1` | h | Pāreja no CLIDATA sākuma stundas uz intervāla beigu termiņu. |
| `grass_max_snow_cm` | `0` | cm | Maksimālais sniegs HMTHAV modeļa atlasē un šūnas korekcijā. Piesardzīgs bezsniega nosacījums. |
| `grass_weight` | `0.65` | — | HMTHAV maksimālais svars virskārtas signālā. Provizorisks. |
| `grass_distance_km` | `50` | km | HMTHAV svara eksponenciālās vājināšanās mērogs. Provizorisks. |
| `grid_match_m` | `1` | m | Pieļaujamā palīgrežģa centra nesakritība. Ģeometrijas kontrole. |
| `kriging.min_stations` | `10` | stacijas | 10 stacijas astoņu koeficientu driftam. Operatīva stabilitātes izvēle. |
| `kriging.max_condition` | `1000000000.0` | — | Bloku sistēmas 2-normas nosacītības maksimālais skaitlis. Skaitliska izvēle. |
| `kriging.station_match_km` | `1` | km | Pieļaujamā vēsturiskās un atsauces stacijas koordinātu atšķirība. Provizorisks. |
| `kriging.excluded_stations` | `["RIAS99PA", "RIRE99MS"]` | ID | Izslēgšana pārņemta no dotās R funkcijas. |
| `kriging.ranges_km.temperature` | `39.5` | km | HTDRY eksponenciālais mērogs no dotās R funkcijas. |
| `kriging.ranges_km.precipitation` | `41.5` | km | HPRAB eksponenciālais mērogs no dotās R funkcijas. |
| `kriging.families.HTDRY` | `"temperature"` | metode | HTDRY piesaiste temperatūras driftam un 39,5 km mērogam. |
| `kriging.families.HPRAB` | `"precipitation"` | metode | HPRAB piesaiste nokrišņu driftam un 41,5 km mērogam. |

## Validācijas pierādījumu interpretācija

Sintētiskās kategoriju pārbaudes izmanto īstas programmas funkcijas un nosaka, vai formulām ir gaidītā uzvedība noteiktos piemēros. Krīginga pārbaude pret R `gstat` nosaka divu realizāciju skaitlisku atbilstību. 15 cm staciju izslēgšanas RMSE nosaka interpolācijas kļūdu pie atliktajām stacijām. Neviena no šīm trim pārbaudēm nesniedz neatkarīgi noteiktu faktiskā sasaluma kategoriju precizitāti laukā.

Temperatūra 15 cm dziļumā jau piedalās modelī. Tās izmantošana vienlaikus kā vienīgajam neatkarīgajam validācijas etalonam dotu cirkulāru novērtējumu. Lauka validācijai jāizmanto atsevišķi sasaluma, ledus vai fāzes novērojumi un telpiski vai laikā atdalīta pārbaudes izlase.

Ieteicamie validācijas aprēķini pēc etalonkopas iegūšanas ir

```text
precision_k = TP_k/(TP_k+FP_k)
recall_k = TP_k/(TP_k+FN_k)
F1_k = 2·precision_k·recall_k/(precision_k+recall_k)
MAE_T = mean(|T_hat−T_obs|)
RMSE_T = sqrt(mean((T_hat−T_obs)²))
laika_kļūda = prognozētais_epizodes_sākums − novērotais_epizodes_sākums
```

`TP,FP,FN` ir pareizi pozitīvie, kļūdaini pozitīvie un kļūdaini negatīvie gadījumi attiecīgajai kategorijai. Ja saucējs ir 0, rādītāju atzīmē kā nenosakāmu. Šie ir turpmākās lauka validācijas rādītāji. Pašreizējais operatīvais modelis tos neizmanto klasifikācijā.

Papildu nenoteiktības avoti ir neregulāri staciju mērījumi, krīginga kovariātu nepilnīga sākotnējā dokumentācija, sniega sensoru apkārtne, 1 cm sniega kataloga solis, piezemes temperatūras ekspozīcija un zemes seguma atšķirības. Modeļa klase “sasalusi augsne” izsaka klasifikatora meteoroloģisko spriedumu. Laukā faktiskā ūdens fāze un sasaluma dziļums var atšķirties.

## Atsauces

- gstat dokumentācija par teorētiskās variogrammas definēšanu un pielāgošanas parametriem. [vgm](https://r-spatial.github.io/gstat/reference/vgm.html), [fit.variogram](https://r-spatial.github.io/gstat/reference/fit.variogram.html)

- LVĢMC parametru definīcijas verificētas CLIDATA elementu katalogā un operatīvās datu kopas metadatos. [Hidrometeoroloģiskie novērojumi](https://data.gov.lv/dati/lv/dataset/hidrometeorologiskie-noverojumi)
- WMO. *Guide to Instruments and Methods of Observation*, WMO-No. 8, I sējums, 2. nodaļa. Gaisa, piezemes, augsnes un sniega mērījumu ekspozīcija. [WMO rokasgrāmata](https://amc.namem.gov.mn/wp-content/uploads/WMO/1.%208_I-2023_en.pdf)
- Pebesma, E. J. (2004). *Multivariable geostatistics in S: the gstat package*. Universālā krīginga aprēķina ietvars. [Computers & Geosciences](https://doi.org/10.1016/j.cageo.2004.03.012)
- Zhang, T. (2005). *Influence of the seasonal snow cover on the ground thermal regime: An overview*. Sniega segas izolācijas mehānisms. [Reviews of Geophysics](https://doi.org/10.1029/2004RG000157)
- Sturm, M., Holmgren, J., König, M., Morris, K. (1997). *The thermal conductivity of seasonal snow*. Sniega struktūras un blīvuma ietekme. [Journal of Glaciology](https://doi.org/10.3189/S0022143000002781)
- Hock, R. (2003). *Temperature index melt modelling in mountain areas*. Grādstundu pieejas pamatojums un robežas. [Journal of Hydrology](https://doi.org/10.1016/S0022-1694(03)00257-9)

Visas maināmās skaitliskās modeļa vērtības ir [konfigurācijā](data/thermal/config.json). Stundas klasifikācijas kods ir `scripts/frost_model.py`, telpiskā metode ir `scripts/frost_spatial.py` un atjaunošanas kods ir `scripts/update_thermal.py`.

Pēc sekmīgas atvasināto datu nosūtīšanas dators pats pieprasa GitHub publicēšanas darbplūsmas palaišanu. 25. minūtē sagatavotais produkts šo pieprasījumu izdara no 35. minūtes. Pārejošas pieprasījuma kļūdas atkārto līdz trim reizēm. GitHub grafika izsaukumi papildus pārbauda aktuālo Rīgas ciklu arī aizkavētas palaišanas gadījumā.

## Apraksta sasaistīšana ar realizāciju

Tabula fiksē pārbaudīto datņu SHA-256 vērtības šīs redakcijas sagatavošanas brīdī. Operatīvie datu atjauninājumi var mainīt repozitorija kopējo revīziju, nemainot šo matemātisko algoritmu.

| Datne | Atbildība | SHA-256 |
| --- | --- | --- |
| [scripts/frost_observations.py](https://github.com/dboka/TESTING_MANURE_SPREADING/blob/f82c66849c4211d1941f2e23afc7354b44219c0f/scripts/frost_observations.py) | Stundas atlase, koordinātu transformācija, kvalitātes filtri | `3954811aab8785dfe9156a6587f8ed224bab204d0236de5e1c05100e28929fc4` |
| [scripts/frost_spatial.py](https://github.com/dboka/TESTING_MANURE_SPREADING/blob/f82c66849c4211d1941f2e23afc7354b44219c0f/scripts/frost_spatial.py) | Universālais krīgings, bāze, kovariācija un ierobežošana | `9414f8592f83506fd13e21f3822a0a3f7e8ce7d6161823adecc4f9f3f757d379` |
| [scripts/update_thermal.py](https://github.com/dboka/TESTING_MANURE_SPREADING/blob/f82c66849c4211d1941f2e23afc7354b44219c0f/scripts/update_thermal.py) | IDW, pārklājums, 15 cm korekcija, laika apstrāde un publicējamie indeksi | `47fe03c654476d14f1feb7398493be8a786ae529163f834d6bb3afdecb8abd35` |
| [scripts/frost_model.py](https://github.com/dboka/TESTING_MANURE_SPREADING/blob/f82c66849c4211d1941f2e23afc7354b44219c0f/scripts/frost_model.py) | Stundas atmiņa un klasifikācijas lēmumi | `05e628f9f8202a7a48a779a75c49bf067dbee21bf629d8fbeb58bd102d76d954` |
| [data/thermal/config.json](data/thermal/config.json) | Visu maināmo koeficientu vērtības | `5a60bf02a6d7dad0deacb608dac0b4354a33993a4aa08c889c37059e3c3c7118` |
| [scripts/build_thermal_history.py](https://github.com/dboka/TESTING_MANURE_SPREADING/blob/f82c66849c4211d1941f2e23afc7354b44219c0f/scripts/build_thermal_history.py) | Vēsturisko datumu un ciklu pārrēķins | `0c7fa64cd7da4be2cc96724a941c753e528ab529b2486b9864d5704034d5b9ca` |

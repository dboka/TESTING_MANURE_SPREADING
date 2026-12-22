# KIRI augsnes termiskais stāvoklis V4

Redakcija: 2026. gada 22. decembris. Rīkā izmantota konfigurācijas versija **4**, fiksētais kandidāts **KIRI_V4_t3_f436**. Atkušanas koeficients ir **3**, sasaluma indeksa augšējā robeža **436 °C·h**. Pārējās V3 formulas, ievades un sniega kušanas modulis saglabāti. Pilna mašīnlasāma konfigurācija: [config.json](data/thermal/config.json).

## Ievades un laiks

Katras KIRI 1 × 1 km šūnas stāvokli integrē pa stundām no 1. augusta UTC. Vajag 1440 iesildīšanas stundas un vismaz 90% derīgu ievadu. Izmanto LVĢMC novērojumus: HTDRY (gaiss), HSNOW (sniega sega), HPRAB (stundas nokrišņi), HMTHAV (temperatūra zāles augstumā) un sešu staciju TPT15A (15 cm diennakts vidējā augsnes temperatūra). Stundas avota laika sākumam pieskaita vienu stundu; modelis izmanto tikai noslēgtus periodus. Vēsturiskā termiņā neviena ievade nepārsniedz šo termiņu.

TPT15A izmanto tikai no iepriekšējās pilnās vietējās dienas; vecuma svars izzūd 72 stundās. Gan jaunākajai, gan vēsturiskajām dienām saglabā FI/FII karodziņus: `? R N X x #` noraida, `A E i` samazina ticamību. Jaunajā produktā arī 15 cm ievades sākas 1. augustā. Sešu staciju IDW virsma ir korekcija; tā nav neatkarīgs lauka virskārtas mērījums.

HTDRY un HPRAB aprēķina ar universālo krīgingu LKS-92 koordinātēs. Drifts ir `1 + x + y + x² + y² + xy + cont + h`, eksponenciālie mērogi 39,5 km un 41,5 km, vismaz 10 stacijas un nosacītības skaitlis līdz 10⁹. Šūnā vajag vismaz divas stacijas 100 km gaisam un 70 km nokrišņiem (vajadzības gadījumā 85 km). HSNOW un HMTHAV izmanto IDW p=2, līdz pieciem tuvākajiem kaimiņiem: sniegam 80 km (vajadzības gadījumā 85 km), zāles temperatūrai 75 km. Nepietiekamu pārklājumu saglabā kā trūkstošus datus. 1 km attēlošanas režģis nenozīmē 1 km novērojumu izšķirtspēju.

## Stundas stāvoklis

Sniega transmisija `B=exp(−S/12)`. Zāles korekcijas svars ir `w_g=0,65·exp(−d_g/50 km)` tikai tad, ja gan šūnā, gan izmantotajā stacijā novērots 0 cm sniega. Virskārtas signāls `U=(1−w_g)·B·T_air+w_g·T_grass`. Ja zāles mērījuma nav, svars ir nulle.

Ar neitrālo joslu 0,2 °C: `C=max(0,−U−0,2)` un `W=max(0,U−0,2)`. Dziļās augsnes aukstuma un siltuma signāliem atņem nenoteiktības rezervi (vismaz 0,35 °C, citādi staciju LOO RMSE). `w_d` apvieno staciju skaitu, attālumu, kvalitāti, RMSE un vecumu.

```text
a = C + 0,30 · w_d · D_cold
b = 3 · (1 − 0,75 · w_d · 1[D_cold>0]) · W + 0,20 · w_d · D_warm
F(t) = clip(F(t−1) + a − b, 0, 436)
J(t) = clip(J(t−1) + W − a, 0, 1000)
```

Laika solis ir viena stunda; F un J vienība ir °C·h. Ja F kļūst nulle, J atiestata. Ja trūkst gaisa vai sniega ievades, atmiņu šajā stundā nepapildina. Ja nepietiek derīgo stundu 24/72 h logā, klasifikācija ir nepieejama.

Kategoriju secība: nepietiekami dati; daļēji atkususi augsne (`F≥8`, `U>0,2`, `J≥8`); sasalusi (`F≥48`); augsne sasalst (`F≥8` vai `U<−0,2`); nesasalusi. Neatkarīgo augsnes stāvokli glabā atsevišķi no sniega kušanas virskategorijas.

Aktīvai sniega kušanai vajag pietiekamu ievadi, gaisu virs 0,5 °C, vismaz 2 cm sniega pirms 24 h, zudumu virs sablīvēšanās aplēses `0,5+0,08·S_previous` un papildu 0,5 cm, kā arī kušanas indeksu vismaz 18 °C·h. Kušanas stundas ieguldījums ir pozitīvā temperatūra virs 0,5 °C plus divkārši nokrišņi, ja gaiss ir vismaz 1,5 °C. Šis modulis V4 nav mainīts.

## Kopējais risks un slīdnis

Riska slīdnis sākas 01.11.2026. 00:35 Europe/Riga un lieto sešu stundu modeļa termiņus. Kartes krāsa un šūnas pamatojums izmanto vienu aprēķinu: neatkarīgs sasalušas augsnes stāvoklis dod ierobežojumu; sasalšana un daļējs atkusnis dod brīdinājumu. Sniega prognoze virs 2 cm dod ierobežojumu, plāna sega dod brīdinājumu. Mitruma riska slieksnis vēl nav noteikts. Prioritāte: ierobežojums, brīdinājums, nepietiek datu, ierobežojums nav konstatēts.

Vēsturiskajai sniega prognozei izvēlas saglabātu avotu, kas iegūts līdz termiņam, satur izvēlēto stundu, atbilst režģim un nav vecāks par konfigurēto robežu. Nav vēlākas prognozes pārnešanas pagātnē. Ja sniega prognozes trūkst, sasaluma ierobežojums paliek sarkans, brīdinājums oranžs, pārējās šūnas pelēkas. Novērotais sniegs ir sasaluma modeļa ievade, un tas netiek uzdots par trūkstošu sniega prognozi.

Termiskā vēsture ir pašreizējā V4 retrospektīvs pārrēķins, ne apliecinājums tam, ko rīks attiecīgajā dienā rādīja. Avota novērojumi var būt vēlāk laboti. Arhīvs glabā atskaites laiku, jaunākās ievades laiku, modeli, režģi, kategorijas, rādītājus un kontrolsummas. Modeli uzskata par novecojušu pēc 9 stundām; vēsturē šo vecumu vērtē pret izvēlēto termiņu.

## Pārbaudes un ierobežojumi

V4 kandidāts ir fiksēts pirms ieviešanas: `thaw_rate=3`, `frost_cap_degree_hours=436`, bez automātiskas koeficientu pārslēgšanas. Iepriekšējās validācijas apvienotā auksto profilu neatklāšanas makrometrika 2,526% iekļaujas lietotāja izvēlētajā 3% robežā. Sākotnējais atsevišķas stacijas +5 procentpunktu kritērija pārkāpums saglabājas. Šī pilnā tīkla karte nav jauna neatkarīga validācija vai faktiska sasaluma dziļuma mērījums.

Pārbaudīti stundas replay un kontrolpunkta rezultāti, V4 atkušana un robežas, kategorijas, sniega kušanas nemainītā loģika, visi sešu stundu arhīva režģi un rādītāju kontrolsummas, izvēlētā laika sniega izolācija, zināma ierobežojuma saglabāšana bez sniega prognozes, ātra slīdņa pārslēgšana, šūnas un kartes rezultātu sakritība. Testi: `test_frost_model.py`, `test_frost_snapshots.js`, `test_thermal_history.js`, `test_risk_parity.js`.

Meteoroloģisks novērtējums nav izkliedes atļauja. Pirms izkliedes pārbauda faktiskos lauka apstākļus; uz sasalušas vai ar sniegu klātas augsnes izkliedēt nedrīkst.

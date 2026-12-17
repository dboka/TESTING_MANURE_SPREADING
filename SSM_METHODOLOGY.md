# Copernicus SSM · 2016–2025

Avots: [CLMS Surface Soil Moisture Europe 1 km daily v1](https://land.copernicus.eu/en/products/soil-moisture/daily-surface-soil-moisture-v1.0), datu kopas identifikators `ssm_europe_1km_daily_v1`. Sentinel-1 virsmas relatīvais piesātinājums procentos. Produkts aptver augsnes virsējos centimetrus; tas atšķiras no H28 ASCAT novērojumiem, SWI010 un IFS volumetriskā mitruma. Klimatoloģiju piemēro tikai šim SSM produktam.

## Datu glabāšana

Latvijas KIRI 64 579 šūnu centros ņem tuvākā sākotnējā SSM pikseļa vērtību, nemainot produkta fizisko izšķirtspēju. No Eiropas COG lasa tikai Latviju aptverošos datu blokus ar HTTP Range pieprasījumiem. Pilnas Eiropas datnes netiek arhivētas.

Lokālajā ārējā arhīvā ir viena `daily/YYYY/YYYY-MM-DD.bin.gz` datne dienā: `uint8` vērtības nemainīgā šūnu secībā, 0,5 procentpunktu solis. Blakus JSON ir avota produkta UUID, nosaukums, publikācijas laiks, platforma, versija, derīgo vērtību skaits un SHA-256. `grid.json` saglabā ID secību un koordinātu kontrolsummu. Nepabeigtu lejupielādi var atsākt; samainīts režģis vai bojāta datne aptur apstrādi.

0–200 ir derīgas vērtības (×0,5 %), nulle ir derīgs sauss novērojums. Kodi 241, 242, 251, 252, 253 un 255 arhīvā tiek saglabāti, bet statistikā un faktiskajā līknē netiek izmantoti. Trūkstošas dienas netiek aizpildītas ar iepriekšējo vērtību.

Publiskajā `data/ssm/` glabājas tikai statiskajai kartei vajadzīgie faili: nemainīga klimatoloģija pa pašvaldībām, faktiskie novērojumi pa mēnešiem un pašvaldībām, kompakts pēdējo novērojumu režģis un indekss. Gzip un veseli skaitļi samazina datu izmēru. Failu nosaukumos ir satura kontrolsummas; indeksu nomaina pēc visu jauno failu sagatavošanas. Pārlūks ielādē tikai izvēlētās pašvaldības klimatoloģiju un vēsturi. Ikdienas atjauninājums papildina tikai skartos mēnešus, nepārrēķinot atsauci.

## Klimatoloģijas aprēķins

Fiksēts periods **2016-01-01–2025-12-31**, desmit gadi. Pirms aprēķina pārbauda, ka ir iegūtas visas attiecīgajā periodā Copernicus katalogā pieejamās dienas. Avota katalogā trūkstoša diena nav mākslīgi izveidots novērojums.

Katrai kalendāra dienai un šūnai apvieno faktiskos novērojumus **±15 kalendāra dienu logā** no visiem atsauces gadiem. Logu cikliski turpina pāri 31. decembrim. Aprēķina P10, P25, P50, P75 un P90, derīgo novērojumu skaitu un pārstāvēto gadu skaitu. Tās ir novērojumu sadalījuma procentiles; gadi ar biežākiem novērojumiem dod vairāk paraugu. Percentiles aprēķina ar NumPy lineāro metodi, eksportā noapaļojot līdz produkta sākotnējam 0,5 procentpunktu solim.

Joslas rāda tikai tad, ja logā ir vismaz **20 novērojumi no vismaz 5 atšķirīgiem gadiem**. Citādi grafikā ir pārtraukums un norāde par nepietiekamu atsauci. Izmanto 366 dienu kalendāru ar 29. februāri; 1. marts visos gados atbilst vienai pozīcijai.

Klimatoloģijas binārā secība ir šūna → 366 dienas → 9 baiti: piecas `uint8` procentiles, `uint16 little-endian` novērojumu skaits, `uint8` gadu skaits un rezervēts baits. Neatbilstoša statistika ir 255 procentiļu laukos. Faktisko mēneša novērojumu secība ir šūna → datumi; mērogs un maskas ir tādi paši kā avotā.

## Karte un grafiks

**Kāpēc? → Mitrums → Copernicus SSM** rāda tikai vienas izvēlētas dienas faktisko novērojumu pārklājumu. Noklusējums ir jaunākais produkts ar vismaz vienu derīgu Latvijas mērījumu. Izvēlne piedāvā visus saglabātos dienu produktus **no 2026-12-03**, norādot platformu un derīgo šūnu skaitu. Arī tukši produkti ir pieejami un marķēti ar nulli novērojumu. Šūnas netiek aizpildītas ar citu dienu vērtībām. Produktu saraksts tiek papildināts automātiski un saglabā iepriekšējās dienas arī gadu mijā. **SSM dienas produkts var saturēt konkrētās dienas pārlidojumu daļas, bet nenorāda precīzu individuālā pārlidojuma laiku.**

Klikšķis uz grida atver gaišo P10–P90 joslu, tumšāko P25–P75 joslu, raustītu mediānu un izvēlētā gada pieejamos faktiskos novērojumus. Vertikāla līnija atzīmē izvēlēto dienu; lielais punkts ir tieši izvēlētā produkta šūnas vērtība. Punkti ir reāli mērījumi; savienojoša līnija ir vizuāls palīglīdzeklis tikai starp novērojumiem ne vairāk kā 12 dienu attālumā. Norāda izvēlētās vērtības novirzi no tās dienas sezonālās mediānas procentpunktos un atsauces paraugu skaitu. Ja šūnai izvēlētajā novērojumā datu nav, parāda to un attiecīgās dienas mediānu bez izdomātas anomālijas. SSM klimatoloģija nav 30 gadu klimatiskā norma un nav izmantota izkliedes riska lēmumā.

`overpasses/YYYY-MM-DD_<hash>.bin.gz` glabā vienas avota dienas nemainīgā KIRI secībā sakārtotās `uint8` vērtības un sākotnējos masku kodus. Indeksa `overpasses` ierakstos ir datums, avota UUID un nosaukums, platforma, versija, derīgo šūnu skaits un atspiesto baitu SHA-256. Šis pārklājums nav vairāku datumu jaunāko vērtību salikums.

Esošie agrākie operatīvie momentuzņēmumi satur H28. Izvēloties tādu momentuzņēmumu, saskarne pārslēdzas uz H28 un neparāda šodienas SSM vērtības kā vēsturisku novērojumu.

## Atjaunošana

`python scripts/ssm_archive.py all --archive <ārēja-mape> --env-file <lokāls-env>` iegūst pilno atsauci un aktuālo gadu, aprēķina statistiku un eksportē kartes datus. Atsevišķi pieejamas `harvest`, `build`, `publish` un `update` komandas. Piekļuves datus nekad neglabā publiskajā arhīvā.

`python scripts/update_ssm.py` operatīvajā GitHub darbplūsmā ar `CDSE_USER` un `CDSE_PASSWORD` noslēpumiem pārbauda nesenās dienas un jaunas produktu redakcijas, papildina mēnešu rindas un atjauno pēdējos novērojumus. Atsauce paliek 2016–2025. Ja iegūšana neizdodas, saglabā iepriekšējo publicēto indeksu un karte rāda novecošanās brīdinājumu.

`python scripts/package_ssm.py --archive <ārēja-mape> --output <rezerves-kopija.zip>` sagatavo pārbaudītu atsauces rezerves kopiju ar SHA-256, iekļaujot sākotnējos Latvijas dienu paraugus, avotu JSON, režģa ID un aprēķināto klimatoloģiju. Tas ļauj atjaunot atsauci arī bez atkārtotas pilnās Copernicus lejupielādes.

Pārbaudes: `python scripts/test_ssm.py`, publisko failu audits, Pages būvējums un pārlūka pārbaude.

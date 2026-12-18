# Bitcoin hinnamuutus eurodes ja dollarites

Python iseseisev töö: andmeanalüüs kahe avaliku API põhjal. (Selle faili lõi `crypto.py` automaatselt pärast andmete pärimist.)

## Teema ja uurimisküsimused

1. Kuidas erineb Bitcoin hinnamuutus eurodes ja dollarites?
2. Kas see erinevus seletub EUR/USD kursi muutusega?
3. Kui hästi ühtib krüptohindadest tuletatud EUR/USD kurss Euroopa Keskpanga kursiga?

## Kasutatud API-d (tasuta, võtmeta)

| API | Mida võetakse |
|---|---|
| [CoinGecko](https://www.coingecko.com/en/api) (see jooks: CoinGecko) | Bitcoin päevane hind EUR ja USD vääringus |
| [Frankfurter](https://frankfurter.dev/) | EKP EUR/USD päevane viitekurss |

Kui CoinGecko ei vasta, kasutab programm varuallikana [CryptoCompare](https://min-api.cryptocompare.com/) API-t.

## Andmete kombineerimine

- Hinnad (EUR, USD) ja EUR/USD kurss tehakse kuupäevaga indekseeritud tabeliks (`pandas`) ja ühendatakse **kuupäeva** alusel (inner join). Frankfurteril puuduvad nädalavahetused, seega jäävad alles päevad, mille kohta on olemas kõik kolm väärtust; muutused arvutatakse järjestikuste andmepunktide vahel.
- Pooleli olev tänane päev eemaldatakse; puuduvad ja vigased (<= 0) väärtused visatakse välja.
- Kombineeritud andmestik on failis `data.csv` (64 rida, 2026-09-21 .. 2026-12-17).

## Käivitamine

```
pip install -r requirements.txt
python crypto.py              # viimased 90 päeva
python crypto.py --days 60    # valitud periood (2..90 päeva)
python crypto.py --coin ethereum
```

## Analüüsi operatsioonid

1. Protsentuaalne kogumuutus (EUR, USD, EUR/USD) ja kontroll, kas (1+USD) = (1+EUR)·(1+kurss).
2. Päevamuutuste standardhälve, suurim kasv/langus, erineva suunaga päevad.
3. Pearsoni korrelatsioon EUR- ja USD-muutuste vahel.
4. Lineaarne regressioon: hinnamuutuste vahe (USD − EUR) vs EUR/USD muutus (**kasutab korraga mõlema API andmeid**).
5. Hindadest tuletatud kurss (USD hind / EUR hind) võrdluses EKP kursiga.

## Diagrammid

- `diagram1.png` - hind EUR ja USD vääringus ning EUR/USD kurss, indekseeritud (periood algus = 100).
- `diagram2.png` - hajuvusdiagramm: EUR/USD päevamuutus vs hinnamuutuste vahe, regressioonijoonega.

## Tulemused

```
Periood: 2026-09-21 .. 2026-12-17 (64 andmepunkti)

1) Kogumuutus perioodis
   Bitcoin eurodes:   -41.69 %
   Bitcoin dollarites: -45.79 %
   EUR/USD kurss:     -6.78 %
   Vahe (USD - EUR):  -4.10 protsendipunkti
   Kursimuutusest arvutatud USD muutus: -45.65 % (peaks tegelikuga ligikaudu ühtima)

2) Päevamuutuste volatiilsus ja äärmused
   Standardhälve EUR: 3.087 %, USD: 3.149 %
   EUR: suurim kasv +6.83 % (2026-09-22), suurim langus -12.33 % (2026-12-07)
   USD: suurim kasv +6.69 % (2026-09-22), suurim langus -12.26 % (2026-12-07)
   Päevi, mil hind liikus EUR ja USD vääringus erinevas suunas: 4 / 63

3) Seosed päevamuutuste vahel
   Bitcoin EUR vs USD muutus: Pearsoni r = 0.994 (p = 3.97e-61)
   Vahe (USD - EUR) vs EUR/USD muutus: r = 0.100, p = 0.436, regressiooni tõus = 0.10 (teoreetiliselt ~1)
   Selgitusvõime R² = 0.010: 1.0 % hinnamuutuste vahest seletub kursimuutusega

4) CoinGecko hindadest tuletatud EUR/USD vs EKP kurss
   Keskmine absoluutne hälve: 0.225 %, suurim: 0.679 %
   (hälve tekib, sest hinnad ja EKP kurss on fikseeritud erinevatel kellaaegadel)

5) Kolm päeva suurima EUR/USD vahega hinnamuutuses
   2026-12-11: vahe -1.11 pp, EUR/USD muutus -0.32 %
   2026-12-17: vahe -0.82 pp, EUR/USD muutus +0.07 %
   2026-11-09: vahe -0.71 pp, EUR/USD muutus +0.25 %
```

## Järeldused

1. Vaadeldud perioodil (2026-09-21 .. 2026-12-17) langes Bitcoin eurodes -41.69 % ja dollarites langes -45.79 %. Erinevus on 4.10 protsendipunkti, EUR/USD kurss muutus samal ajal -6.78 %. Seega oli Bitcoin tulemus eurodes parem.
2. Hinnamuutuste erinevus (USD − EUR) seletub EUR/USD kursimuutusega vaid väikeses osas (R² = 0.01, regressiooni tõus 0.10, teoreetiline väärtus on 1). Erinevus tuleb seega ainult osaliselt valuutakursist; osa erinevusest tekib ka hindade ja kursi erinevatest fikseerimisaegadest.
3. Päevamuutuste korrelatsioon EUR ja USD vahel on r = 0.99. Hind liikus EUR ja USD vääringus eri suunas 4 päeval 63-st, seega võib euro- ja dollariinvestori päevatulemus erineda ka siis, kui Bitcoin ise "ei muutunud". Päevamuutuste standardhälve oli eurodes 3.09 % ja dollarites 3.15 %.
4. Hindadest tuletatud EUR/USD kurss erines EKP kursist keskmiselt 0.22 % (suurim hälve 0.68 %), seega krüptohinnad järgivad valuutaturgu väga täpselt.

Uus teadmine: ainult ühe allika (krüptohinnad) põhjal ei saaks öelda, kui suur osa hinnamuutuste erinevusest tuleb valuutakursist; selleks on vaja sõltumatut EKP kurssi.

## Piirangud

- Statistiline seos ei tähenda automaatselt põhjuslikku seost. Siin on seos osaliselt matemaatiline samasus (USD hind = EUR hind · kurss), seega kõrge R² on oodatav.
- Krüptohinnad ja EKP kurss on fikseeritud erinevatel kellaaegadel (EKP umbes kell 16:00 CET), mistõttu tekib väike hälve.
- Nädalavahetused on andmestikust välja jäetud, sest EKP kurssi ei avaldata.
- CoinGecko tasuta API-l on päringupiirang ja piiratud ajalugu; programm kasutab kuni 90 päeva.
- Lühike periood: tulemused sõltuvad valitud ajavahemikust.

## Saladused

API võtmeid ei kasutata ega salvestata.

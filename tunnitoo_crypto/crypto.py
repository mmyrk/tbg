"""Bitcoini hinnamuutus eurodes ja dollarites.

Andmeallikad (avalikud, ilma API võtmeta):
  1. CoinGecko  - Bitcoini päevane hind EUR ja USD vääringus
  2. Frankfurter - Euroopa Keskpanga EUR/USD päevane viitekurss

Uurimisküsimus: kuidas erineb Bitcoini hinnamuutus eurodes ja dollarites ning
kas see erinevus seletub EUR/USD kursi muutusega?

Kasutamine:
    python crypto.py              # viimased 90 päeva
    python crypto.py --days 60    # valitud periood (2..90 päeva)
    python crypto.py --coin ethereum
"""
import argparse
import atexit
import os
import sys
import time
import traceback
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # diagrammid salvestatakse faili, akent ei avata
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from scipy import stats

COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/{coin}/market_chart"
FRANKFURTER_URL = "https://api.frankfurter.dev/v1/{start}..{end}"
CRYPTOCOMPARE_URL = "https://min-api.cryptocompare.com/data/v2/histoday"  # varuallikas
SYMBOLS = {"bitcoin": "BTC", "ethereum": "ETH", "litecoin": "LTC", "ripple": "XRP", "dogecoin": "DOGE"}
HEADERS = {"User-Agent": "python-iseseisev-too/1.0", "Accept": "application/json"}
OUT_DIR = Path(__file__).resolve().parent  # väljundfailid salvestatakse crypto.py kausta


class ApiError(Exception):
    """Viga API-päringus (võrk, HTTP-staatus või vigane vastus)."""


# ---------------------------------------------------------------- 1. Andmete pärimine
def get_json(url, params=None, retries=2):
    """Teeb GET-päringu, kontrollib õnnestumist ja tagastab JSON-i."""
    for attempt in range(retries + 1):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if response.status_code == 429 and attempt < retries:
                print("Päringupiirang (HTTP 429), ootan 30 sekundit ...", flush=True)
                time.sleep(30)
                continue
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as err:
            raise ApiError(f"Päring ebaõnnestus ({url}): {err}") from err
        except ValueError as err:
            raise ApiError(f"Vastus ei ole korrektne JSON ({url})") from err


def _clean_prices(df):
    """Ühtlustab hinnatabeli: kuupäev, arvud, ilma pooleli oleva päevata ja duplikaatideta."""
    df["date"] = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.tz_localize(None).dt.normalize()
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    today = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    df = df[df["date"] < today].drop_duplicates("date", keep="first")
    return df.set_index("date")["price"]


def fetch_coingecko(coin, currency, days):
    """CoinGecko päevased hinnad valitud vääringus -> Series (indeks = kuupäev)."""
    data = get_json(
        COINGECKO_URL.format(coin=coin),
        {"vs_currency": currency, "days": days, "interval": "daily"},
    )
    if not isinstance(data, dict) or not data.get("prices"):
        raise ApiError(f"CoinGecko vastuses puuduvad hinnad ({currency}): {str(data)[:200]}")
    return _clean_prices(pd.DataFrame(data["prices"], columns=["ts", "price"]))


def fetch_cryptocompare(symbol, currency, days):
    """Varuallikas: CryptoCompare päeva sulgemishinnad -> Series (indeks = kuupäev)."""
    data = get_json(CRYPTOCOMPARE_URL, {"fsym": symbol, "tsym": currency.upper(), "limit": days})
    rows = (data.get("Data") or {}).get("Data") if isinstance(data, dict) else None
    if not rows:
        raise ApiError(f"CryptoCompare vastuses puuduvad hinnad ({currency}): {str(data)[:200]}")
    df = pd.DataFrame({"ts": [r["time"] * 1000 for r in rows], "price": [r["close"] for r in rows]})
    return _clean_prices(df)


def fetch_prices(coin, days):
    """Tagastab (hind EUR, hind USD). Proovib CoinGecko't, vajadusel varuallikat."""
    try:
        eur = fetch_coingecko(coin, "eur", days)
        time.sleep(2)  # CoinGecko tasuta API päringupiirangu tõttu
        usd = fetch_coingecko(coin, "usd", days)
        return eur, usd, "CoinGecko"
    except ApiError as err:
        symbol = SYMBOLS.get(coin)
        if not symbol:
            raise
        print(f"HOIATUS: CoinGecko ei vastanud ({str(err)[:150]}).\nProovin varuallikat CryptoCompare ...", flush=True)
        return fetch_cryptocompare(symbol, "eur", days), fetch_cryptocompare(symbol, "usd", days), "CryptoCompare"


def fetch_eurusd(start, end):
    """Frankfurteri (EKP) EUR/USD kurss -> Series (indeks = kuupäev). Ainult tööpäevad."""
    data = get_json(
        FRANKFURTER_URL.format(start=start.date(), end=end.date()),
        {"base": "EUR", "symbols": "USD"},
    )
    rates = data.get("rates") if isinstance(data, dict) else None
    if not rates:
        raise ApiError(f"Frankfurteri vastuses puuduvad kursid: {str(data)[:200]}")
    series = pd.Series({pd.Timestamp(d): v.get("USD") for d, v in rates.items()}, dtype="float64")
    return series.sort_index()


# ---------------------------------------------------------------- 2. Andmete töötlemine
def build_dataset(coin, days):
    eur, usd, source = fetch_prices(coin, days)
    print(f"Hinnaandmed: {source} ({len(eur)} EUR ja {len(usd)} USD päeva). Pärin EKP kursi (Frankfurter) ...", flush=True)
    fx = fetch_eurusd(min(eur.index.min(), usd.index.min()), max(eur.index.max(), usd.index.max()))

    # Ühendamine ühise tunnuse (kuupäev) alusel. Inner join jätab alles ainult päevad,
    # mille kohta on olemas kõik kolm väärtust (Frankfurteril puuduvad nädalavahetused).
    df = pd.concat([eur.rename("btc_eur"), usd.rename("btc_usd"), fx.rename("eurusd")], axis=1, join="inner")

    before = len(df)
    df = df.replace([np.inf, -np.inf], np.nan).dropna()
    df = df[(df > 0).all(axis=1)]  # vigased (nullid/negatiivsed) väärtused välja
    if before - len(df):
        print(f"Eemaldati {before - len(df)} puuduva või vigase väärtusega rida.")
    if len(df) < 10:
        raise ApiError("Liiga vähe ühiseid andmepunkte analüüsiks (alla 10).")

    df.index.name = "kuupaev"
    df.attrs["source"] = source
    # Muutused protsentides eelmise andmepunkti suhtes
    df["muutus_eur_pct"] = df["btc_eur"].pct_change() * 100
    df["muutus_usd_pct"] = df["btc_usd"].pct_change() * 100
    df["muutus_eurusd_pct"] = df["eurusd"].pct_change() * 100
    # Dollari- ja eurohinna muutuse vahe (protsendipunktides)
    df["vahe_usd_miinus_eur"] = df["muutus_usd_pct"] - df["muutus_eur_pct"]
    # Hinnast tuletatud kurss vs. EKP kurss
    df["tuletatud_kurss"] = df["btc_usd"] / df["btc_eur"]
    df["kursi_hälve_pct"] = (df["tuletatud_kurss"] / df["eurusd"] - 1) * 100
    return df


# ---------------------------------------------------------------- 3. Analüüs
def analyse(df, coin):
    name = coin.capitalize()
    r = df.dropna(subset=["muutus_eur_pct"])  # esimesel real puudub muutus
    out = []
    m = {}

    # (1) Protsentuaalne kogumuutus perioodis (kasutab kõiki kolme tunnust)
    ch_eur = (df["btc_eur"].iloc[-1] / df["btc_eur"].iloc[0] - 1) * 100
    ch_usd = (df["btc_usd"].iloc[-1] / df["btc_usd"].iloc[0] - 1) * 100
    ch_fx = (df["eurusd"].iloc[-1] / df["eurusd"].iloc[0] - 1) * 100
    m.update(name=name, ch_eur=ch_eur, ch_usd=ch_usd, ch_fx=ch_fx, n=len(df),
             start=df.index[0].date(), end=df.index[-1].date(), source=df.attrs.get("source", "CoinGecko"))
    out.append(f"Periood: {df.index[0].date()} .. {df.index[-1].date()} ({len(df)} andmepunkti)")
    out.append("")
    out.append("1) Kogumuutus perioodis")
    out.append(f"   {name} eurodes:   {ch_eur:+.2f} %")
    out.append(f"   {name} dollarites: {ch_usd:+.2f} %")
    out.append(f"   EUR/USD kurss:     {ch_fx:+.2f} %")
    out.append(f"   Vahe (USD - EUR):  {ch_usd - ch_eur:+.2f} protsendipunkti")
    # Kontroll: (1+usd) = (1+eur)*(1+kurss)
    expected = ((1 + ch_eur / 100) * (1 + ch_fx / 100) - 1) * 100
    out.append(f"   Kursimuutusest arvutatud USD muutus: {expected:+.2f} % (peaks tegelikuga ligikaudu ühtima)")

    # (2) Volatiilsus (standardhälve) ja äärmused
    out.append("")
    out.append("2) Päevamuutuste volatiilsus ja äärmused")
    out.append(f"   Standardhälve EUR: {r['muutus_eur_pct'].std():.3f} %, USD: {r['muutus_usd_pct'].std():.3f} %")
    for label, col in (("EUR", "muutus_eur_pct"), ("USD", "muutus_usd_pct")):
        out.append(
            f"   {label}: suurim kasv {r[col].max():+.2f} % ({r[col].idxmax().date()}), "
            f"suurim langus {r[col].min():+.2f} % ({r[col].idxmin().date()})"
        )
    diff_sign = (np.sign(r["muutus_eur_pct"]) != np.sign(r["muutus_usd_pct"])).sum()
    out.append(f"   Päevi, mil hind liikus EUR ja USD vääringus erinevas suunas: {diff_sign} / {len(r)}")
    m.update(std_eur=r["muutus_eur_pct"].std(), std_usd=r["muutus_usd_pct"].std(), diff_sign=int(diff_sign), n_r=len(r))

    # (3) Korrelatsioonid - ühendatud andmed
    pe = stats.pearsonr(r["muutus_eur_pct"], r["muutus_usd_pct"])
    m["r_pearson"] = pe[0]
    out.append("")
    out.append("3) Seosed päevamuutuste vahel")
    out.append(f"   {name} EUR vs USD muutus: Pearsoni r = {pe[0]:.3f} (p = {pe[1]:.3g})")

    # (4) Kas hinnamuutuste vahe seletub EUR/USD kursi muutusega? (mõlema API andmed koos)
    slope, intercept, rv, pv, _ = stats.linregress(r["muutus_eurusd_pct"], r["vahe_usd_miinus_eur"])
    out.append(f"   Vahe (USD - EUR) vs EUR/USD muutus: r = {rv:.3f}, p = {pv:.3g}, "
               f"regressiooni tõus = {slope:.2f} (teoreetiliselt ~1)")
    m.update(slope=slope, r2=rv ** 2)
    out.append(f"   Selgitusvõime R² = {rv ** 2:.3f}: {rv ** 2 * 100:.1f} % hinnamuutuste vahest seletub kursimuutusega")

    # (5) Tuletatud kurss vs EKP kurss
    out.append("")
    out.append("4) CoinGecko hindadest tuletatud EUR/USD vs EKP kurss")
    out.append(f"   Keskmine absoluutne hälve: {df['kursi_hälve_pct'].abs().mean():.3f} %, "
               f"suurim: {df['kursi_hälve_pct'].abs().max():.3f} %")
    m.update(dev_mean=df["kursi_hälve_pct"].abs().mean(), dev_max=df["kursi_hälve_pct"].abs().max())
    out.append("   (hälve tekib, sest hinnad ja EKP kurss on fikseeritud erinevatel kellaaegadel)")

    # (6) Järjestamine: päevad, kus vahe oli suurim
    top = r["vahe_usd_miinus_eur"].abs().nlargest(3)
    out.append("")
    out.append("5) Kolm päeva suurima EUR/USD vahega hinnamuutuses")
    for d, v in top.items():
        out.append(f"   {d.date()}: vahe {r.loc[d, 'vahe_usd_miinus_eur']:+.2f} pp, "
                   f"EUR/USD muutus {r.loc[d, 'muutus_eurusd_pct']:+.2f} %")
    return "\n".join(out), (slope, intercept, rv), m


# ---------------------------------------------------------------- 4. Diagrammid
def plot_index(df, coin, path=OUT_DIR / "diagram1.png"):
    """Joondiagramm: hind indekseeritud (algus = 100) eurodes ja dollarites."""
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(df.index, df["btc_eur"] / df["btc_eur"].iloc[0] * 100, label=f"{coin.capitalize()} (EUR)", lw=2)
    ax.plot(df.index, df["btc_usd"] / df["btc_usd"].iloc[0] * 100, label=f"{coin.capitalize()} (USD)", lw=2)
    ax.plot(df.index, df["eurusd"] / df["eurusd"].iloc[0] * 100, label="EUR/USD kurss", ls="--", color="gray")
    ax.axhline(100, color="black", lw=0.5)
    ax.set_title(f"{coin.capitalize()} hinnaindeks eurodes ja dollarites (periood = 100)")
    ax.set_xlabel("Kuupäev")
    ax.set_ylabel("Indeks")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_scatter(df, fit, path=OUT_DIR / "diagram2.png"):
    """Hajuvusdiagramm: EUR/USD muutus vs hinnamuutuste vahe."""
    r = df.dropna(subset=["muutus_eurusd_pct"])
    slope, intercept, rv = fit
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.scatter(r["muutus_eurusd_pct"], r["vahe_usd_miinus_eur"], alpha=0.6)
    xs = np.linspace(r["muutus_eurusd_pct"].min(), r["muutus_eurusd_pct"].max(), 50)
    ax.plot(xs, slope * xs + intercept, color="red", label=f"Regressioonijoon (tõus {slope:.2f}, r = {rv:.2f})")
    ax.plot(xs, xs, color="gray", ls="--", label="Teoreetiline seos (y = x)")
    ax.set_title("EUR/USD kursimuutus ja hinnamuutuste vahe (USD - EUR)")
    ax.set_xlabel("EUR/USD päevamuutus (%)")
    ax.set_ylabel("USD ja EUR hinnamuutuse vahe (pp)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- 5. README ja requirements
REQUIREMENTS = "requests\npandas\nnumpy\nmatplotlib\nscipy\n"


def write_readme(m, report, path):
    """Koostab README.md päris tulemuste põhjal (järeldused arvutatakse numbritest)."""
    name = m["name"]
    kasv = lambda x: "kasvas" if x >= 0 else "langes"
    diff = m["ch_usd"] - m["ch_eur"]
    if m["r2"] >= 0.8:
        seletus = "suures osas"
    elif m["r2"] >= 0.4:
        seletus = "osaliselt"
    else:
        seletus = "vaid väikeses osas"
    siht = "dollarites" if diff > 0 else "eurodes"
    tekst = f"""# {name} hinnamuutus eurodes ja dollarites

Python iseseisev töö: andmeanalüüs kahe avaliku API põhjal. (Selle faili lõi `crypto.py` automaatselt pärast andmete pärimist.)

## Teema ja uurimisküsimused

1. Kuidas erineb {name} hinnamuutus eurodes ja dollarites?
2. Kas see erinevus seletub EUR/USD kursi muutusega?
3. Kui hästi ühtib krüptohindadest tuletatud EUR/USD kurss Euroopa Keskpanga kursiga?

## Kasutatud API-d (tasuta, võtmeta)

| API | Mida võetakse |
|---|---|
| [CoinGecko](https://www.coingecko.com/en/api) (see jooks: {m["source"]}) | {name} päevane hind EUR ja USD vääringus |
| [Frankfurter](https://frankfurter.dev/) | EKP EUR/USD päevane viitekurss |

Kui CoinGecko ei vasta, kasutab programm varuallikana [CryptoCompare](https://min-api.cryptocompare.com/) API-t.

## Andmete kombineerimine

- Hinnad (EUR, USD) ja EUR/USD kurss tehakse kuupäevaga indekseeritud tabeliks (`pandas`) ja ühendatakse **kuupäeva** alusel (inner join). Frankfurteril puuduvad nädalavahetused, seega jäävad alles päevad, mille kohta on olemas kõik kolm väärtust; muutused arvutatakse järjestikuste andmepunktide vahel.
- Pooleli olev tänane päev eemaldatakse; puuduvad ja vigased (<= 0) väärtused visatakse välja.
- Kombineeritud andmestik on failis `data.csv` ({m["n"]} rida, {m["start"]} .. {m["end"]}).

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
{report}
```

## Järeldused

1. Vaadeldud perioodil ({m["start"]} .. {m["end"]}) {kasv(m["ch_eur"])} {name} eurodes {m["ch_eur"]:+.2f} % ja dollarites {kasv(m["ch_usd"])} {m["ch_usd"]:+.2f} %. Erinevus on {abs(diff):.2f} protsendipunkti, EUR/USD kurss muutus samal ajal {m["ch_fx"]:+.2f} %. Seega oli {name} tulemus {siht} parem.
2. Hinnamuutuste erinevus (USD − EUR) seletub EUR/USD kursimuutusega {seletus} (R² = {m["r2"]:.2f}, regressiooni tõus {m["slope"]:.2f}, teoreetiline väärtus on 1). Erinevus tuleb seega {"peamiselt valuutast, mitte krüptovaluuta enda käitumisest" if m["r2"] >= 0.8 else "ainult osaliselt valuutakursist; osa erinevusest tekib ka hindade ja kursi erinevatest fikseerimisaegadest"}.
3. Päevamuutuste korrelatsioon EUR ja USD vahel on r = {m["r_pearson"]:.2f}. Hind liikus EUR ja USD vääringus eri suunas {m["diff_sign"]} päeval {m["n_r"]}-st, seega võib euro- ja dollariinvestori päevatulemus erineda ka siis, kui {name} ise "ei muutunud". Päevamuutuste standardhälve oli eurodes {m["std_eur"]:.2f} % ja dollarites {m["std_usd"]:.2f} %.
4. Hindadest tuletatud EUR/USD kurss erines EKP kursist keskmiselt {m["dev_mean"]:.2f} % (suurim hälve {m["dev_max"]:.2f} %), seega krüptohinnad {"järgivad valuutaturgu väga täpselt" if m["dev_mean"] < 0.3 else "erinevad EKP kursist märgatavalt"}.

Uus teadmine: ainult ühe allika (krüptohinnad) põhjal ei saaks öelda, kui suur osa hinnamuutuste erinevusest tuleb valuutakursist; selleks on vaja sõltumatut EKP kurssi.

## Piirangud

- Statistiline seos ei tähenda automaatselt põhjuslikku seost. Siin on seos osaliselt matemaatiline samasus (USD hind = EUR hind · kurss), seega kõrge R² on oodatav.
- Krüptohinnad ja EKP kurss on fikseeritud erinevatel kellaaegadel (EKP umbes kell 16:00 CET), mistõttu tekib väike hälve.
- Nädalavahetused on andmestikust välja jäetud, sest EKP kurssi ei avaldata.
- CoinGecko tasuta API-l on päringupiirang ja piiratud ajalugu; programm kasutab kuni 90 päeva.
- Lühike periood: tulemused sõltuvad valitud ajavahemikust.

## Saladused

API võtmeid ei kasutata ega salvestata.
"""
    path.write_text(tekst, encoding="utf-8")


# ---------------------------------------------------------------- Peaprogramm
def main():
    parser = argparse.ArgumentParser(description="Krüptovaluuta hinnamuutus EUR ja USD vääringus")
    parser.add_argument("--days", type=int, default=90, help="mitu päeva tagasi (2..90), vaikimisi 90")
    parser.add_argument("--coin", default="bitcoin", help="CoinGecko mündi id, vaikimisi bitcoin")
    args = parser.parse_args()
    if not 2 <= args.days <= 90:
        sys.exit("--days peab olema vahemikus 2..90")

    print(f"Pärin andmeid: {args.coin}, viimased {args.days} päeva ...", flush=True)
    try:
        df = build_dataset(args.coin, args.days)
    except ApiError as err:
        sys.exit(f"VIGA: {err}\nKontrolli internetiühendust ja proovi mõne minuti pärast uuesti.")

    df.to_csv(OUT_DIR / "data.csv", float_format="%.6f")
    print(f"Kombineeritud andmestik salvestatud: {OUT_DIR / 'data.csv'} ({len(df)} rida)\n", flush=True)

    report, fit, metrics = analyse(df, args.coin)
    print(report)
    (OUT_DIR / "tulemused.txt").write_text(report + "\n", encoding="utf-8")

    plot_index(df, args.coin)
    plot_scatter(df, fit)
    write_readme(metrics, report, OUT_DIR / "README.md")
    (OUT_DIR / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    print(f"\nValmis. Failid kaustas {OUT_DIR}: data.csv, diagram1.png, diagram2.png,\ntulemused.txt, README.md, requirements.txt", flush=True)


def _wait_before_close():
    """Windowsis hoiab akna lahti, et väljundit jõuaks lugeda (nt topeltklõpsu või ▶ nupu korral)."""
    if os.name == "nt" and sys.stdin and sys.stdin.isatty() and not os.environ.get("CI"):
        try:
            input("\nVajuta Enter, et akent sulgeda ...")
        except EOFError:
            pass


if __name__ == "__main__":
    atexit.register(_wait_before_close)
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit("Programm lõpetas ootamatu veaga (vt ülal).")
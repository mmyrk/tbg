
import requests
import pandas as pd
import matplotlib.pyplot as plt

# 1. Get Bitcoin price in USD from CoinGecko
crypto_url = "https://api.coingecko.com/api/v3/coins/bitcoin/market_chart"

params = {
    "vs_currency": "usd",
    "days": "30",
    "interval": "daily"
}

response = requests.get(crypto_url, params=params, timeout=30)
response.raise_for_status()

prices = response.json()["prices"]

df = pd.DataFrame(prices, columns=["timestamp", "price_usd"])
df["date"] = pd.to_datetime(df["timestamp"], unit="ms")

# 2. Get EUR/USD exchange rate from Frankfurter
rate_url = "https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD"

rate_response = requests.get(rate_url, timeout=30)
rate_response.raise_for_status()

eur_usd = rate_response.json()["rates"]["USD"]

# 3. Calculate Bitcoin price in EUR
df["price_eur"] = df["price_usd"] / eur_usd

# 4. Calculate price changes
df["change_usd"] = df["price_usd"].pct_change() * 100
df["change_eur"] = df["price_eur"].pct_change() * 100

# 5. Save data
df.to_csv("bitcoin_analysis.csv", index=False)

# 6. Create price chart
plt.figure(figsize=(10, 5))
plt.plot(df["date"], df["price_usd"], label="USD")
plt.plot(df["date"], df["price_eur"], label="EUR")
plt.title("Bitcoin price in USD and EUR")
plt.xlabel("Date")
plt.ylabel("Bitcoin price")
plt.legend()
plt.tight_layout()
plt.savefig("bitcoin_prices.png")
plt.close()

# 7. Create price change chart
plt.figure(figsize=(10, 5))
plt.plot(df["date"], df["change_usd"], label="USD")
plt.plot(df["date"], df["change_eur"], label="EUR")
plt.title("Bitcoin daily price changes")
plt.xlabel("Date")
plt.ylabel("Change (%)")
plt.legend()
plt.tight_layout()
plt.savefig("bitcoin_changes.png")
plt.close()

print("Analysis completed successfully!")
print("EUR/USD exchange rate:", eur_usd)
print(df.tail())

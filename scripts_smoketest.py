import pandas as pd
from src.data_sources.treasury import fetch_daily_treasury_yield_curve

print('Fetching yield curve...')
df = fetch_daily_treasury_yield_curve()
print('rows:', len(df), 'cols:', list(df.columns)[:10], '...')
if not df.empty:
    print(df.tail(3))
    if 'bc_10year' in df.columns:
        ts = df[['date','bc_10year']].dropna().tail(5)
        print('US10Y tail:')
        print(ts)

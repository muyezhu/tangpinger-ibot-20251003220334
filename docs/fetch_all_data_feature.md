# Fetch All Historical Data Feature

## Overview

The `fetch_ohlcv` method has been enhanced to support fetching **all available historical data** within a specified time range, automatically handling pagination and rate limiting.

## Problem Solved

Previously, `fetch_ohlcv` would only fetch a limited number of rows (typically 100) based on the exchange's default limit. This made it difficult to retrieve complete historical data for backtesting or analysis over extended periods.

## Solution

### Enhanced `fetch_ohlcv` Method

The `fetch_ohlcv` method now accepts a new parameter:

```python
def fetch_ohlcv(self, symbol, timeframe='1d', since=None, limit=None, params=None, fetch_all=False):
    """
    Args:
        fetch_all (bool, optional): If True, fetches all available data from 'since' timestamp. 
                                   Defaults to False.
    """
```

### New `fetch_ohlcv_all` Method

A dedicated method for fetching all data with additional control:

```python
def fetch_ohlcv_all(self, symbol, timeframe='1d', since=None, until=None, params=None):
    """
    Fetches ALL historical OHLCV data within a time range with pagination and rate limiting.
    
    Args:
        until (int, optional): Timestamp in milliseconds for the latest candle. 
                              Defaults to current time.
    """
```

## Key Features

### 1. Automatic Pagination
- Automatically fetches data in batches
- Handles exchange-specific limits (e.g., 100 for OKX, 1000 for Binance)
- Continues fetching until all data is retrieved

### 2. Rate Limiting
- Respects exchange rate limits automatically
- Uses exchange's `rateLimit` property
- Implements exponential backoff for rate limit errors
- Prevents API bans from excessive requests

### 3. Error Handling
- Retries on network errors with exponential backoff
- Handles rate limit exceeded errors gracefully
- Stops on exchange errors (e.g., invalid symbol)
- Comprehensive logging for debugging

### 4. Data Integrity
- Removes duplicate timestamps
- Sorts data by timestamp
- Filters data to respect 'until' parameter
- Returns clean, consistent DataFrame

## Usage Examples

### Example 1: Fetch All Data for Backtesting

```python
from owl.data_fetcher.fetcher import DataFetcher
from datetime import datetime

# Initialize fetcher
fetcher = DataFetcher(api_key=API_KEY, secret_key=SECRET_KEY, exchange_id='okx')

# Fetch all daily data since 2023-01-01
since_timestamp = int(datetime(2023, 1, 1).timestamp() * 1000)
data = fetcher.fetch_ohlcv(
    symbol='BTC/USDT',
    timeframe='1d',
    since=since_timestamp,
    fetch_all=True  # Enable pagination
)

print(f"Fetched {len(data)} candles")
```

### Example 2: Fetch Data Within Specific Date Range

```python
# Fetch hourly data for a specific week
start = int(datetime(2023, 10, 1).timestamp() * 1000)
end = int(datetime(2023, 10, 8).timestamp() * 1000)

data = fetcher.fetch_ohlcv_all(
    symbol='ETH/USDT',
    timeframe='1h',
    since=start,
    until=end
)
```

### Example 3: Integration with Backtesting Engine

The backtesting engine now automatically uses `fetch_all=True`:

```python
# In backtesting_engine/engine.py
self.historical_data = self.data_fetcher.fetch_ohlcv(
    symbol=symbol,
    timeframe=timeframe,
    since=since_timestamp,
    fetch_all=True  # Automatically fetch all available data
)
```

## Exchange-Specific Limits

The implementation recognizes exchange-specific limits:

| Exchange | Candles per Request |
|----------|-------------------|
| Binance  | 1000             |
| OKX      | 100              |
| Bybit    | 200              |
| Others   | 100 (default)    |

## Rate Limiting Details

- **Normal requests**: Waits `exchange.rateLimit` milliseconds between requests
- **Rate limit exceeded**: Doubles wait time and retries
- **Network errors**: Waits up to 60 seconds with exponential backoff
- **Exchange errors**: No retry (indicates invalid request)

## Logging

Enable logging to monitor progress:

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

Sample log output:
```
2024-01-15 10:30:45 - root - INFO - Starting to fetch all OHLCV data for BTC/USDT from 1672531200000 to 1705315845000
2024-01-15 10:30:45 - root - INFO - Using fetch limit: 100 candles per request, rate limit: 0.1 seconds between requests
2024-01-15 10:30:46 - root - INFO - Successfully fetched 365 candles for BTC/USDT from 2023-01-01 00:00:00 to 2023-12-31 00:00:00
```

## Performance Considerations

1. **Time Required**: Fetching large datasets takes time due to rate limiting
   - Example: 1 year of hourly data (~8760 candles) with 100 candles/request = 88 requests
   - At 0.1s between requests = ~9 seconds minimum

2. **Memory Usage**: Large datasets consume memory
   - Consider fetching in chunks for very large date ranges
   - Process data incrementally if needed

3. **Network Stability**: Long-running fetches require stable connection
   - Built-in retry logic handles temporary failures
   - Consider implementing checkpoints for very large fetches

## Best Practices

1. **Use Appropriate Timeframes**: Higher timeframes (1d, 4h) require fewer requests than lower ones (1m, 5m)

2. **Set Reasonable Date Ranges**: Don't fetch more data than needed

3. **Monitor Rate Limits**: Watch logs for rate limit warnings

4. **Cache Results**: Save fetched data locally to avoid repeated API calls

5. **Test with Small Ranges First**: Verify your setup before fetching large datasets

## Troubleshooting

### "Rate limit exceeded" errors
- The implementation automatically handles these with increased wait times
- If persistent, check if your API tier has lower limits

### Missing data
- Some exchanges don't have data for all historical periods
- Check exchange documentation for data availability

### Slow performance
- This is expected due to rate limiting
- Consider using higher timeframes or narrower date ranges

### Memory errors
- Process data in chunks for very large datasets
- Consider saving intermediate results to disk
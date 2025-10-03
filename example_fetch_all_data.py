#!/usr/bin/env python3
"""
Example script demonstrating the enhanced fetch_ohlcv functionality with pagination and rate limiting.
"""

from owl.data_fetcher.fetcher import DataFetcher
from datetime import datetime, timedelta
import logging

# Configure logging to see the progress
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def main():
    print("=== OWL Data Fetcher - Fetch All Historical Data Example ===\n")
    
    # Initialize the data fetcher (without API keys for public data)
    print("1. Initializing DataFetcher for OKX exchange...")
    fetcher = DataFetcher(exchange_id='okx')
    
    # Define parameters
    symbol = 'BTC/USDT'
    timeframe = '1h'  # Hourly data to demonstrate pagination better
    
    # Set date range (e.g., last 7 days)
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=7)
    
    # Convert to millisecond timestamps
    since_timestamp = int(start_date.timestamp() * 1000)
    until_timestamp = int(end_date.timestamp() * 1000)
    
    print(f"\n2. Fetching data for {symbol} ({timeframe})")
    print(f"   From: {start_date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print(f"   To:   {end_date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print(f"   Expected candles: ~{7 * 24} (7 days * 24 hours)\n")
    
    # Example 1: Using fetch_ohlcv with fetch_all=False (default behavior - gets limited data)
    print("3. Example 1: Fetching with default behavior (limited data)...")
    limited_data = fetcher.fetch_ohlcv(
        symbol=symbol,
        timeframe=timeframe,
        since=since_timestamp,
        limit=10  # Explicitly limit to 10 for demonstration
    )
    
    if limited_data is not None and not limited_data.empty:
        print(f"   Fetched {len(limited_data)} candles (limited)")
        print(f"   First timestamp: {limited_data['timestamp'].min()}")
        print(f"   Last timestamp:  {limited_data['timestamp'].max()}")
    else:
        print("   Failed to fetch limited data")
    
    # Example 2: Using fetch_ohlcv with fetch_all=True (new feature - gets all data)
    print("\n4. Example 2: Fetching ALL data with fetch_all=True...")
    print("   This will paginate through all available data with rate limiting.")
    print("   Please wait...\n")
    
    all_data = fetcher.fetch_ohlcv(
        symbol=symbol,
        timeframe=timeframe,
        since=since_timestamp,
        fetch_all=True  # This enables the new pagination feature
    )
    
    if all_data is not None and not all_data.empty:
        print(f"\n   SUCCESS! Fetched {len(all_data)} candles (all available data)")
        print(f"   First timestamp: {all_data['timestamp'].min()}")
        print(f"   Last timestamp:  {all_data['timestamp'].max()}")
        print(f"   Data range: {(all_data['timestamp'].max() - all_data['timestamp'].min()).days} days")
        
        # Show sample of the data
        print("\n   Sample data (first 5 rows):")
        print(all_data.head().to_string(index=False))
        
        print("\n   Sample data (last 5 rows):")
        print(all_data.tail().to_string(index=False))
    else:
        print("   Failed to fetch all data")
    
    # Example 3: Using fetch_ohlcv_all directly with custom until parameter
    print("\n5. Example 3: Using fetch_ohlcv_all directly with custom date range...")
    
    custom_data = fetcher.fetch_ohlcv_all(
        symbol=symbol,
        timeframe='1d',  # Daily candles
        since=since_timestamp,
        until=until_timestamp
    )
    
    if custom_data is not None and not custom_data.empty:
        print(f"   Fetched {len(custom_data)} daily candles")
        print(f"   Date range: {custom_data['timestamp'].min()} to {custom_data['timestamp'].max()}")
    else:
        print("   Failed to fetch custom range data")
    
    print("\n=== Example Complete ===")
    print("\nKey Features Demonstrated:")
    print("- Automatic pagination to fetch all available data")
    print("- Rate limiting to respect exchange API limits")
    print("- Progress logging for transparency")
    print("- Duplicate removal and data sorting")
    print("- Error handling and retry logic")


if __name__ == "__main__":
    main()
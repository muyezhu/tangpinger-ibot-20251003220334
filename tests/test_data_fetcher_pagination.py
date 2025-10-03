import unittest
from unittest.mock import MagicMock, patch, call
import pandas as pd
from datetime import datetime, timezone
from owl.data_fetcher.fetcher import DataFetcher


class TestDataFetcherPagination(unittest.TestCase):
    """Test the pagination and rate limiting functionality of DataFetcher"""

    def setUp(self):
        """Set up test fixtures"""
        self.mock_exchange = MagicMock()
        self.mock_exchange.has = {'fetchOHLCV': True}
        self.mock_exchange.rateLimit = 100  # 100ms rate limit
        
        # Mock exchange creation
        with patch('ccxt.okx') as mock_okx_class:
            mock_okx_class.return_value = self.mock_exchange
            self.fetcher = DataFetcher(exchange_id='okx')

    def test_fetch_ohlcv_with_fetch_all_false(self):
        """Test that fetch_ohlcv works normally when fetch_all=False"""
        # Mock data
        mock_ohlcv = [
            [1640995200000, 100, 110, 90, 105, 1000],  # 2022-01-01
            [1641081600000, 105, 115, 95, 110, 1200],  # 2022-01-02
        ]
        self.mock_exchange.fetch_ohlcv.return_value = mock_ohlcv
        
        # Call fetch_ohlcv with fetch_all=False (default)
        result = self.fetcher.fetch_ohlcv('BTC/USDT', '1d', limit=2)
        
        # Verify
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 2)
        self.mock_exchange.fetch_ohlcv.assert_called_once_with(
            'BTC/USDT', '1d', None, 2, {}
        )

    def test_fetch_ohlcv_with_fetch_all_true(self):
        """Test that fetch_ohlcv delegates to fetch_ohlcv_all when fetch_all=True"""
        # Mock fetch_ohlcv_all
        with patch.object(self.fetcher, 'fetch_ohlcv_all') as mock_fetch_all:
            mock_df = pd.DataFrame({
                'timestamp': pd.to_datetime(['2022-01-01', '2022-01-02']),
                'open': [100, 105],
                'high': [110, 115],
                'low': [90, 95],
                'close': [105, 110],
                'volume': [1000, 1200]
            })
            mock_fetch_all.return_value = mock_df
            
            # Call fetch_ohlcv with fetch_all=True
            since_timestamp = 1640995200000  # 2022-01-01
            result = self.fetcher.fetch_ohlcv('BTC/USDT', '1d', since=since_timestamp, fetch_all=True)
            
            # Verify delegation
            mock_fetch_all.assert_called_once_with('BTC/USDT', '1d', since_timestamp, None)
            self.assertTrue(result.equals(mock_df))

    @patch('time.sleep')  # Mock sleep to speed up tests
    def test_fetch_ohlcv_all_pagination(self, mock_sleep):
        """Test that fetch_ohlcv_all correctly paginates through multiple batches"""
        # Mock data - 3 batches of 100 candles each
        batch1 = [[1640995200000 + i * 86400000, 100, 110, 90, 105, 1000] for i in range(100)]
        batch2 = [[1640995200000 + (i + 100) * 86400000, 100, 110, 90, 105, 1000] for i in range(100)]
        batch3 = [[1640995200000 + (i + 200) * 86400000, 100, 110, 90, 105, 1000] for i in range(50)]  # Last batch has only 50
        
        # Mock fetch_ohlcv to return different batches
        self.mock_exchange.fetch_ohlcv.side_effect = [batch1, batch2, batch3]
        
        # Call fetch_ohlcv_all
        since_timestamp = 1640995200000  # 2022-01-01
        result = self.fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=since_timestamp)
        
        # Verify
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 250)  # Total of all batches
        self.assertEqual(self.mock_exchange.fetch_ohlcv.call_count, 3)
        
        # Verify rate limiting (sleep called between requests)
        self.assertEqual(mock_sleep.call_count, 2)  # Sleep between batches, not after last
        mock_sleep.assert_called_with(0.1)  # 100ms = 0.1s

    @patch('time.sleep')
    def test_fetch_ohlcv_all_with_until_timestamp(self, mock_sleep):
        """Test that fetch_ohlcv_all respects the until timestamp"""
        # Mock data extending beyond until timestamp
        batch = [[1640995200000 + i * 86400000, 100, 110, 90, 105, 1000] for i in range(10)]
        self.mock_exchange.fetch_ohlcv.return_value = batch
        
        # Set until to middle of the batch
        since_timestamp = 1640995200000  # 2022-01-01
        until_timestamp = 1640995200000 + 5 * 86400000  # 2022-01-06
        
        result = self.fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=since_timestamp, until=until_timestamp)
        
        # Verify only candles up to until timestamp are included
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 6)  # Days 1-6 (inclusive)
        self.assertTrue(all(pd.Timestamp(ts, unit='ms').timestamp() * 1000 <= until_timestamp 
                           for ts in result['timestamp'].astype('int64') // 10**6))

    @patch('time.sleep')
    @patch('logging.warning')
    def test_fetch_ohlcv_all_rate_limit_exceeded(self, mock_log_warning, mock_sleep):
        """Test handling of rate limit exceeded errors"""
        import ccxt
        
        # First call raises RateLimitExceeded, second succeeds
        batch = [[1640995200000, 100, 110, 90, 105, 1000]]
        self.mock_exchange.fetch_ohlcv.side_effect = [
            ccxt.RateLimitExceeded("Rate limit exceeded"),
            batch
        ]
        
        result = self.fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=1640995200000)
        
        # Verify retry logic
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 1)
        self.assertEqual(self.mock_exchange.fetch_ohlcv.call_count, 2)
        
        # Verify increased wait time on rate limit
        mock_sleep.assert_any_call(0.2)  # Double the normal rate limit
        mock_log_warning.assert_called()

    @patch('time.sleep')
    @patch('logging.error')
    def test_fetch_ohlcv_all_network_error_retry(self, mock_log_error, mock_sleep):
        """Test handling of network errors with retry"""
        import ccxt
        
        # First call raises NetworkError, second succeeds
        batch = [[1640995200000, 100, 110, 90, 105, 1000]]
        self.mock_exchange.fetch_ohlcv.side_effect = [
            ccxt.NetworkError("Network error"),
            batch
        ]
        
        result = self.fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=1640995200000)
        
        # Verify retry logic
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 1)
        self.assertEqual(self.mock_exchange.fetch_ohlcv.call_count, 2)
        mock_log_error.assert_called()

    @patch('logging.error')
    def test_fetch_ohlcv_all_exchange_error_no_retry(self, mock_log_error):
        """Test that exchange errors are not retried"""
        import ccxt
        
        self.mock_exchange.fetch_ohlcv.side_effect = ccxt.ExchangeError("Invalid symbol")
        
        result = self.fetcher.fetch_ohlcv_all('INVALID/SYMBOL', '1d', since=1640995200000)
        
        # Verify no retry on exchange error
        self.assertIsNone(result)
        self.assertEqual(self.mock_exchange.fetch_ohlcv.call_count, 1)
        mock_log_error.assert_called()

    def test_fetch_ohlcv_all_removes_duplicates(self):
        """Test that duplicate timestamps are removed"""
        # Mock data with duplicate timestamp
        batch = [
            [1640995200000, 100, 110, 90, 105, 1000],
            [1640995200000, 101, 111, 91, 106, 1001],  # Duplicate timestamp
            [1641081600000, 105, 115, 95, 110, 1200],
        ]
        self.mock_exchange.fetch_ohlcv.return_value = batch
        
        result = self.fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=1640995200000)
        
        # Verify duplicates removed
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 2)  # One duplicate removed
        self.assertEqual(len(result['timestamp'].unique()), 2)  # All timestamps unique

    def test_exchange_specific_limits(self):
        """Test that exchange-specific fetch limits are recognized"""
        # Test different exchanges
        exchanges_limits = {
            'binance': 1000,
            'okx': 100,
            'bybit': 200,
            'kraken': 100,  # Should use default
        }
        
        for exchange_id, expected_limit in exchanges_limits.items():
            with patch(f'ccxt.{exchange_id}') as mock_exchange_class:
                mock_exchange = MagicMock()
                mock_exchange.has = {'fetchOHLCV': True}
                mock_exchange.rateLimit = 100
                mock_exchange_class.return_value = mock_exchange
                
                fetcher = DataFetcher(exchange_id=exchange_id)
                
                # Mock a response that's smaller than limit to end pagination
                mock_exchange.fetch_ohlcv.return_value = [[1640995200000, 100, 110, 90, 105, 1000]]
                
                with patch('time.sleep'):  # Mock sleep
                    fetcher.fetch_ohlcv_all('BTC/USDT', '1d', since=1640995200000)
                
                # Verify the correct limit was used
                mock_exchange.fetch_ohlcv.assert_called_with(
                    'BTC/USDT', '1d', since=1640995200000, limit=expected_limit, params={}
                )


if __name__ == '__main__':
    unittest.main()
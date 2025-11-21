import unittest
from unittest.mock import patch, MagicMock, ANY
import sys
from pathlib import Path

# Add project root to sys.path to allow importing owl modules
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from owl.data_fetcher.fetcher import DataFetcher # noqa E402

class TestDataFetcherProxyConfiguration(unittest.TestCase):

    @patch('ccxt.okx') # Patching 'ccxt.okx' as a common default or example
    def test_data_fetcher_with_proxy(self, MockExchangeClass):
        """
        Tests that DataFetcher initializes the ccxt exchange with correct proxy settings
        when proxy_url is provided.
        """
        mock_exchange_instance = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance

        api_key = "test_api_key"
        secret_key = "test_secret_key"
        proxy_url = "socks5h://user:pass@host:port"
        proxy_type = "socks5h" # Though type is often in URL, it's a param
        exchange_id = 'okx'

        fetcher = DataFetcher(
            api_key=api_key,
            secret_key=secret_key,
            exchange_id=exchange_id,
            proxy_url=proxy_url,
            proxy_type=proxy_type
        )

        expected_proxies_dict = {
            'http': proxy_url,
            'https': proxy_url,
        }
        
        expected_config = {
            'apiKey': api_key,
            'secret': secret_key,
            'aiohttp_proxy': proxy_url,
            'requests_proxy': expected_proxies_dict,
            # 'password' is not provided, so it should not be in config
        }

        MockExchangeClass.assert_called_once_with(expected_config)
        mock_exchange_instance.load_markets.assert_called_once()
        self.assertEqual(fetcher.exchange_id, exchange_id)

    @patch('ccxt.binance') # Using a different exchange for variety
    def test_data_fetcher_without_proxy(self, MockExchangeClass):
        """
        Tests that DataFetcher initializes the ccxt exchange without proxy settings
        when proxy_url is not provided.
        """
        mock_exchange_instance = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance

        api_key = "another_api_key"
        secret_key = "another_secret_key"
        exchange_id = 'binance' # Ensure this matches the patch

        fetcher = DataFetcher(
            api_key=api_key,
            secret_key=secret_key,
            exchange_id=exchange_id
            # No proxy_url or proxy_type
        )
        
        expected_config = {
            'apiKey': api_key,
            'secret': secret_key,
            # No proxy settings should be present
        }

        MockExchangeClass.assert_called_once_with(expected_config)
        mock_exchange_instance.load_markets.assert_called_once()
        self.assertEqual(fetcher.exchange_id, exchange_id)

    @patch('ccxt.okx')
    def test_data_fetcher_api_password_present(self, MockExchangeClass):
        """
        Tests that 'password' is included in config if provided.
        """
        mock_exchange_instance = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance
        
        api_key = "test_api_key"
        secret_key = "test_secret_key"
        password = "test_password"
        exchange_id = 'okx'

        DataFetcher(
            api_key=api_key,
            secret_key=secret_key,
            password=password,
            exchange_id=exchange_id
        )

        expected_config = {
            'apiKey': api_key,
            'secret': secret_key,
            'password': password,
        }
        MockExchangeClass.assert_called_once_with(expected_config)
        mock_exchange_instance.load_markets.assert_called_once()

    @patch('ccxt.okx')
    def test_data_fetcher_sandbox_mode(self, MockExchangeClass):
        """
        Tests that set_sandbox_mode is called if is_sandbox_mode is True
        and the exchange object has the method.
        """
        mock_exchange_instance = MagicMock()
        # Simulate the exchange having set_sandbox_mode
        mock_exchange_instance.set_sandbox_mode = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance
        
        exchange_id = 'okx'
        fetcher = DataFetcher(exchange_id=exchange_id, is_sandbox_mode=True)

        MockExchangeClass.assert_called_once_with({}) # No API keys, etc.
        mock_exchange_instance.set_sandbox_mode.assert_called_once_with(True)
        mock_exchange_instance.load_markets.assert_called_once()
        self.assertTrue(fetcher.exchange.set_sandbox_mode.called)

    @patch('ccxt.kraken') # Exchange that might not have set_sandbox_mode
    def test_data_fetcher_sandbox_mode_fallback(self, MockExchangeClass):
        """
        Tests sandbox mode fallback behavior if set_sandbox_mode is not available
        but 'test' URL is.
        """
        mock_exchange_instance = MagicMock()
        # Simulate no set_sandbox_mode, but has a 'test' url
        del mock_exchange_instance.set_sandbox_mode # Ensure it's not there
        mock_exchange_instance.urls = {'api': 'real_api_url', 'test': 'test_api_url'}
        MockExchangeClass.return_value = mock_exchange_instance
        
        exchange_id = 'kraken' # Ensure this matches the patch
        fetcher = DataFetcher(exchange_id=exchange_id, is_sandbox_mode=True)

        MockExchangeClass.assert_called_once_with({})
        self.assertEqual(fetcher.exchange.urls['api'], 'test_api_url')
        mock_exchange_instance.load_markets.assert_called_once()


class TestDataFetcherPagination(unittest.TestCase):

    @patch('ccxt.okx')
    def test_fetch_ohlcv_pagination(self, MockExchangeClass):
        """
        Tests that fetch_ohlcv correctly paginates when since is provided without limit.
        """
        mock_exchange_instance = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance

        # Setup mock exchange properties
        mock_exchange_instance.has = {'fetchOHLCV': True}
        mock_exchange_instance.exchange_id = 'okx'
        mock_exchange_instance.rateLimit = 10  # 10ms for testing
        mock_exchange_instance.parse_timeframe.return_value = 86400  # 1 day in seconds

        # Mock data - 3 pages of 100 candles each
        base_time = 1672531200000  # 2023-01-01
        page1 = [[base_time + i * 86400000, 100, 101, 99, 100.5, 1000] for i in range(100)]
        page2 = [[base_time + (100 + i) * 86400000, 200, 201, 199, 200.5, 2000] for i in range(100)]
        page3 = [[base_time + (200 + i) * 86400000, 300, 301, 299, 300.5, 3000] for i in range(50)]

        # Mock fetch_ohlcv to return pages sequentially
        mock_exchange_instance.fetch_ohlcv.side_effect = [page1, page2, page3, []]

        fetcher = DataFetcher(exchange_id='okx')
        fetcher.exchange = mock_exchange_instance
        fetcher.exchange_id = 'okx'

        # Call fetch_ohlcv with since but no limit to trigger pagination
        result = fetcher.fetch_ohlcv('BTC/USDT', '1d', since=base_time)

        # Assertions
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 250)  # Total of all pages
        self.assertEqual(mock_exchange_instance.fetch_ohlcv.call_count, 3)  # 3 pages (last has < 100 items so stops)

    @patch('ccxt.okx')
    def test_fetch_ohlcv_single_request(self, MockExchangeClass):
        """
        Tests that fetch_ohlcv performs a single request when limit is provided.
        """
        mock_exchange_instance = MagicMock()
        MockExchangeClass.return_value = mock_exchange_instance

        # Setup mock exchange properties
        mock_exchange_instance.has = {'fetchOHLCV': True}
        mock_exchange_instance.exchange_id = 'okx'

        # Mock data - single page
        base_time = 1672531200000
        single_page = [[base_time + i * 86400000, 100, 101, 99, 100.5, 1000] for i in range(10)]
        mock_exchange_instance.fetch_ohlcv.return_value = single_page

        fetcher = DataFetcher(exchange_id='okx')
        fetcher.exchange = mock_exchange_instance
        fetcher.exchange_id = 'okx'

        # Call fetch_ohlcv with limit to avoid pagination
        result = fetcher.fetch_ohlcv('BTC/USDT', '1d', since=base_time, limit=10)

        # Assertions
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 10)
        self.assertEqual(mock_exchange_instance.fetch_ohlcv.call_count, 1)  # Single request


if __name__ == '__main__':
    unittest.main()

import unittest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import datetime
from owl.backtesting_engine.engine import BacktestingEngine

class TestBacktestingEngine(unittest.TestCase):

    def setUp(self):
        self.mock_data_fetcher = MagicMock()
        self.mock_signal_generator = MagicMock()

        self.sample_config = {
            'backtesting': {
                'symbol': 'BTC/USDT',
                'start_date': '2023-01-01',
                'end_date': '2023-01-10',
                'initial_capital': 10000.0,
                'commission_rate': 0.001
            },
            'strategy': {
                'n_day_high_period': 3,
                'buy_cash_percentage': 0.8,
                'risk_free_rate': 0.0,
                'holding_period_days': 2,
                'buy_window_start_time': "09:00",
                'buy_window_end_time': "16:00",
                'sell_window_start_time': "09:00",
                'sell_window_end_time': "10:00"
            }
        }

        # Daily data for 10 days
        self.daily_data = pd.DataFrame({
            'timestamp': pd.to_datetime([f'2023-01-{i:02d}' for i in range(1, 11)], utc=True),
            'open': [100 + i for i in range(10)],
            'high': [105 + i for i in range(10)],
            'low': [95 + i for i in range(10)],
            'close': [102 + i for i in range(10)],
            'volume': [1000] * 10
        })
        # Make day 4 a breakout day
        self.daily_data.loc[3, 'high'] = 120 

        # Hourly data
        hourly_timestamps = pd.date_range(start='2023-01-01', end='2023-01-11', freq='h', tz='UTC')
        self.hourly_data = pd.DataFrame({
            'timestamp': hourly_timestamps,
            'open': [100 + i*0.1 for i in range(len(hourly_timestamps))],
            'close': [102 + i*0.1 for i in range(len(hourly_timestamps))]
        })
        
        # Set a specific hourly price for the buy order
        self.buy_time_utc = pd.Timestamp('2023-01-04 08:00:00', tz='UTC') # 16:00 in Shanghai
        self.buy_price = 115.5
        self.hourly_data.loc[self.hourly_data.timestamp == self.buy_time_utc, 'open'] = self.buy_price

        def fetch_side_effect(symbol, timeframe, since, force_fetch):
            if timeframe == '1d':
                return self.daily_data
            if timeframe == '1h':
                return self.hourly_data
            return pd.DataFrame()

        self.mock_data_fetcher.fetch_ohlcv.side_effect = fetch_side_effect

    @patch('owl.backtesting_engine.engine.SignalGenerator')
    def test_buy_and_sell_logic(self, MockSignalGenerator):
        # Arrange
        mock_sg_instance = MockSignalGenerator.return_value
        mock_sg_instance.buy_window_end_str = self.sample_config['strategy']['buy_window_end_time']
        
        def signal_side_effect(daily_ohlcv_data, current_day_high, current_datetime_utc8):
            # Trigger buy signal on the 4th day (2023-01-04)
            if current_datetime_utc8.date() == pd.Timestamp('2023-01-04').date():
                return "BUY"
            return None
        
        mock_sg_instance.check_breakout_signal.side_effect = signal_side_effect

        engine = BacktestingEngine(
            config=self.sample_config,
            data_fetcher=self.mock_data_fetcher,
            signal_generator=self.mock_signal_generator
        )

        # Act
        engine.run_backtest()

        # Assert
        # 1. A buy order was placed on 2023-01-04 at the specific hourly price
        buy_trade = [t for t in engine.trades if t['type'] == 'BUY']
        self.assertEqual(len(buy_trade), 1)
        self.assertEqual(buy_trade[0]['price'], self.buy_price)
        self.assertEqual(buy_trade[0]['timestamp'].date(), pd.Timestamp('2023-01-04').date())

        # 2. A sell order was placed 2 days later (on 2023-01-06)
        # We need to manipulate the timestamp of a daily candle to fall into the sell window
        sell_day_index = 5 # 2023-01-06
        sell_time_utc = self.daily_data.loc[sell_day_index, 'timestamp'].replace(hour=1, minute=30) # 09:30 Shanghai time
        self.daily_data.loc[sell_day_index, 'timestamp'] = sell_time_utc

        # Rerun with modified data
        engine = BacktestingEngine(
            config=self.sample_config,
            data_fetcher=self.mock_data_fetcher,
            signal_generator=self.mock_signal_generator
        )
        engine.run_backtest()
        
        sell_trade = [t for t in engine.trades if t['type'] == 'SELL']
        self.assertEqual(len(sell_trade), 1)
        self.assertEqual(sell_trade[0]['timestamp'].date(), pd.Timestamp('2023-01-06').date())
        self.assertEqual(sell_trade[0]['price'], self.daily_data.loc[sell_day_index, 'close'])

    @patch('owl.backtesting_engine.engine.SignalGenerator')
    def test_end_date_filtering(self, MockSignalGenerator):
        # Arrange
        self.sample_config['backtesting']['end_date'] = '2023-01-05'
        engine = BacktestingEngine(
            config=self.sample_config,
            data_fetcher=self.mock_data_fetcher,
            signal_generator=self.mock_signal_generator
        )

        # Act
        engine.run_backtest()

        # Assert
        self.assertEqual(len(engine.daily_historical_data), 5)
        self.assertTrue(all(engine.daily_historical_data['timestamp'] < pd.Timestamp('2023-01-06', tz='UTC')))

if __name__ == '__main__':
    unittest.main()
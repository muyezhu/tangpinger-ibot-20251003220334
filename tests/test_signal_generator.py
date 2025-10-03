import unittest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import datetime, time
from owl.signal_generator.generator import SignalGenerator

class TestSignalGenerator(unittest.TestCase):
    def test_check_breakout_with_hourly_data_resampling_buy_signal(self):
        """
        Tests that a BUY signal is generated when hourly data is provided,
        resampled to daily, and a breakout occurs against the N-day high.
        """
        n_days_for_test = 5  # For an N-day high period of 5 days
        sg = SignalGenerator(
            n_day_high_period=n_days_for_test,
            buy_window_start_time_str="09:00", # These are now ignored by the generator
            buy_window_end_time_str="17:00"
        )

        # Create (n_days_for_test + 2) days of hourly data
        total_days_of_data = n_days_for_test + 2 # 7 days for a 5-day lookback
        # Start on a Monday to make day progression predictable for valid buy days
        start_date_for_data = datetime(2023, 1, 2, 0, 0) # Monday

        hourly_timestamps = []
        hourly_highs = []

        for day_idx in range(total_days_of_data -1): # Day 0 to Day 5
            daily_base_high = 50 + day_idx
            if day_idx == (n_days_for_test -1) :
                daily_base_high = 60 # Peak for the 5-day high

            for hour_num in range(24):
                dt = start_date_for_data + pd.Timedelta(days=day_idx, hours=hour_num)
                hourly_timestamps.append(dt)
                if hour_num == 12: # Make one hour the daily max
                    hourly_highs.append(daily_base_high)
                else:
                    hourly_highs.append(daily_base_high - 0.5)

        historical_hourly_df = pd.DataFrame({
            'timestamp': pd.to_datetime(hourly_timestamps),
            'high': hourly_highs,
            'low': [h - 1 for h in hourly_highs],
            'open': [h - 0.5 for h in hourly_highs],
            'close': [h + 0.2 for h in hourly_highs],
            'volume': [100 for _ in hourly_highs]
        })

        current_eval_datetime = datetime(2023, 1, 9, 10, 0, 0) # Monday, 10:00 AM

        current_breakout_high = 61 # This should be a breakout
        signal_buy = sg.check_breakout_signal(historical_hourly_df.copy(), current_breakout_high, current_eval_datetime)
        self.assertEqual(signal_buy, "BUY", f"Expected BUY signal. N-day high from resampled data should be 60. Got signal: {signal_buy}")

    def test_check_breakout_with_hourly_data_resampling_no_signal(self):
        """
        Tests that NO signal is generated when hourly data is resampled,
        but the current high does not break the N-day high.
        """
        n_days_for_test = 5
        sg = SignalGenerator(
            n_day_high_period=n_days_for_test,
            buy_window_start_time_str="09:00",
            buy_window_end_time_str="17:00"
        )
        start_date_for_data = datetime(2023, 1, 2, 0, 0) # Monday
        total_days_of_data = n_days_for_test + 2
        hourly_timestamps = []
        hourly_highs = []
        for day_idx in range(total_days_of_data -1): # Day 0 to Day 5
            daily_base_high = 50 + day_idx
            if day_idx == (n_days_for_test - 1): # Day 4
                daily_base_high = 60 # Peak for the 5-day high
            for hour_num in range(24):
                dt = start_date_for_data + pd.Timedelta(days=day_idx, hours=hour_num)
                hourly_timestamps.append(dt)
                if hour_num == 12: hourly_highs.append(daily_base_high)
                else: hourly_highs.append(daily_base_high - 0.5)

        historical_hourly_df = pd.DataFrame({
            'timestamp': pd.to_datetime(hourly_timestamps), 'high': hourly_highs,
            'low': [h - 1 for h in hourly_highs], 'open': [h - 0.5 for h in hourly_highs],
            'close': [h + 0.2 for h in hourly_highs], 'volume': [100 for _ in hourly_highs]
        })
        current_eval_datetime = datetime(2023, 1, 9, 10, 0, 0) # Monday, 10:00 AM

        current_no_breakout_high = 59.5 # Not a breakout (N-day high is 60)
        signal_none = sg.check_breakout_signal(historical_hourly_df.copy(), current_no_breakout_high, current_eval_datetime)
        self.assertIsNone(signal_none, f"Expected None signal. N-day high from resampled data should be 60. Got signal: {signal_none}")

    def test_check_breakout_with_daily_data_no_resampling_buy_signal(self):
        """
        Tests that a BUY signal is generated correctly with already daily data.
        This ensures the non-resampling path remains functional.
        """
        n_days_for_test = 5
        sg = SignalGenerator(
            n_day_high_period=n_days_for_test,
            buy_window_start_time_str="09:00",
            buy_window_end_time_str="17:00"
        )

        daily_timestamps = []
        daily_highs = []
        start_date_for_data = datetime(2023, 1, 2, 0, 0) # Monday

        for day_idx in range(n_days_for_test + 1): # Day 0 to Day 5
            dt = start_date_for_data + pd.Timedelta(days=day_idx)
            daily_timestamps.append(dt)
            current_high = 50 + day_idx
            if day_idx == (n_days_for_test -1): # Day 4
                current_high = 60 # Peak for N-day high
            daily_highs.append(current_high)

        historical_daily_df = pd.DataFrame({
            'timestamp': pd.to_datetime(daily_timestamps),
            'high': daily_highs,
            'low': [h - 1 for h in daily_highs], 'open': [h - 0.5 for h in daily_highs],
            'close': [h + 0.2 for h in daily_highs], 'volume': [100 for _ in daily_highs]
        })

        current_eval_datetime = datetime(2023, 1, 9, 10, 0, 0) # Monday, 10:00 AM

        current_breakout_high = 61 # Breakout (N-day high is 60)
        signal_buy = sg.check_breakout_signal(historical_daily_df.copy(), current_breakout_high, current_eval_datetime)
        self.assertEqual(signal_buy, "BUY", f"Expected BUY signal with daily data. N-day high should be 60. Got signal: {signal_buy}")

if __name__ == '__main__':
    unittest.main()
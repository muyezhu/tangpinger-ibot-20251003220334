# owl/backtesting_engine/engine.py
import pandas as pd
from datetime import datetime
import time
import pytz

from owl.signal_generator.generator import SignalGenerator
from owl.analytics_reporting.reporter import generate_performance_report
from owl.analytics_reporting.plotter import plot_equity_curve
import logging

class BacktestingEngine:
    def __init__(self, config, data_fetcher, signal_generator, force_fetch=False):
        self.config = config
        self.data_fetcher = data_fetcher
        self.force_fetch = force_fetch
        bt_config = self.config['backtesting']
        strategy_conf = self.config['strategy']
        initial_capital = float(bt_config['initial_capital'])
        self.commission_rate = float(bt_config['commission_rate'])
        n_day_high_period = int(strategy_conf['n_day_high_period'])
        self.sell_asset_percentage = float(strategy_conf.get('sell_asset_percentage', 1.0))
        self.holding_period_days = int(strategy_conf.get('holding_period_days', 1))
        buy_window_start_time_str = strategy_conf.get('buy_window_start_time')
        buy_window_end_time_str = strategy_conf.get('buy_window_end_time')
        self.sell_window_start_str = strategy_conf.get('sell_window_start_time', "09:00")
        self.sell_window_end_str = strategy_conf.get('sell_window_end_time', "10:00")
        self.sell_window_start_time = datetime.strptime(self.sell_window_start_str, "%H:%M").time()
        self.sell_window_end_time = datetime.strptime(self.sell_window_end_str, "%H:%M").time()
        self.signal_generator = SignalGenerator(
            n_day_high_period=n_day_high_period,
            buy_window_start_time_str=buy_window_start_time_str,
            buy_window_end_time_str=buy_window_end_time_str
        )
        self.portfolio = {
            'cash': initial_capital,
            'asset_qty': 0.0,
            'asset_value': 0.0,
            'total_value': initial_capital,
            'asset_entry_timestamp_utc': None,
            'asset_entry_price': 0.0
        }
        self.trades = []
        self.daily_historical_data = None
        self.hourly_historical_data = None
        self.portfolio_history = []

    def _update_portfolio_value(self, current_price, timestamp):
        asset_value = self.portfolio['asset_qty'] * current_price
        self.portfolio['asset_value'] = asset_value
        self.portfolio['total_value'] = self.portfolio['cash'] + self.portfolio['asset_value']
        self.portfolio_history.append({
            'timestamp': timestamp,
            'total_value': self.portfolio['total_value'],
            'price': current_price
        })

    def _simulate_order(self, timestamp, order_type, symbol, price, quantity):
        if quantity <= 0:
            return False
        if order_type.upper() == 'BUY':
            cost = price * quantity
            commission = cost * self.commission_rate
            total_cost = cost + commission
            if self.portfolio['cash'] >= total_cost:
                self.portfolio['cash'] -= total_cost
                self.portfolio['asset_qty'] += quantity
                self.trades.append({
                    'timestamp': timestamp, 'type': 'BUY', 'symbol': symbol,
                    'price': price, 'quantity': quantity, 'commission': commission,
                    'cost': cost
                })
                self.portfolio['asset_entry_timestamp_utc'] = timestamp
                self.portfolio['asset_entry_price'] = price
                return True
        elif order_type.upper() == 'SELL':
            if self.portfolio['asset_qty'] >= quantity:
                proceeds = price * quantity
                commission = proceeds * self.commission_rate
                total_proceeds = proceeds - commission
                self.portfolio['cash'] += total_proceeds
                self.portfolio['asset_qty'] -= quantity
                self.trades.append({
                    'timestamp': timestamp, 'type': 'SELL', 'symbol': symbol,
                    'price': price, 'quantity': quantity, 'commission': commission,
                    'proceeds': proceeds
                })
                self.portfolio['asset_entry_timestamp_utc'] = None
                self.portfolio['asset_entry_price'] = 0.0
                return True
        return False

    def run_backtest(self):
        bt_config = self.config.get('backtesting', {})
        symbol = bt_config.get('symbol')
        start_date_str = bt_config.get('start_date')
        end_date_str = bt_config.get('end_date')
        dt_object_utc = pytz.utc.localize(datetime.strptime(start_date_str, "%Y-%m-%d"))
        since_timestamp = int(dt_object_utc.timestamp() * 1000)

        self.daily_historical_data = self.data_fetcher.fetch_ohlcv(
            symbol=symbol, timeframe='1d', since=since_timestamp, force_fetch=self.force_fetch
        )
        self.hourly_historical_data = self.data_fetcher.fetch_ohlcv(
            symbol=symbol, timeframe='1h', since=since_timestamp, force_fetch=self.force_fetch
        )

        if end_date_str:
            end_date_ts_exclusive = pd.Timestamp(end_date_str, tz='UTC').normalize() + pd.Timedelta(days=1)
            self.daily_historical_data = self.daily_historical_data[self.daily_historical_data['timestamp'] < end_date_ts_exclusive]
            self.hourly_historical_data = self.hourly_historical_data[self.hourly_historical_data['timestamp'] < end_date_ts_exclusive]

        n_period = self.config['strategy']['n_day_high_period']
        buy_cash_percentage = self.config['strategy']['buy_cash_percentage']

        for current_idx, row in enumerate(self.daily_historical_data.itertuples()):
            current_timestamp_utc = row.timestamp
            current_day_high = row.high
            current_close_price = row.close
            
            if self.portfolio['asset_qty'] == 0:
                if current_idx >= n_period:
                    historical_data_for_signal = self.daily_historical_data.iloc[:current_idx]
                    current_datetime_utc8 = current_timestamp_utc.tz_convert('Asia/Shanghai')
                    buy_signal = self.signal_generator.check_breakout_signal(
                        daily_ohlcv_data=historical_data_for_signal,
                        current_day_high=current_day_high,
                        current_datetime_utc8=current_datetime_utc8
                    )
                    if buy_signal == "BUY":
                        buy_hour, buy_minute = map(int, self.signal_generator.buy_window_end_str.split(':'))
                        target_buy_datetime_utc8 = current_datetime_utc8.replace(hour=buy_hour, minute=buy_minute, second=0, microsecond=0)
                        target_buy_datetime_utc = target_buy_datetime_utc8.tz_convert('UTC')
                        exact_hourly_candle = self.hourly_historical_data[self.hourly_historical_data['timestamp'] == target_buy_datetime_utc]
                        if not exact_hourly_candle.empty:
                            price_for_buy_order = exact_hourly_candle.iloc[0]['open']
                        else:
                            price_for_buy_order = current_close_price
                        
                        cash_to_spend_on_buy = self.portfolio['cash'] * buy_cash_percentage
                        quantity_to_buy = cash_to_spend_on_buy / price_for_buy_order
                        self._simulate_order(current_timestamp_utc, 'BUY', symbol, price_for_buy_order, quantity_to_buy)

            elif self.portfolio['asset_qty'] > 0 and self.portfolio.get('asset_entry_timestamp_utc'):
                entry_ts_utc = self.portfolio['asset_entry_timestamp_utc']
                days_passed = (current_timestamp_utc.normalize() - entry_ts_utc.normalize()).days
                current_dt_utc8_for_sell_check = current_timestamp_utc.tz_convert('Asia/Shanghai')
                current_time_utc8 = current_dt_utc8_for_sell_check.time()
                is_target_sell_day = days_passed >= self.holding_period_days
                is_in_sell_window = self.sell_window_start_time <= current_time_utc8 < self.sell_window_end_time

                if is_target_sell_day and is_in_sell_window:
                    price_for_sell_order = current_close_price
                    quantity_to_sell = self.portfolio['asset_qty'] * self.sell_asset_percentage
                    self._simulate_order(current_timestamp_utc, 'SELL', symbol, price_for_sell_order, quantity_to_sell)

            self._update_portfolio_value(current_close_price, current_timestamp_utc)

        report = generate_performance_report(
            self.portfolio_history, self.trades, self.config['backtesting']['initial_capital'], self.config['strategy']['risk_free_rate']
        )
        print("\n--- Backtest Performance Report ---")
        for key, value in report.items():
            print(f"{key.replace('_', ' ').title()}: {value}")

        portfolio_df = pd.DataFrame(self.portfolio_history)
        if not portfolio_df.empty:
            start_date = self.config['backtesting']['start_date']
            end_date = self.config['backtesting']['end_date']
            plot_output_path = f"backtest_equity_curve_{start_date}_{end_date}.png"
            plot_equity_curve(portfolio_df, plot_output_path)
            print(f"Equity curve saved to {plot_output_path}")
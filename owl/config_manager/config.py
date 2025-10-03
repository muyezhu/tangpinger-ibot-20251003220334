import toml
import os
from pathlib import Path

CONFIG_FILE_NAME = "config.toml"
LOCAL_CONFIG_FILE_NAME = "config.local.toml"
# Assuming the script is run from the root of the project or owl/main.py is the entry point
# Adjust if necessary, e.g., if scripts are run from within module directories
CONFIG_FILE_PATH = Path(__file__).resolve().parent.parent / CONFIG_FILE_NAME # Should point to project root/config.toml

# In a real scenario, you might want to search in a few locations:
# 1. Current working directory
# 2. Project root (if discoverable)
# 3. User's home directory in a .owl/ folder

# For simplicity, we'll assume config.toml is in the project root,
# and this module is in owl/config_manager/
# So, to find project_root/config.toml from owl/config_manager/config.py:
# project_root = Path(__file__).resolve().parent.parent.parent
# CONFIG_FILE_PATH = project_root / CONFIG_FILE_NAME
# Let's correct this based on typical project structure where main.py is in owl/
# and owl is the package.
# If main.py is owl/main.py, then Path(__file__).parent.parent is owl/
# and Path(__file__).parent.parent.parent is the project root.

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_FILE_PATH = PROJECT_ROOT / CONFIG_FILE_NAME
LOCAL_CONFIG_FILE_PATH = PROJECT_ROOT / LOCAL_CONFIG_FILE_NAME


class ConfigError(Exception):
    """Custom exception for configuration errors."""
    pass

def load_config():
    """
    Loads the configuration from `config.local.toml` if it exists,
    otherwise falls back to `config.toml`.

    The config file is expected to be in the project's root directory.

    Returns:
        dict: A dictionary containing the configuration settings.

    Raises:
        ConfigError: If neither config file is found or a file cannot be parsed.
    """
    config_path_to_use = None
    if LOCAL_CONFIG_FILE_PATH.exists():
        config_path_to_use = LOCAL_CONFIG_FILE_PATH
    elif CONFIG_FILE_PATH.exists():
        config_path_to_use = CONFIG_FILE_PATH
    else:
        raise ConfigError(
            f"Configuration file not found. Please create '{CONFIG_FILE_NAME}' or '{LOCAL_CONFIG_FILE_NAME}' "
            f"in the project root at {PROJECT_ROOT}. You can copy 'config.example.toml' to get started."
        )

    try:
        with open(config_path_to_use, 'r') as f:
            print(f"Loading configuration from: {config_path_to_use}")
            config = toml.load(f)

        # Ensure strategy section and its specific keys exist with defaults
        strategy_config = config.get('strategy', {})
        strategy_config['sell_window_start_time'] = strategy_config.get('sell_window_start_time', "09:00")
        strategy_config['sell_window_end_time'] = strategy_config.get('sell_window_end_time', "10:00")
        config['strategy'] = strategy_config

        return config
    except toml.TomlDecodeError as e:
        raise ConfigError(f"Error decoding '{config_path_to_use.name}': {e}")
    except Exception as e:
        raise ConfigError(f"An unexpected error occurred while loading '{config_path_to_use.name}': {e}")

# Example of how to use it (optional, for testing within this file)
if __name__ == "__main__":
    try:
        # To test this, you'd need a config.toml in the project root
        # Create a dummy one if it doesn't exist for testing
        if not CONFIG_FILE_PATH.exists():
            dummy_config_path = PROJECT_ROOT / "config.toml"
            with open(dummy_config_path, 'w') as cf:
                cf.write("""
[mode]
dry_run = true
[logging]
log_level = "DEBUG"
log_file = "test_bot.log"
                """)
            print(f"Created dummy config at {dummy_config_path} for testing.")

        config_settings = load_config()
        print("Configuration loaded successfully!")
        print(f"Dry run mode: {config_settings.get('mode', {}).get('dry_run')}")
        print(f"Log level: {config_settings.get('logging', {}).get('log_level')}")
        # Test new strategy config
        strategy_settings = config_settings.get('strategy', {})
        print(f"Sell window start: {strategy_settings.get('sell_window_start_time')}")
        print(f"Sell window end: {strategy_settings.get('sell_window_end_time')}")


        # Clean up dummy config if created
        if 'dummy_config_path' in locals() and dummy_config_path.exists():
             os.remove(dummy_config_path)
             print(f"Removed dummy config at {dummy_config_path}.")

    except ConfigError as err:
        print(f"Configuration Error: {err}")

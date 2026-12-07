import json
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

from update_data import update_data
from factors.construction import factors
from trading_strategies import evaluation as strategy_evaluation

CONFIG_DIR = "portfolio_20261202/config/"
CONFIG_LOCAL_FILE = Path(__file__).resolve().parent / "config_local.json"

def load_config(config_file):
    """根据 config_local.json 中的根目录，将配置的 *_dir / *_path 转为本地路径。"""
    config_local = json.loads(CONFIG_LOCAL_FILE.read_text(encoding="utf-8"))
    root_dir = Path(config_local["root_dir"]).expanduser()
    config_path = root_dir / config_file
    config = json.loads(config_path.read_text(encoding="utf-8"))

    for key, value in config.items():
        if key.endswith(("_dir", "_path")) and value:
            config[key] = str(root_dir / value)
    # 并行进程数取决于本机配置，统一从 config_local.json 读取
    config["processes"] = config_local["processes"]
    return config


if __name__ == "__main__":
    # 按顺序运行数据更新、因子构建、交易策略三个步骤；某一步出错时后面的步骤不再运行。
    print("===== Step 1/3: data update =====", flush=True)
    update_data.run(load_config(CONFIG_DIR + "config_data_update.json"))

    print("===== Step 2/3: factor construction =====", flush=True)
    config = load_config(CONFIG_DIR + "config_factor_construction.json")
    factors.run(config, config["construction_mode"])

    print("===== Step 3/3: trading strategies =====", flush=True)
    strategy_evaluation.run(load_config(CONFIG_DIR + "config_trading_strategies.json"))

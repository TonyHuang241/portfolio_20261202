# A 股交易策略

基于分钟和日线行情的 A 股交易策略项目。完整流程是：数据更新 → 中频因子构建 → 交易策略：持仓清单（含下一交易日）+ 回测 + HTML 报告。

```text
原始 CSV ──数据更新──▶ 分钟 / 日线 / 财务 parquet ──因子构建──▶ 每个因子一个 parquet ──交易策略──▶ 持仓清单（含下一交易日）+ 回测 CSV + HTML 报告
```

## 快速开始

1. 复制 `config_local.example.json`，命名为 `config_local.json`，把 `root_dir` 设为代码目录和 `a_share_market_data/` 共同的上级目录。配置里以 `_dir` / `_path` 结尾的字段都相对这个目录解析。`processes` 是数据更新和因子构建的并行进程数，按本机 CPU 核数和内存情况设置。
2. 运行 `python main.py`，按下表顺序依次执行三个任务，运行中会输出当前步骤和进度；某一步出错时后面的步骤不再运行。

| 任务 | 配置文件 | 入口类 |
| --- | --- | --- |
| 数据更新 | `portfolio_20261202/config/config_data_update.json` | `DataUpdater`（经 `update_data/update_data.py` 的 `run(config)` 调用） |
| 因子构建 | `portfolio_20261202/config/config_factor_construction.json` | `MiddleFreqFactorConstructor`（经 `factors/construction/factors.py` 的 `run(config, construction_mode)` 调用） |
| 交易策略 | `portfolio_20261202/config/config_trading_strategies.json` | `StrategyEvaluation`（经 `trading_strategies/evaluation.py` 的 `run(config)` 调用） |

仓库不含行情数据，需要自行准备。数据更新和因子构建都有 `update_all` 字段：设为 `1` 时全量重算并覆盖结果，设为 `0` 时只补算缺失的日期。

依赖：pandas、numpy、pyarrow、tqdm。

## 目录结构

```text
main.py                  # 入口与配置加载
config/                  # 各类任务的配置
update_data/             # 数据更新：update_data.py 为唯一入口，行情整理、复权、生成回测数据
factors/construction/    # 因子构建：factors.py 为唯一入口，中频因子构建器与因子实现
trading_strategies/      # 交易策略：evaluation.py 为唯一入口，strategies/ 放策略，strategies_evaluation/ 放回测与报告
```

## 数据更新

从 `new_data_dir` 读取 `daily_minutes.csv`、`stock_exrights.csv`、`limit_price.csv`、`stock_st_status.csv`、`stock_info.csv`、`index_stocks_history.csv`、`mkcap.csv` 和 `fundamentals_quarterly.csv`，结果写到 `output_dir`：

| 输出 | 内容 |
| --- | --- |
| `stock_minutes/<年>/<日期>.parquet` | 按交易日拆分的分钟行情 |
| `stock_daily/daily_stock_data.parquet` | 后复权日线 OHLC，附当日总市值 `mkcap`（元）、交易日序号 `trade_day`（相邻交易日相差 1，个股序号不连续即有停牌）和停牌标记 `is_suspended`（全天成交量为 0；当天缺失数据在因子构建中同样视为停牌） |
| `stock_daily/daily_stock_data_10am.parquet` | 每日 10:00 后复权价格；附与日线相同的 `trade_day`，停牌标记 `is_suspended`（停牌日保留价格，不计入连续交易天数，记为空），以及连续交易天数 `consecutive_trading_days`（停牌 10 个交易日及以上时重新计数） |
| `fundamentals/financial_data.parquet` | 季度财报，每个报告期一行，以 `code`、`report_date`（报告期末）为唯一键，公告日为 `date`（匹配日线时使用）；流量变量转为 TTM（`*_ttm`）和当季度值（`*_q`） |
| `fundamentals/`、`limit_price/`、`stock_st_status/` | 日度和月度市值、涨跌停价、ST 状态 |
| `stock_info/stock_info.parquet` | 股票基本信息，每只股票一行：六位代码 `code`、简称 `name`、行业 `industry`、证监会行业 `csrc_industry`、地区 `region` 和概念 `concept`；策略用它给持仓清单补股票简称 |
| `index_stock/index_stock.parquet` | 指数成分股快照长表，列为 `date`、`code`、`index_code`、`index_name`，每行是某指数某期的一只成分股；每半年末一期（外加下载时最新一期），`date` 为快照日期，不是每日数据，使用时先把交易日对应到当天及之前最近一期快照再合并 |
| `index_stock/index_list.csv` | 指数清单，每个指数一行：`index_code`、`index_name`、最新一期快照日期 `date` 和该期成分股数量 `stock_count` |

## 因子构建

`construction_mode` 取 `middle`（中频）。`middle_factor_list` 列出要计算的中频因子，留空表示计算目录下的全部因子。本项目只包含 `MarketTiming` 用到的两个中频因子：`AmihudIlliquidity1m` 和 `Volatility1m`。

| 类型 | 输入 | 因子 |
| --- | --- | --- |
| 中频 | 历史日线和财务数据 | `AmihudIlliquidity1m`、`Volatility1m` |

- 股票池只保留 `stock_index` 指定指数（指数代码，如中小300 为 `399008`，可选指数见 `index_stock/index_list.csv`）的成分股，再剔除 ST 股，以及连续交易不满 250 天的股票；成分股快照每半年一期，每个日期使用当天及之前最近一期。`stock_index` 为空字符串时不限指数范围，使用全市场股票。
- 每个脚本对应一个因子，输出的 parquet 只有 `code`、`date` 和以因子名命名的一列因子值。多日均值等变体单独写成因子，如 `AmihudIlliquidity1m` 是最近 20 个交易日 `AmihudIlliquidity` 的均值。
- 新增因子的方法：在 [middle_freq_factor_calculation/](factors/construction/middle_freq_factor_calculation/) 下新建与类名同名的文件，继承 `_BaseMiddleFreqFactor`，实现 `calculate()`，返回 `code`、`date` 和以类名命名的一列因子值。构建器按文件名自动注册。中频因子还需设置 `lookback_days`：增量更新时构建器按其最大值多预留 1 个交易日截取历史日线，因此因子最早用到的日线距当日不能超过 `lookback_days` + 1 个交易日。

## 交易策略

`config/config_trading_strategies.json` 中公共字段放在顶层，各策略的专有参数放在 `strategies` 下以策略类名为键的子 dict 里，`strategy` 指定运行哪个策略。代码分三层：

1. **策略**（[trading_strategies/strategies/](trading_strategies/strategies/)）：文件名即类名，输出每日持仓清单，列为 `strategy`、`date`（信号日）、`trade_date`（实际交易日）、`code`、`name`、因子值列和 `hold`（False 表示当日空仓）。清单包含最后一个尚无收益的下一交易日。目前有 `MarketTiming`：主板中按 Amihud 非流动性取股票池、按波动率选股，用池子净值均线和微盘股同涨同跌程度择时。
2. **回测**（`strategies_evaluation/strategy_backtest.py`）：以 `initial_cash` 为初始现金，信号日的下一交易日开盘按未复权开盘价（取自 `daily_stock_data.parquet`）等权调仓，持有到再下一交易日开盘。调仓时把现金与可卖持仓的变现金额等分给目标股票，每只向下取整到 100 股，剩余部分持有现金，现金不会透支；持仓数量每日按复权因子的变化调整；开盘价涨停不买入、跌停不卖出，停牌不能买卖。两种口径是同一组成交下的盈亏（元）：理论按开盘价成交且不收费，扣费再减去费用（每只股票每天的买入或卖出算一笔，费用 = 成交金额 × `fee_rate`，不足 `min_fee` 时按 `min_fee` 收），即账户的真实盈亏；目前 `fee_rate` 为单边万分之五、`min_fee` 为 5 元。
3. **报告**（`strategies_evaluation/strategy_report.py`）：读回测输出生成 HTML，分总览（指标卡片、累计盈亏（元）和回撤曲线，可用滑块选择时间窗口，指标卡片和两条曲线都按窗口重新计算、盈亏从 0 开始累计，点击某一天查看当日逐股明细）、分年（分年指标、月度收益矩阵）和下一交易日持仓（含买入 / 保持 / 卖出动作）三个标签页。

`holdings_path` 为空时运行 `strategy` 指定的策略；填入一份持仓清单 CSV 的路径时跳过策略，直接回测该清单。输出位于 `a_share_market_data/strategies_evaluation_output/<策略名>/`：

| 文件 | 内容 |
| --- | --- |
| `<策略名>Holdings.csv` | 每日持仓清单 |
| `<策略名>Curve.csv` | 每日调仓后的现金、持仓市值、仓位、换手，两种口径的日盈亏（元）、账户资产（元）、日收益率和动态回撤 |
| `<策略名>Metrics.csv` | 全区间和每个年份、两种口径的绩效指标（收益、波动、Sharpe、Sortino、最大回撤及起止日、Calmar、胜率、换手等），存原始数值 |
| `<策略名>Details.csv` | 每日逐股明细：调仓前 / 调仓后股数、未复权买入价和卖出价、个股收益、盈亏、费用（金额单位为元）、涨跌停和停牌标记 |
| `<策略名>Evaluation.html` | 交互式回测报告 |

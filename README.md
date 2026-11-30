# 台湾电商比价 + 联盟佣金分析（原型）

抓取 PChome、momo、Yahoo 购物中心和虾皮的搜索结果，自动比对跨平台的同一款商品，算出价差和预估佣金，最后输出 Excel。

## 快速开始（Mac，三步）

```bash
mv ~/Downloads/tw-price-compare ~/tw-price-compare   # 放在家目录，不要放 文稿/桌面/下载
cd ~/tw-price-compare
bash setup_mac.sh            # 安装套件 + 设置每天 10:17 自动抓取 + 先抓一次
source .venv/bin/activate && streamlit run dashboard.py   # 打开看板 http://localhost:8501
```

- 要抓哪些关键字：编辑 `keywords.txt`。
- 还没真正抓取前，看板会显示 `data/demo.db` 示范数据（最后一天是真实价格，前 6 天是模拟的）。
- 日志在 `logs/`，价格历史在 `data/prices.db`。

## 安装（手动）

```bash
cd tw-price-compare
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## 使用

```bash
python compare.py 氣炸鍋                         # 关键字请用繁体
python compare.py 氣炸鍋 "Dyson V12" 除濕機 --pages 2
python compare.py 氣炸鍋 --platforms pchome momo  # 只抓指定平台
python compare.py 氣炸鍋 --no-ads                 # 排除广告商品
python compare.py --keywords-file keywords.txt   # 抓清单里的全部关键字（会写入 data/prices.db）
python compare.py 氣炸鍋 --excel                  # 另外输出 Excel
python tests/test_offline.py                     # 离线测试（不联网）
```

每次执行都会写入 `data/prices.db`；加 `--excel` 会另外输出 `output/比价_日期时间.xlsx`，共三张表：

- **比价结果**：跨平台同款商品，按价差% 排序。价差 ≥ 15% 的会标色。
- **全部商品**：所有抓到的原始数据。
- **说明**：各栏位的定义和注意事项。

## 设置（config.json）

- `commission_rates`：各平台的佣金率。**目前是示例值 3%**，请改成你在联盟后台看到的实际分类费率。
- `shopee.app_id` / `secret`：申请「蝦皮分潤計畫」后，在后台的 Open API 页面取得。没填就跳过虾皮。

## 各平台的抓取方式

| 平台 | 方式 | 稳定度 |
|---|---|---|
| PChome | 官方搜索 JSON 接口 | 高 |
| momo | 解析搜索页里内嵌的 Next.js 数据（goodsInfoList） | 中，改版就要更新解析方式 |
| Yahoo | 解析搜索页里的 `isoredux-data` JSON | 中 |
| 虾皮 | 联盟官方 GraphQL API（需要 AppID） | 高，返回的链接已经带联盟追踪 |

## 注意

- 每次请求之间默认间隔 1.5 秒。请保持低频率，不要并发大量请求。
- 同款比对规则：先比型号（如 AF-205、NA231），没有型号时再比商品名相似度和容量。发布前请人工抽查。
- 抓到的是搜索页价格，不包含折价券、会员价和信用卡回馈。
- momo、PChome、Yahoo 的联盟推广链接要去各自的联盟计划（或联盟网络）后台生成，再替换掉「链接」栏。

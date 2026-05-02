# StarPrediction — 西方占星生时校正与推算系统

基于 Swiss Ephemeris 的专业级占星排盘引擎，核心功能是 **Birth Time Rectification（生时校正）** 和 **Predictive Astrology（推运）**。

## 核心特性

### 排盘引擎
- **17颗行星**：日月水金火木土天海冥 + 平/真北交 + 凯龙 + 四大小行星（谷神/智神/婚神/灶神）
- **25颗关键恒星**：Ptolemy 15星 + 四大皇家恒星（Regulus/Aldebaran/Antares/Fomalhaut）+ 其他亮星
- **10种相位**：合相/对冲/三合/刑/六合/半六合/半刑/补八分之三/五分相/十二分之五相
- **8种宫位系统**：Placidus（默认）/ Koch / Equal / Whole Sign / Campanus / Regiomontanus / Porphyry / Morinus
- **四轴**：ASC / MC / DSC / IC + 恒星合相检测

### 生时校正（Birth Time Rectification）
- **全谱扫描**：逐分钟遍历候选出生时间
- **四维评分系统**：
  - 行运（Transits）— 25%
  - 次限推进（Secondary Progressions）— 20%
  - 太阳弧（Solar Arc Directions）— 20%
  - **主方向（Primary Directions）** — 35%（核心精度来源）
- **主方向引擎**：1094条方向弧/盘，Ptolemy Key（1° = 1年），含恒星方向
- **ASC星座约束**：确认上升星座后只在该范围内评分，大幅提升精度
- **置信度评估**：综合候选分差、事件数量、平均得分

### 推运引擎（Predictive Astrology）
- **法达星限（Firdaria）**：7颗古典行星 + 南北交，日/夜生盘分别计算
- **次限推进（Secondary Progressions）**：推进行星 + 推进ASC/MC
- **太阳弧向运（Solar Arc Directions）**：精确四轴触发检测
- **行运（Transits）**：外行星行运 + 容许度过滤
- **回归周期**：土星回归 / 木星回归 / 天王星对冲

## 技术栈

- Python 3.11+
- pyswisseph 2.10+（Swiss Ephemeris Python绑定）
- Swiss Ephemeris 星历表（sepl/semo/seas/sefstars.txt）

## 项目结构

```
starprediction/
├── src/
│   ├── astro_utils.py          # 天文计算工具（真太阳时、坐标转换、恒星列表）
│   ├── natal_chart.py          # 本命盘引擎（17行星+25恒星+相位+宫位）
│   ├── progressions.py         # 推运引擎（Transits/Progressions/Solar Arc/Firdaria）
│   ├── rectification.py        # 生时校正引擎（4维评分+ASC约束）
│   ├── primary_directions.py   # 主方向引擎（1094条方向弧，含恒星）
│   ├── interactive.py          # 交互式问答模块
│   ├── main.py                 # 主程序入口
│   └── ephe/
│       └── sefstars.txt        # 恒星目录（下载自Swiss Ephemeris）
├── web/
│   ├── app.py                  # Flask Web应用
│   ├── geocoder.py             # 城市地理编码（100+城市）
│   ├── chart_svg.py            # SVG星盘可视化
│   └── templates/
│       └── index.html          # 前端页面
├── .workbuddy/
│   └── skills/
│       └── astro-rectifier/    # WorkBuddy AI Skill
│           ├── SKILL.md        # Skill定义（v3.0）
│           ├── runner.py       # 命令行运行器
│           └── run.sh          # 快速启动
├── 占星程序理论基础调研报告.md
├── 西方占星程序技术方案.md
└── requirements.txt
```

## 快速开始

### 安装

```bash
pip install -r requirements.txt
```

项目默认使用 `src/ephe/` 下的 1800-2399 区间 Swiss Ephemeris 文件：

- `sepl_18.se1`：主行星
- `semo_18.se1`：月亮
- `seas_18.se1`：小行星/扩展星体
- `sefstars.txt`：恒星目录

如果要使用外部星历目录，可设置 `ASTRO_EPHE_PATH=/path/to/ephe`。缺少 Swiss 文件时，程序会自动降级到 Moshier 核心星体模式。

### 命令行使用

```python
from src.natal_chart import create_chart

# 排盘
chart = create_chart(1989, 9, 13, 2, 4, 34.21, 114.58, timezone_offset=8.0)
print(chart.print_chart())
```

### 生时校正

```python
from src.rectification import RectificationEngine, LifeEvent, EventCategory
from datetime import datetime

events = [
    LifeEvent(datetime(2008, 9, 1), EventCategory.EDUCATION, '考上大学', 0.7),
    LifeEvent(datetime(2019, 9, 30), EventCategory.RELATIONSHIP, '领结婚证', 1.0),
]

engine = RectificationEngine(
    latitude=34.21, longitude=114.58, timezone_offset=8.0,
    scan_range_minutes=60, step_minutes=1,
    asc_sign_constraint='Cancer',  # 可选：ASC星座约束
)
result = engine.rectificate(datetime(1989, 9, 13, 3, 0), events)
print(f"Best time: {result.best_time.time}, Score: {result.best_time.total_score}, Confidence: {result.confidence}%")
```

### 主方向分析

```python
from src.primary_directions import PrimaryDirectionEngine, find_primary_direction_hits
from src.natal_chart import create_chart

chart = create_chart(1989, 9, 13, 2, 4, 34.21, 114.58, timezone_offset=8.0)
hits = find_primary_direction_hits(chart, event_age=30, orb_years=1.5)
for h in hits:
    print(f"{h['promissor']} {h['aspect']} {h['significator']} age={h['age']} weight={h['weight']}")
```

### Web应用

```bash
cd web && python app.py
# 访问 http://localhost:5000
```

## 校正算法精度

| 版本 | 星体数 | 评分维度 | 主方向 | ASC约束 |
|------|--------|---------|--------|---------|
| v2.0 | 15 | 3（行运+次限+太阳弧） | ❌ | ❌ |
| **v3.0** | **42**（17行星+25恒星） | **5**（+主方向+恒星加分） | ✅ 1094条/盘 | ✅ |

## AI Skill（WorkBuddy集成）

项目包含一个 WorkBuddy AI Skill（`astro-rectifier`），支持对话式生时校准：

1. 收集出生信息 → 自动排盘
2. 对话式校准 → 每次问一个问题，逐步收窄时间
3. 高概率事件验证 → 确认校准准确性
4. 回答特定问题 → 性格/事业/婚姻/财运等

## License

MIT

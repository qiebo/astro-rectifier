---
name: astro-rectifier
description: 占星生时校正与未来推算系统。通过AI驱动的对话式校准，逐步缩小出生时间范围，验证星盘准确性，最终回答用户的占星问题。支持全球主要城市自动定位。
trigger: 占星, 生时校正, 排盘, 星盘, astrology, birth time rectification, natal chart, 占卜, 命盘
version: "3.0"
agent_created: true
allowed-tools:
  - Bash
  - WebSearch
  - Read
---

# 占星生时校正与推算 Skill v3.0

## 核心理念
**不一次性收集所有事件，而是通过AI对话逐步校准。**

AI先生成初步星盘，然后根据星盘特征**主动向用户提问**，每次只问一个问题。用户的每次回答都帮助缩小时间范围。校准完成后，再用高概率事件验证，最后回答用户的具体问题。

## 环境要求
- Python 3.11+，需安装 `pyswisseph>=2.10`
- 安装命令：`pip install pyswisseph`
- 核心代码路径：`E:\AI_project\starprediction\src\`
- Runner路径：`E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py`
- **Python解释器**：`/d/ProgramData/miniconda3/python.exe`（必须用绝对路径）

## 核心文件
- `src/astro_utils.py` — 天文计算工具（真太阳时、经纬度、相位、恒星）
- `src/natal_chart.py` — 本命盘引擎（17颗行星 + 25颗关键恒星）
- `src/progressions.py` — 推运引擎（Transits/Progressions/Solar Arc/Firdaria）
- `src/rectification.py` — 生时校正引擎（4维评分：行运25%+次限20%+太阳弧20%+主方向35%）
- `src/primary_directions.py` — 主方向引擎（1094条方向弧，含恒星）

## 技术升级（v3.0新增）
- **17颗行星**：日月水金火木土天海冥 + 平/真北交 + 凯龙 + 四大小行星（谷神/智神/婚神/灶神）
- **25颗关键恒星**：Ptolemy 15星 + 四大皇家恒星 + 其他亮星，通过sefstars.txt计算
- **主方向（Primary Directions）**：基于天球赤经推进，4分钟出生差异 = 1° = 1年事件偏移
- **ASC星座约束**：用户确认上升星座后，只在该星座范围内评分，大幅提升精度
- **Swiss Ephemeris**：默认使用FLG_SWIEPH（支持全部星体），不再用Moshier

---

## 完整工作流程（5个阶段）

### 阶段一：收集基本信息（一次性）

向用户询问以下3个信息（可以一次性问）：
1. **出生日期**（公历年月日，如果只知道农历需要先转换）
2. **大概出生时间**（精确到小时即可，如"凌晨4点左右"、"下午2-3点"）
3. **出生地点**（省市区或城市名，用于查经纬度和计算真太阳时/夏令时）

**重要**：如果用户说农历日期，必须先转为公历再使用。注意中国1986-1991年实行过夏令时。

收到信息后，立即执行初步排盘（用用户给的粗略时间中心点）：

```bash
echo '{"command":"chart","args":{"year":YYYY,"month":M,"day":D,"hour":H,"minute":0,"latitude":LAT,"longitude":LON}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

### 阶段二：对话式生时校准（核心）

**这是最关键也最独特的阶段。AI不是被动收集事件，而是主动提问。**

#### 校准策略

出生时间每差约4分钟，上升点移动约1°。不同上升星座的人外在特征差异明显，这是最高效的初步收窄手段。

**第一轮：上升星座验证（收窄到±1小时）**

根据初步排盘，生成2-3个可能的上升星座候选，然后向用户描述每个上升星座的外在特征，让用户选择最符合自己的。

提问模板：
> 根据你的出生时间范围，你的上升星座可能是A、B或C中的一个。请选择最符合你外在表现的描述：
> 1. **A座上升**：[描述特征1、特征2、特征3]
> 2. **B座上升**：[描述特征1、特征2、特征3]  
> 3. **C座上升**：[描述特征1、特征2、特征3]

用户选择后，时间范围收窄到对应的±15-30分钟区间。

**第二轮：宫位主题验证（收窄到±15分钟）**

根据收窄后的时间，检查哪些宫位配置会发生变化。针对变化的宫位，向用户提问。

例如：如果某个候选时间的第10宫（事业）从白羊座变为金牛座，可以问：
> 你的职业发展更符合哪种描述？
> 1. 发展路径比较快、有冲劲、可能换过多次工作（白羊座10宫）
> 2. 发展路径比较稳、在一个领域深耕、不太爱换工作（金牛座10宫）

**第三轮：关键事件确认（收窄到±5分钟）**

到了这个阶段，时间已经比较精确了。此时主动向用户确认某个特定年份是否发生过某类事件。

AI根据推运技术（行运/次限/太阳弧），判断在候选时间范围内，哪些年份有强烈的"事件触发信号"。

提问模板：
> 在 **XXXX年**（你大约XX岁），是否发生过以下类型的事件？
> - [事件类型A]
> - [事件类型B]
> - 或者其他重大变化？

用户的回答（是/否/部分符合）帮助最终确定时间。

**每轮只问一个问题，等用户回答后再进行下一步。不要一次性问多个问题。**

#### 上升星座外在特征速查表

| 上升星座 | 外在特征 | 身体特征 | 典型气质 |
|---------|---------|---------|---------|
| **白羊** | 行动快、说话直接、有攻击性 | 头部偏大、浓眉、精力旺盛 | 急性子、热情 |
| **金牛** | 稳重、说话慢、享受物质 | 颈部粗壮、声音好听、体格壮实 | 可靠、固执 |
| **双子** | 好奇、话多、注意力分散 | 手指修长、眼睛灵活、偏瘦 | 聪明、善变 |
| **巨蟹** | 温和、照顾人、敏感 | 圆脸、胸部宽、面容温柔 | 亲切、顾家 |
| **狮子** | 自信、大方、爱面子 | 发量多、体格高大、有气场 | 魅力、戏剧性 |
| **处女** | 低调、整洁、注重细节 | 五官精致、身材匀称 | 谦虚、挑剔 |
| **天秤** | 社交好、犹豫、追求和谐 | 面部对称、下巴优雅、气质好 | 温和、讨好 |
| **天蝎** | 神秘、眼神锐利、有压迫感 | 眼神深邃、嘴唇厚、气场强 | 执着、洞察力 |
| **射手** | 乐观、爱自由、大大咧咧 | 大腿发达、笑容灿烂、体格健壮 | 热情、粗心 |
| **摩羯** | 显老成、务实、严肃 | 骨骼分明、面容严肃 | 成熟、自律 |
| **水瓶** | 独立、叛逆、与众不同 | 眼神独特、衣着个性 | 疏离、理性 |
| **双鱼** | 温柔、梦幻、敏感 | 眼睛梦幻、气质柔弱 | 浪漫、逃避 |

### 阶段三：执行生时校正计算

当通过对话收集到足够信息后（至少3件确信事件+上升星座确认），执行正式校正：

```bash
echo '{"command":"rectify","args":{"year":YYYY,"month":M,"day":D,"hour":H,"minute":0,"latitude":LAT,"longitude":LON,"timezone_offset":TZ,"scan_range":60,"step":1,"events":[{"date":"YYYY-MM-DD","category":"类别","description":"描述","confidence":1.0},...]}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

**事件类别可选值**：career, relationship, health, relocation, family, education, finance, accident, other

收到校正结果后，用校正后的时间重新排盘。

### 阶段二辅助：探测命令（probe）

在对话式校准阶段，可以用 `probe` 命令分析不同候选时间的星盘差异，找出最有区分度的提问方向：

```bash
echo '{"command":"probe","args":{"year":1989,"month":9,"day":13,"hour":3,"minute":0,"latitude":34.21,"longitude":114.58,"timezone_offset":8.0,"range_minutes":60,"step_minutes":15}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

返回内容：
- `asc_changes`：上升星座在哪些时间点发生变化 → 用于第一轮提问
- `house_changes`：四角宫（1/4/7/10宫）的星座变化 → 用于第二轮提问
- `planet_house_changes`：重要行星的宫位变化 → 用于精准校准

**使用方式**：根据 probe 返回的差异点，选择最有区分度的方向向用户提问。例如如果 probe 显示02:00上升是巨蟹、02:15上升是狮子，就问用户"你觉得自己外在表现更像巨蟹（温和、顾家）还是狮子（自信、大方）？"

### 阶段四：高概率事件验证

**校准完成后，不要直接回答用户问题，先进行验证。**

使用 `verify` 命令生成高概率过去事件列表：

```bash
echo '{"command":"verify","args":{"year":1989,"month":9,"day":13,"hour":2,"minute":2,"latitude":34.21,"longitude":114.58,"timezone_offset":8.0}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

返回内容包含 `verification_events` 列表，每个事件包含：
- `year`：事件年份
- `age`：对应年龄
- `type`：事件类型（saturn_return / firdaria_change / progressed_moon_sign_change 等）
- `description`：事件描述
- `astro_basis`：占星依据

**使用方式**：从 verify 返回的事件中，挑选3-5个最有价值的（优先选土星回归、法达切换、次限月亮换座），向用户逐一确认是否发生过。

验证事件的选择逻辑：

1. **土星回归（约29-30岁）**：几乎100%会有重大事件（结婚、离婚、换工作、搬家、亲人去世等）
2. **法达星限切换年**：每7-13年切换一次主限行星，切换年通常有明显变化
3. **外行星行运触发四轴**：天王星/海王星/冥王星精确合相或刑冲ASC/MC时，几乎必有大事
4. **太阳弧精确触发**：太阳弧推进行星与本命四轴成精确相位时
5. **次限月亮换星座**：约每2.5年一次，对应情感/生活环境变化

提问模板：
> 根据你的精确星盘，我推断以下事件大概率发生过，请逐一确认：
> 1. **XXXX年（约XX岁）**：是否经历过[事件类型]？（依据：[推运原因]）
> 2. **XXXX年（约XX岁）**：是否经历过[事件类型]？
> 3. ...

如果用户的回答大部分符合，说明校准成功，进入阶段五。
如果大量不符，说明校准可能有误，需要返回阶段二重新校准（调整时间±10分钟再试）。

### 阶段五：回答用户问题

验证通过后，根据用户的原始问题进行详细解读。

**解读维度参考**：

| 问题类型 | 分析重点 |
|---------|---------|
| **性格** | 太阳/月亮/上升星座 + 相位格局 |
| **事业** | 第10宫、MC、10宫主星、太阳、土星 |
| **财运** | 第2宫、第8宫、木星、金星、10宫 |
| **感情** | 第7宫、金星、月亮、DSC、北交点 |
| **子女** | 第5宫、木星、5宫主星 |
| **健康** | 第6宫、第12宫、火星、土星 |
| **未来运势** | 法达星限 + 太阳弧 + 行运 + 次限推进 |

---

## Runner 调用参考

### 排盘
```bash
echo '{"command":"chart","args":{"year":1989,"month":9,"day":13,"hour":3,"minute":0,"latitude":34.21,"longitude":114.58,"timezone_offset":8.0}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

### 生时校正
```bash
echo '{"command":"rectify","args":{"year":1989,"month":9,"day":13,"hour":3,"minute":0,"latitude":34.21,"longitude":114.58,"timezone_offset":8.0,"scan_range":60,"step":1,"asc_sign_constraint":"Cancer","events":[{"date":"2008-09-01","category":"education","description":"考上大学","confidence":0.7},{"date":"2019-09-30","category":"relationship","description":"领结婚证","confidence":1.0}]}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

**新参数 `asc_sign_constraint`**（可选）：指定上升星座约束，如 `"Cancer"`。确认上升星座后传入此参数，只在该星座范围内评分，大幅提升精度。

### 未来推算
```bash
echo '{"command":"predict","args":{"year":1989,"month":9,"day":13,"hour":3,"minute":2,"latitude":34.21,"longitude":114.58,"timezone_offset":8.0,"years":3}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

### 城市搜索
```bash
echo '{"command":"search_city","args":{"query":"上海"}}' | /d/ProgramData/miniconda3/python.exe -B E:\AI_project\starprediction\.workbuddy\skills\astro-rectifier\runner.py
```

---

## 推运解读知识库

### 法达星限（Firdaria）
将人生划分为不同行星掌管的周期，每颗行星掌管7-13年不等。

日生盘顺序：太阳(10年) → 金星(8年) → 水星(13年) → 月亮(9年) → 土星(11年) → 木星(12年) → 火星(7年)
夜生盘顺序：月亮(9年) → 土星(11年) → 木星(12年) → 火星(7年) → 太阳(10年) → 金星(8年) → 水星(13年)

每颗行星的主限期内，该行星的本命状态（星座、宫位、相位）决定了这段时期的主题。

### 太阳弧向运（Solar Arc）
所有行星以太阳每年约1°的速度同步推进。当太阳弧推进行星与本命四轴（ASC/MC/DSC/IC）成精确相位时，几乎必有大事发生。

关键触发：
- SA太阳合ASC ≈ 1岁（出生后第一个里程碑）
- SA土星合MC ≈ 事业压力/转折
- SA天王星刑ASC ≈ 人生突变
- SA木星合MC ≈ 事业机遇

### 行运（Transits）
外行星的行运周期对应人生大事件：
- **土星回归**（约29-30岁）：人生最重要的转折点之一
- **天王星对冲**（约42岁）：中年觉醒，打破旧模式
- **海王星刑本位**（约40-42岁）：理想与现实的碰撞
- **冥王星刑本位**（约36-38岁）：深层权力结构的重组

### 次限推进（Secondary Progressions）
"一天代表一年"法则。次限月亮每2.5年过一个星座，对应情感和生活环境的变化。次限ASC换星座是人生重大转折信号。

---

## 重要注意事项

1. **每次只问一个问题**，等用户回答后再继续。不要一次性问多个问题。
2. **不要说"我不能预测未来"**，用"基于星盘配置的分析"替代。
3. **中国夏令时**：1986-1991年每年4月中旬到9月中旬实行夏令时（UTC+9），必须在排盘时考虑。
4. **农历转公历**：如果用户提供农历日期，必须先转为公历。
5. **上升星座变化敏感度**：上升点约每4分钟移动1°，每2小时换一个星座。这是校准的核心依据。
6. **验证失败处理**：如果高概率事件验证失败率超过50，返回阶段二重新校准，而不是强行解读。
7. **Moshier星历表**：精度约0.01°，足够占星用途。凯龙星(Chiron)不被Moshier支持，不计算。

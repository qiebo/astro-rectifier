"""
交互式问答校准模块
负责与用户交互，引导用户输入出生信息、人生事件，进行生时校准
"""

from datetime import datetime
from typing import List, Optional, Tuple

from natal_chart import create_chart, NatalChart
from rectification import (
    RectificationEngine, LifeEvent, EventCategory,
    RectificationResult
)
from progressions import ProgressionEngine


# ============================================================================
# ASC特征数据库：用于通过性格特征初步收窄时间范围
# ============================================================================

ASC_TRAITS = {
    'Aries': {
        'traits': ['行动力强', '冲动', '直率', '领导力', '急性子'],
        'appearance': ['头部较大', '浓眉', '精力旺盛的样子'],
    },
    'Taurus': {
        'traits': ['稳重', '固执', '享受物质', '慢性子', '可靠'],
        'appearance': ['颈部较粗', '声音好听', '体格壮实'],
    },
    'Gemini': {
        'traits': ['好奇心强', '话多', '注意力分散', '聪明', '灵活'],
        'appearance': ['手指修长', '眼睛灵活', '身材偏瘦'],
    },
    'Cancer': {
        'traits': ['敏感', '顾家', '情绪化', '记忆力好', '照顾人'],
        'appearance': ['圆脸', '胸部较宽', '温和的面容'],
    },
    'Leo': {
        'traits': ['自信', '爱面子', '大方', '戏剧性', '有魅力'],
        'appearance': ['发量较多', '体格高大', '光芒四射'],
    },
    'Virgo': {
        'traits': ['追求完美', '挑剔', '分析力强', '谦虚', '注重细节'],
        'appearance': ['五官精致', '身材匀称', '干净整洁'],
    },
    'Libra': {
        'traits': ['社交能力强', '犹豫不决', '追求和谐', '审美好', '讨好型'],
        'appearance': ['面部对称', '下巴优雅', '气质好'],
    },
    'Scorpio': {
        'traits': ['洞察力强', '记仇', '执着', '神秘', '意志力强'],
        'appearance': ['眼神锐利', '嘴唇较厚', '气场强大'],
    },
    'Sagittarius': {
        'traits': ['乐观', '爱自由', '直率', '粗心', '爱运动'],
        'appearance': ['大腿发达', '笑容灿烂', '体格健壮'],
    },
    'Capricorn': {
        'traits': ['务实', '有野心', '悲观', '自律', '早熟'],
        'appearance': ['骨骼分明', '显老成', '严肃面容'],
    },
    'Aquarius': {
        'traits': ['独立', '叛逆', '理性', '理想主义', '疏离'],
        'appearance': ['眼神独特', '衣着个性', '与众不同'],
    },
    'Pisces': {
        'traits': ['敏感', '富有同情心', '逃避现实', '直觉强', '爱幻想'],
        'appearance': ['眼睛梦幻', '脚部好看', '气质柔弱'],
    },
}

# 每颗行星的经典问题（用于验证星盘特征）
PLANET_QUESTIONS = {
    'Sun': {
        'question': '你认为自己最大的人格特质是什么？',
        'options': [
            '有主见、有领导力',
            '稳重、有耐心',
            '聪明、善变',
            '敏感、顾家',
            '自信、爱面子',
            '细致、追求完美',
            '社交能力强、追求和谐',
            '洞察力强、执着',
        ],
    },
    'Moon': {
        'question': '在情绪低落时，你通常会怎么做？',
        'options': [
            '独自待着，需要安静空间',
            '找朋友倾诉',
            '用忙碌转移注意力',
            '沉浸在回忆中',
            '通过运动发泄',
        ],
    },
    'Mercury': {
        'question': '你的思维和沟通风格更接近哪种？',
        'options': [
            '逻辑严密、喜欢分析',
            '直觉型、跳跃性思维',
            '注重事实和数据',
            '富有想象力、爱讲故事',
        ],
    },
    'Venus': {
        'question': '在感情关系中，你更看重什么？',
        'options': [
            '激情和深度连接',
            '稳定和安全感',
            '自由和空间',
            '浪漫和仪式感',
            '智识上的共鸣',
        ],
    },
    'Mars': {
        'question': '面对冲突时，你的第一反应是？',
        'options': [
            '直接对抗，毫不退缩',
            '先冷静分析再行动',
            '回避冲突，事后处理',
            '用魅力化解',
        ],
    },
    'Saturn': {
        'question': '你人生中最大的限制或恐惧是什么？',
        'options': [
            '失败和不被认可',
            '贫穷和物质匮乏',
            '孤独和失去关系',
            '失去自由',
            '健康问题',
        ],
    },
}

# 人生阶段关键问题
LIFE_STAGE_QUESTIONS = [
    {
        'stage': 'childhood',
        'question': '你的童年/青少年时期（18岁前）的家庭环境如何？',
        'options': [
            '家庭稳定，父母关系好',
            '父母经常争吵或离异',
            '家庭经济困难',
            '经常搬家或转学',
            '被过度保护',
        ],
    },
    {
        'stage': 'career',
        'question': '你的职业发展路径是怎样的？',
        'options': [
            '早年就找到方向，稳步上升',
            '多次跳槽/转行',
            '创业或自由职业',
            '在体制内稳定发展',
            '目前仍在探索',
        ],
    },
    {
        'stage': 'relationship',
        'question': '你的感情经历大致如何？',
        'options': [
            '早婚，关系稳定',
            '晚婚，经历较多感情',
            '目前单身',
            '有过多段深刻关系',
        ],
    },
    {
        'stage': 'relocation',
        'question': '你是否有过重大搬迁/移民经历？',
        'options': [
            '一直在家乡',
            '搬到另一个城市',
            '搬到另一个国家',
            '多次搬迁',
        ],
    },
]


# ============================================================================
# 交互式问答引擎
# ============================================================================

class InteractiveSession:
    """交互式占星问答会话"""

    def __init__(
        self,
        latitude: float,
        longitude: float,
        timezone_offset: float = 8.0,
        house_system: str = 'Placidus',
    ):
        self.latitude = latitude
        self.longitude = longitude
        self.timezone_offset = timezone_offset
        self.house_system = house_system
        self.rough_time: Optional[datetime] = None
        self.events: List[LifeEvent] = []
        self.traits_answers: dict = {}
        self.rectification_result: Optional[RectificationResult] = None
        self.natal_chart: Optional[NatalChart] = None

    def run_full_session(self):
        """运行完整的交互式会话"""
        self._collect_basic_info()
        self._collect_traits()
        self._collect_life_events()
        self._run_rectification()
        self._show_results()

    def _collect_basic_info(self):
        """第一阶段：收集基本信息"""
        print("\n" + "=" * 60)
        print("    ✦  ASTROLOGICAL BIRTH TIME RECTIFICATION  ✦")
        print("=" * 60)
        print("\n欢迎使用占星生时校正系统。")
        print("本系统将通过你的人生经历来反推最精确的出生时间。\n")

        print("请输入你的出生信息：")
        year = int(input("  出生年份: "))
        month = int(input("  出生月份 (1-12): "))
        day = int(input("  出生日期 (1-31): "))
        hour = int(input("  大概出生时辰 (0-23): "))
        minute = int(input("  大概出生分钟 (0-59): "))

        self.rough_time = datetime(year, month, day, hour, minute)
        print(f"\n  → 记录: {self.rough_time.strftime('%Y-%m-%d %H:%M')}")

    def _collect_traits(self):
        """第二阶段：收集性格特征（用于初步验证）"""
        print("\n" + "-" * 60)
        print("  第一步：性格特征验证")
        print("  请回答以下问题，帮助初步验证上升星座：")
        print("-" * 60)

        # 问3个核心问题
        for key, qa in PLANET_QUESTIONS.items():
            print(f"\n{qa['question']}")
            for i, opt in enumerate(qa['options'], 1):
                print(f"  {i}. {opt}")

            try:
                ans = int(input("请选择 (输入数字): "))
                self.traits_answers[key] = qa['options'][ans - 1] if 1 <= ans <= len(qa['options']) else None
            except (ValueError, IndexError):
                self.traits_answers[key] = None

        # 人生阶段问题
        print("\n" + "-" * 60)
        print("  第二步：人生阶段概览")
        print("-" * 60)

        for qa in LIFE_STAGE_QUESTIONS:
            print(f"\n{qa['question']}")
            for i, opt in enumerate(qa['options'], 1):
                print(f"  {i}. {opt}")

            try:
                ans = int(input("请选择 (输入数字): "))
                self.traits_answers[qa['stage']] = qa['options'][ans - 1] if 1 <= ans <= len(qa['options']) else None
            except (ValueError, IndexError):
                self.traits_answers[qa['stage']] = None

    def _collect_life_events(self):
        """第三阶段：收集人生大事"""
        print("\n" + "-" * 60)
        print("  第三步：人生大事录入")
        print("  请提供至少3件你确信日期的人生大事。")
        print("  事件越多、越准确，校正结果越精确。")
        print("-" * 60)

        category_map = {
            '1': EventCategory.CAREER,
            '2': EventCategory.RELATIONSHIP,
            '3': EventCategory.HEALTH,
            '4': EventCategory.RELOCATION,
            '5': EventCategory.FAMILY,
            '6': EventCategory.EDUCATION,
            '7': EventCategory.FINANCE,
            '8': EventCategory.ACCIDENT,
            '9': EventCategory.OTHER,
        }

        while True:
            print(f"\n--- 事件 #{len(self.events) + 1} ---")
            print("事件类型:")
            print("  1. 事业   2. 感情   3. 健康   4. 搬迁")
            print("  5. 家庭   6. 学业   7. 财务   8. 意外   9. 其他")

            cat_input = input("选择类型 (1-9, 或 q 结束): ").strip()
            if cat_input.lower() == 'q':
                if len(self.events) < 3:
                    print("  ⚠ 至少需要3个事件才能进行校正。")
                    continue
                break

            cat = category_map.get(cat_input, EventCategory.OTHER)

            try:
                y = int(input("  事件年份: "))
                m = int(input("  事件月份 (1-12): "))
                d = int(input("  事件日期 (1-31): "))
                desc = input("  事件简述: ").strip()
                conf = input("  日期确信度 (1-5, 5=非常确定): ").strip()
                conf_val = min(max(int(conf), 1), 5) / 5.0

                event = LifeEvent(
                    date=datetime(y, m, d),
                    category=cat,
                    description=desc,
                    confidence=conf_val,
                )
                self.events.append(event)
                print(f"  ✓ 已添加: {event}")

            except (ValueError, IndexError) as e:
                print(f"  ✗ 输入错误: {e}")

        print(f"\n  共录入 {len(self.events)} 个人生事件。")

    def _run_rectification(self):
        """第四阶段：执行生时校正"""
        print("\n" + "-" * 60)
        print("  正在执行生时校正（全谱扫描）...")
        print("-" * 60)

        engine = RectificationEngine(
            latitude=self.latitude,
            longitude=self.longitude,
            timezone_offset=self.timezone_offset,
            house_system=self.house_system,
            scan_range_minutes=120,  # ±2小时
            step_minutes=1,          # 1分钟精度
        )

        self.rectification_result = engine.rectificate(
            self.rough_time, self.events, verbose=True
        )

    def _show_results(self):
        """第五阶段：展示结果"""
        result = self.rectification_result
        if not result:
            print("  校正失败：没有结果。")
            return

        print("\n" + result.print_report())

        # 生成校正后的本命盘
        best = result.best_time.time
        print(f"\n正在生成校正后 ({best.strftime('%H:%M')}) 的本命盘...")

        self.natal_chart = create_chart(
            year=best.year, month=best.month, day=best.day,
            hour=best.hour, minute=best.minute,
            latitude=self.latitude, longitude=self.longitude,
            timezone_offset=self.timezone_offset,
            house_system=self.house_system,
        )

        print(self.natal_chart.print_chart())

        # 未来推算
        print("\n" + "-" * 60)
        print("  未来推算预览")
        print("-" * 60)

        prog_engine = ProgressionEngine(self.natal_chart)

        current_year = datetime.now().year
        print(f"\n  推算未来5年 ({current_year}-{current_year + 4}):")
        for year in range(current_year, current_year + 5):
            report = prog_engine.generate_prediction_report(
                datetime(year, 1, 1),
                include_transits=True,
                include_progressions=False,
                include_solar_arc=True,
                include_firdaria=True,
            )
            # 只提取关键信息
            lines = report.split('\n')
            key_lines = [l for l in lines if any(kw in l for kw in
                         ['法达', '主限', '子限', '太阳弧', '触发', 'Conjunction MC', 'Conjunction ASC'])]
            if key_lines:
                print(f"\n  {year}:")
                for kl in key_lines[:4]:
                    print(f"    {kl.strip()}")

        print("\n" + "=" * 60)
        print("  校正完成！以上为你的精确出生时间和基础星盘分析。")
        print("=" * 60)


# ============================================================================
# 批量运行接口（非交互式，供测试或API调用）
# ============================================================================

def batch_rectify(
    year: int, month: int, day: int,
    rough_hour: int, rough_minute: int,
    latitude: float, longitude: float,
    timezone_offset: float = 8.0,
    events: List[LifeEvent] = None,
    scan_range: int = 120,
) -> Tuple[RectificationResult, NatalChart]:
    """
    批量校正接口（非交互式）

    Returns:
        (rectification_result, natal_chart)
    """
    rough_time = datetime(year, month, day, rough_hour, rough_minute)

    engine = RectificationEngine(
        latitude=latitude,
        longitude=longitude,
        timezone_offset=timezone_offset,
        scan_range_minutes=scan_range,
        step_minutes=1,
    )

    result = engine.rectificate(rough_time, events or [])

    # 生成校正后的本命盘
    best = result.best_time.time
    chart = create_chart(
        year=best.year, month=best.month, day=best.day,
        hour=best.hour, minute=best.minute,
        latitude=latitude, longitude=longitude,
        timezone_offset=timezone_offset,
    )

    return result, chart

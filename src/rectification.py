"""
生时校正引擎模块（Birth Time Rectification）

核心算法：全谱扫描 + 多推运融合 + 加权评分
在假定的时间范围内逐分钟生成星盘，通过人生事件反推精确出生时间。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any
from datetime import datetime, timedelta
from enum import Enum

import swisseph as swe

from astro_utils import angular_distance, ASPECT_NAMES, ASPECT_ORBS, longitude_to_sign, FIXED_STAR_CONJUNCTION_ORB
from natal_chart import NatalChart, Planet, NatalChartEngine
from progressions import ProgressionEngine
from primary_directions import PrimaryDirectionEngine


# ============================================================================
# 事件类型定义
# ============================================================================

class EventCategory(Enum):
    """人生事件分类"""
    CAREER = "career"
    RELATIONSHIP = "relationship"
    HEALTH = "health"
    RELOCATION = "relocation"
    FAMILY = "family"
    EDUCATION = "education"
    FINANCE = "finance"
    ACCIDENT = "accident"
    SPIRITUAL = "spiritual"
    OTHER = "other"


@dataclass
class LifeEvent:
    """人生大事"""
    date: datetime            # 事件发生日期
    category: EventCategory   # 事件分类
    description: str          # 事件描述
    confidence: float = 1.0   # 用户对该事件日期的确信度 (0-1)

    def __repr__(self) -> str:
        return f"{self.date.strftime('%Y-%m-%d')} [{self.category.value}] {self.description}"


# ============================================================================
# 事件-占星关联规则
# ============================================================================

# 每类事件对应的敏感行星/点位和相位
EVENT_ASTROLOGY_RULES = {
    EventCategory.CAREER: {
        'points': ['MC', 'Saturn', 'Jupiter', 'Sun', 'Mars'],
        'houses': [10, 6, 2],
        'aspects': ['Conjunction', 'Trine', 'Sextile', 'Square'],
        'transit_planets': ['Jupiter', 'Saturn', 'Uranus', 'Pluto'],
        'weight': 1.0,
    },
    EventCategory.RELATIONSHIP: {
        'points': ['Venus', 'Jupiter', 'DSC', 'Moon', 'Mars'],
        'houses': [7, 5],
        'aspects': ['Conjunction', 'Trine', 'Opposition'],
        'transit_planets': ['Jupiter', 'Venus', 'Uranus', 'Neptune'],
        'weight': 1.2,
    },
    EventCategory.HEALTH: {
        'points': ['Saturn', 'Mars', 'Sun', 'Moon', 'Asc'],
        'houses': [1, 6, 8, 12],
        'aspects': ['Conjunction', 'Square', 'Opposition'],
        'transit_planets': ['Saturn', 'Mars', 'Uranus', 'Pluto'],
        'weight': 1.0,
    },
    EventCategory.RELOCATION: {
        'points': ['Moon', 'Uranus', 'Jupiter', 'MC', 'Asc'],
        'houses': [4, 9, 12],
        'aspects': ['Conjunction', 'Trine', 'Square'],
        'transit_planets': ['Jupiter', 'Uranus', 'Saturn'],
        'weight': 0.9,
    },
    EventCategory.FAMILY: {
        'points': ['Moon', 'Cancer', 'Saturn', 'Jupiter', 'Venus'],
        'houses': [4, 10],
        'aspects': ['Conjunction', 'Trine', 'Opposition'],
        'transit_planets': ['Jupiter', 'Saturn', 'Uranus'],
        'weight': 0.8,
    },
    EventCategory.EDUCATION: {
        'points': ['Mercury', 'Jupiter', 'Saturn', 'Sun'],
        'houses': [3, 9],
        'aspects': ['Conjunction', 'Trine', 'Sextile'],
        'transit_planets': ['Jupiter', 'Saturn', 'Uranus'],
        'weight': 0.7,
    },
    EventCategory.FINANCE: {
        'points': ['Jupiter', 'Venus', 'Saturn', 'Pluto', 'MC'],
        'houses': [2, 8, 10],
        'aspects': ['Conjunction', 'Trine', 'Sextile'],
        'transit_planets': ['Jupiter', 'Saturn', 'Pluto'],
        'weight': 0.9,
    },
    EventCategory.ACCIDENT: {
        'points': ['Mars', 'Uranus', 'Saturn', 'Pluto', 'Asc'],
        'houses': [1, 6, 8, 12],
        'aspects': ['Conjunction', 'Square', 'Opposition'],
        'transit_planets': ['Mars', 'Uranus', 'Saturn', 'Pluto'],
        'weight': 1.1,
    },
}


# ============================================================================
# 评分结果数据类
# ============================================================================

@dataclass
class CandidateTime:
    """候选出生时间"""
    time: datetime            # 候选时间
    total_score: float        # 总评分
    event_scores: Dict[str, float] = field(default_factory=dict)  # 每个事件的得分
    details: List[str] = field(default_factory=list)  # 支持证据

    def __repr__(self) -> str:
        return f"{self.time.strftime('%H:%M')} | Score: {self.total_score:.2f}"


@dataclass
class RectificationResult:
    """生时校正结果"""
    best_time: CandidateTime           # 最佳时间
    top_candidates: List[CandidateTime]  # 前N个候选
    confidence: float                  # 整体置信度 (0-100%)
    rough_time: datetime               # 用户输入的粗略时间
    scan_range: int                    # 扫描范围（分钟）
    events_used: List[LifeEvent]       # 使用的事件
    warnings: List[str] = field(default_factory=list)

    def print_report(self) -> str:
        """生成校正报告"""
        lines = []
        lines.append("=" * 70)
        lines.append("           BIRTH TIME RECTIFICATION REPORT")
        lines.append("=" * 70)
        lines.append(f"\n  Original Time:    {self.rough_time.strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"  Scan Range:       ±{self.scan_range} minutes")
        lines.append(f"  Events Used:      {len(self.events_used)}")
        lines.append(f"\n  BEST CANDIDATE:")
        lines.append(f"    Time:           {self.best_time.time.strftime('%H:%M:%S')}")
        lines.append(f"    Total Score:    {self.best_time.total_score:.2f}")
        lines.append(f"    Confidence:     {self.confidence:.1f}%")

        if len(self.top_candidates) > 1:
            lines.append(f"\n  TOP {len(self.top_candidates)} CANDIDATES:")
            for i, cand in enumerate(self.top_candidates[:5], 1):
                lines.append(f"    #{i} {cand.time.strftime('%H:%M:%S')} | Score: {cand.total_score:.2f}")

        if self.best_time.details:
            lines.append(f"\n  SUPPORTING EVIDENCE:")
            for detail in self.best_time.details[:10]:
                lines.append(f"    • {detail}")

        if self.warnings:
            lines.append(f"\n  WARNINGS:")
            for w in self.warnings:
                lines.append(f"    ! {w}")

        lines.append("=" * 70)
        return "\n".join(lines)


# ============================================================================
# 生时校正引擎
# ============================================================================

class RectificationEngine:
    """生时校正引擎"""

    def __init__(
        self,
        latitude: float,
        longitude: float,
        timezone_offset: float = 8.0,
        timezone_name: str = None,
        house_system: str = 'Placidus',
        scan_range_minutes: int = 120,
        step_minutes: int = 1,
        asc_sign_constraint: str = None,
    ):
        """
        Args:
            latitude: 出生地点纬度
            longitude: 出生地点经度
            timezone_offset: 时区偏移（小时）
            house_system: 宫位系统
            scan_range_minutes: 扫描范围（±分钟）
            step_minutes: 扫描步长（分钟）
            asc_sign_constraint: 上升星座约束（如 'Cancer'），只在该星座范围内评分
        """
        self.latitude = latitude
        self.longitude = longitude
        self.timezone_offset = timezone_offset
        self.timezone_name = timezone_name
        self.house_system = house_system
        self.scan_range = scan_range_minutes
        self.step = step_minutes
        self.asc_sign_constraint = asc_sign_constraint
        self.chart_engine = NatalChartEngine(house_system=house_system)

    def rectificate(
        self,
        rough_time: datetime,
        events: List[LifeEvent],
        verbose: bool = False
    ) -> RectificationResult:
        """
        执行生时校正

        Args:
            rough_time: 用户提供的粗略出生时间（本地时间）
            events: 已知的人生大事列表
            verbose: 是否打印中间过程

        Returns:
            RectificationResult 对象
        """
        if not events:
            return RectificationResult(
                best_time=CandidateTime(rough_time, 0),
                top_candidates=[],
                confidence=0,
                rough_time=rough_time,
                scan_range=self.scan_range,
                events_used=[],
                warnings=["No life events provided. Rectification requires at least 3-5 events."]
            )

        # 1. 执行全谱扫描
        candidates = self._full_spectrum_scan(rough_time, events, verbose)

        # 2. 排序并选择最佳候选
        candidates.sort(key=lambda c: c.total_score, reverse=True)
        best = candidates[0] if candidates else CandidateTime(rough_time, 0)
        top3 = candidates[:3]

        # 3. 计算置信度
        confidence = self._calculate_confidence(best, candidates, events)

        # 4. 生成支持证据详情
        best.details = self._generate_evidence(best.time, events)

        # 5. 检查警告
        warnings = self._generate_warnings(best, candidates, events)

        return RectificationResult(
            best_time=best,
            top_candidates=top3,
            confidence=confidence,
            rough_time=rough_time,
            scan_range=self.scan_range,
            events_used=events,
            warnings=warnings,
        )

    def _full_spectrum_scan(
        self,
        rough_time: datetime,
        events: List[LifeEvent],
        verbose: bool
    ) -> List[CandidateTime]:
        """全谱扫描：在指定范围内逐分钟测试"""
        candidates = []

        if verbose:
            print(f"Scanning {self.scan_range * 2 // self.step + 1} candidate times...")

        for offset in range(-self.scan_range, self.scan_range + 1, self.step):
            candidate_time = rough_time + timedelta(minutes=offset)

            # 转换为UTC
            utc_time = candidate_time - timedelta(hours=self.timezone_offset)

            # 生成本命盘
            chart = self.chart_engine.compute(
                utc_time,
                self.latitude,
                self.longitude,
                original_dt=candidate_time,
                timezone_offset=self.timezone_offset,
                timezone_name=self.timezone_name,
            )

            # 如果有ASC星座约束，跳过不符合的候选时间
            if self.asc_sign_constraint and chart.asc_sign != self.asc_sign_constraint:
                continue

            # 计算该候选时间对所有事件的匹配得分
            total_score, event_scores = self._score_candidate(chart, events)

            candidates.append(CandidateTime(
                time=candidate_time,
                total_score=total_score,
                event_scores=event_scores,
            ))

        return candidates

    def _score_candidate(
        self,
        chart: NatalChart,
        events: List[LifeEvent]
    ) -> Tuple[float, Dict[str, float]]:
        """
        对单个候选时间进行评分

        综合四种推运技术的匹配度：
        1. 行运 (Transits) - 25%
        2. 次限推进 (Progressions) - 20%
        3. 太阳弧 (Solar Arc) - 20%
        4. 主方向 (Primary Directions) - 35%
        """
        total_score = 0.0
        event_scores = {}
        prog_engine = ProgressionEngine(chart)

        # 构建主方向引擎
        axes = {}
        if chart.asc: axes['Asc'] = chart.asc
        if chart.mc: axes['MC'] = chart.mc
        if chart.dsc: axes['DSC'] = chart.dsc
        if chart.ic: axes['IC'] = chart.ic

        pd_engine = PrimaryDirectionEngine(
            natal_jd=chart.julian_day,
            natal_planets=chart.planets,
            natal_axes=axes,
            latitude=chart.latitude,
            key='ptolemy',
        )

        for event in events:
            score = 0.0
            rules = EVENT_ASTROLOGY_RULES.get(event.category, {})
            weight = rules.get('weight', 1.0)

            # 计算事件年龄（出生到事件的年数）
            age_days = (event.date - chart.original_datetime).days
            event_age = age_days / 365.25

            # 1. 行运评分（权重 25%）
            transit_score = self._score_transits(prog_engine, event, rules)
            score += transit_score * 0.25

            # 2. 次限推进评分（权重 20%）
            prog_score = self._score_progressions(prog_engine, event, rules)
            score += prog_score * 0.20

            # 3. 太阳弧评分（权重 20%）
            solar_arc_score = self._score_solar_arc(prog_engine, event, rules)
            score += solar_arc_score * 0.20

            # 4. 主方向评分（权重 35%）
            pd_score = self._score_primary_directions(pd_engine, event_age, rules)
            score += pd_score * 0.35

            # 5. 乘以事件分类权重和用户确信度
            final_score = score * weight * event.confidence
            event_scores[event.description] = final_score
            total_score += final_score

        # 恒星合轴是本命盘特征，不是事件证据；只作为一次性轻量 tie-breaker。
        total_score += self._score_fixed_star_bonus(chart)

        return total_score, event_scores

    def _score_transits(
        self,
        engine: ProgressionEngine,
        event: LifeEvent,
        rules: Dict[str, Any]
    ) -> float:
        """评分：行运与本命盘的匹配度"""
        score = 0.0
        transit_planets = rules.get('transit_planets', [])
        target_points = rules.get('points', [])
        target_houses = rules.get('houses', [])
        aspect_types = rules.get('aspects', [])

        # 计算事件发生日的行运
        transits = engine.compute_transits(event.date, orb=3.0)

        for t in transits:
            # 检查行运行星是否在目标列表中
            if t.transit_planet not in transit_planets:
                continue

            # 检查本命点是否在目标列表中
            if t.natal_planet not in target_points:
                continue

            # 检查相位类型
            if t.aspect_type not in aspect_types:
                continue

            # 高权重：outer planets 合相四轴
            if t.natal_planet in ['Asc', 'MC', 'DSC', 'IC'] and t.transit_planet in ['Uranus', 'Pluto', 'Saturn']:
                score += 10.0 * (1 - t.orb / 3.0)
            else:
                score += 5.0 * (1 - t.orb / 3.0)

        return score

    def _score_progressions(
        self,
        engine: ProgressionEngine,
        event: LifeEvent,
        rules: Dict[str, Any]
    ) -> float:
        """评分：次限推进与本命盘的匹配度"""
        score = 0.0
        target_points = rules.get('points', [])

        prog = engine.compute_progressions(event.date)

        # 检查推进行星是否与本命敏感点形成相位
        for prog_name, prog_p in prog.planets.items():
            if prog_name not in target_points:
                continue

            for natal_name, natal_p in engine.natal.planets.items():
                if natal_name not in target_points:
                    continue

                dist = angular_distance(prog_p.longitude, natal_p.longitude)
                for angle, aspect_name in ASPECT_NAMES.items():
                    orb = ASPECT_ORBS.get(aspect_name, 2.0)
                    if abs(dist - angle) <= orb:
                        # 次限月亮特别关注
                        if prog_name == 'Moon':
                            score += 8.0 * (1 - abs(dist - angle) / orb)
                        else:
                            score += 4.0 * (1 - abs(dist - angle) / orb)

        # 检查推进ASC/MC是否变化星座或宫位
        if prog.asc and engine.natal.asc:
            old_sign = engine.natal.asc.sign
            new_sign = prog.asc.sign
            if old_sign != new_sign:
                score += 15.0  # ASC换星座是重大人生转折

        return score

    def _score_solar_arc(
        self,
        engine: ProgressionEngine,
        event: LifeEvent,
        rules: Dict[str, Any]
    ) -> float:
        """评分：太阳弧与本命盘的匹配度"""
        score = 0.0
        target_points = rules.get('points', [])

        hits = engine.find_solar_arc_hits(event.date, orb=1.5)

        for hit in hits:
            # 解析太阳弧行星名 (e.g., "Sun(SA)")
            sa_planet = hit.planet1.replace("(SA)", "").strip()
            natal_point = hit.planet2

            # 检查太阳弧行星和目标点是否在规则中
            if sa_planet in target_points or natal_point in target_points:
                # 合相四轴是高权重事件
                if natal_point in ['Asc', 'MC'] and hit.aspect_type == 'Conjunction':
                    score += 20.0 * (1 - hit.orb / 1.5)
                else:
                    score += 6.0 * (1 - hit.orb / 1.5)

        return score

    def _score_primary_directions(
        self,
        pd_engine: PrimaryDirectionEngine,
        event_age: float,
        rules: Dict[str, Any]
    ) -> float:
        """
        评分：主方向（Primary Directions）与事件的匹配度
        主方向是精度最高的技法，4分钟出生差异 = 1° = 1年事件偏移
        """
        score = 0.0
        target_points = rules.get('points', [])

        # 找出在事件年龄±1.5年内触发的主方向
        hits = pd_engine.find_directions_at_age(event_age, orb_years=1.5, include_stars=True)

        for hit in hits:
            promissor = hit['promissor']
            significator = hit['significator']

            # 检查是否与事件相关
            # 去掉恒星前缀 ★
            clean_promissor = promissor.lstrip('★')

            is_relevant = False

            # 光体到四轴的主方向总是重要的
            if clean_promissor in ['Sun', 'Moon'] and significator in ['Asc', 'MC', 'DSC', 'IC']:
                is_relevant = True
            # 目标点相关
            elif clean_promissor in target_points or significator in target_points:
                is_relevant = True
            # 四轴相关的方向总是重要的
            elif significator in ['Asc', 'MC'] and hit['aspect'] in ['Conjunction', 'Opposition']:
                is_relevant = True
            # 恒星合相四轴
            elif promissor.startswith('★') and significator in ['Asc', 'MC']:
                is_relevant = True

            if is_relevant:
                # 基础分 = 权重 × (1 - orb/1.5)
                base = hit['weight'] * 5.0 * (1 - hit['orb_years'] / 1.5)
                score += max(base, 0)

        return score

    def _score_fixed_star_bonus(
        self,
        chart: NatalChart,
    ) -> float:
        """
        恒星合相角点的独立加分项
        传统占星中恒星与ASC/MC合相是极高权重的配置，
        不需要推运触发就会持续影响人生
        """
        score = 0.0

        for fc in chart.fixed_star_conjunctions:
            # 皇家恒星合相ASC/MC给更高分
            if fc['star'] in ['Regulus', 'Aldebaran', 'Antares', 'Fomalhaut']:
                if fc['point'] in ['ASC', 'MC']:
                    score += 3.0 * (1 - fc['orb'] / FIXED_STAR_CONJUNCTION_ORB)
            # 其他亮星合相角点
            elif fc['point'] in ['ASC', 'MC']:
                score += 1.5 * (1 - fc['orb'] / FIXED_STAR_CONJUNCTION_ORB)

        return score

    def _calculate_confidence(
        self,
        best: CandidateTime,
        all_candidates: List[CandidateTime],
        events: List[LifeEvent]
    ) -> float:
        """计算整体置信度"""
        if len(all_candidates) < 2:
            return 0.0

        # 1. 最佳候选与第二名的差距
        all_scores = [c.total_score for c in all_candidates]
        max_score = max(all_scores)
        second_score = sorted(all_scores, reverse=True)[1] if len(all_scores) > 1 else 0

        gap_ratio = (max_score - second_score) / max_score if max_score > 0 else 0

        # 2. 事件数量（至少3个事件才能有信心）
        event_factor = min(len(events) / 5.0, 1.0)

        # 3. 平均每个事件的得分
        avg_score = best.total_score / len(events) if events else 0
        score_factor = min(avg_score / 10.0, 1.0)

        # 综合置信度
        confidence = (gap_ratio * 0.4 + event_factor * 0.3 + score_factor * 0.3) * 100
        return min(confidence, 95.0)  # 最高95%，留有余地

    def _generate_evidence(
        self,
        best_time: datetime,
        events: List[LifeEvent]
    ) -> List[str]:
        """生成支持最佳时间的证据列表"""
        evidence = []

        # 重新计算最佳时间的星盘和推运
        utc_time = best_time - timedelta(hours=self.timezone_offset)
        chart = self.chart_engine.compute(
            utc_time,
            self.latitude,
            self.longitude,
            original_dt=best_time,
            timezone_offset=self.timezone_offset,
            timezone_name=self.timezone_name,
        )
        prog_engine = ProgressionEngine(chart)

        for event in events:
            rules = EVENT_ASTROLOGY_RULES.get(event.category, {})

            # 行运证据
            transits = prog_engine.compute_transits(event.date, orb=2.0)
            for t in transits:
                if t.transit_planet in rules.get('transit_planets', []):
                    if t.natal_planet in rules.get('points', []):
                        evidence.append(
                            f"{event.date.strftime('%Y-%m-%d')} {t.transit_planet} "
                            f"{t.aspect_type} Natal {t.natal_planet} (orb {t.orb:.1f}°)"
                        )

            # 太阳弧证据
            hits = prog_engine.find_solar_arc_hits(event.date, orb=1.0)
            for h in hits[:3]:
                evidence.append(
                    f"{event.date.strftime('%Y-%m-%d')} SA {h.planet1} "
                    f"{h.aspect_type} Natal {h.planet2} (orb {h.orb:.1f}°)"
                )

        return evidence

    def _generate_warnings(
        self,
        best: CandidateTime,
        candidates: List[CandidateTime],
        events: List[LifeEvent]
    ) -> List[str]:
        """生成警告信息"""
        warnings = []

        if len(events) < 3:
            warnings.append("Too few events provided. Results may be unreliable.")

        if len(candidates) > 1:
            gap = candidates[0].total_score - candidates[1].total_score
            if gap < 5:
                warnings.append("Top candidates have similar scores. Time may not be uniquely determined.")

        # 检查是否有事件完全无法解释
        unexplained = 0
        for desc, score in best.event_scores.items():
            if score < 1.0:
                unexplained += 1
        if unexplained > len(events) * 0.3:
            warnings.append(f"{unexplained} events have poor astrological correlation. Check event dates/accuracy.")

        return warnings


# ============================================================================
# 便捷函数
# ============================================================================

def quick_rectify(
    year: int, month: int, day: int,
    rough_hour: int, rough_minute: int,
    latitude: float, longitude: float,
    timezone_offset: float = 8.0,
    events: Optional[List[LifeEvent]] = None,
    scan_range: int = 120,
) -> RectificationResult:
    """
    便捷函数：快速执行生时校正

    Example:
        events = [
            LifeEvent(datetime(2015, 6, 1), EventCategory.CAREER, "Got promoted"),
            LifeEvent(datetime(2018, 9, 15), EventCategory.RELATIONSHIP, "Got married"),
        ]
        result = quick_rectify(1990, 1, 1, 14, 0, 39.9, 116.4, events=events)
        print(result.print_report())
    """
    rough_time = datetime(year, month, day, rough_hour, rough_minute)

    engine = RectificationEngine(
        latitude=latitude,
        longitude=longitude,
        timezone_offset=timezone_offset,
        scan_range_minutes=scan_range,
    )

    return engine.rectificate(rough_time, events or [], verbose=True)

"""
推运计算引擎模块
实现多种占星推运技术：
  1. 行运 (Transits)
  2. 次限推进 (Secondary Progressions)
  3. 太阳弧向运 (Solar Arc Directions)
  4. 法达星限 (Firdaria)
"""

from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timedelta

import swisseph as swe

from astro_utils import (
    datetime_to_jd, jd_to_datetime, longitude_to_sign, longitude_to_sign_degree,
    format_longitude, PLANET_NAMES, angular_distance, get_aspect,
    ASPECT_NAMES, ASPECT_ORBS, EPH_FLAGS, calc_ut, houses_ex as swe_houses_ex
)
from natal_chart import NatalChart, Planet, Aspect, NatalChartEngine


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class TransitEvent:
    """行运事件"""
    transit_planet: str       # 行运行星
    natal_planet: str         # 本命行星
    aspect_type: str          # 相位类型
    orb: float                # 容许度
    exact_date: datetime      # 精确成相日期
    applying: bool            # 是否入相位

    def __repr__(self) -> str:
        app = "→" if self.applying else "←"
        return f"{self.transit_planet} {app} {self.aspect_type} {self.natal_planet} (orb: {self.orb:.1f}°)"


@dataclass
class ProgressedChart:
    """推进星盘（次限）"""
    base_date: datetime       # 基础日期（出生日期）
    target_date: datetime     # 目标日期（推进到的日期）
    progressed_age: float     # 推进到的年龄
    planets: Dict[str, Planet]
    asc: Optional[Planet] = None
    mc: Optional[Planet] = None


@dataclass
class SolarArcChart:
    """太阳弧星盘"""
    base_date: datetime
    target_date: datetime
    solar_arc: float          # 太阳弧度数
    directed_planets: Dict[str, Planet]  # 推进后的行星位置


@dataclass
class FirdariaPeriod:
    """法达星限周期"""
    planet: str               # 掌管行星
    sub_planet: Optional[str] # 子周期行星
    start_date: datetime
    end_date: datetime
    is_day_chart: bool        # 是否日生盘


# ============================================================================
# 推运引擎
# ============================================================================

class ProgressionEngine:
    """推运计算引擎"""

    def __init__(self, natal_chart: NatalChart):
        """
        Args:
            natal_chart: 本命盘对象
        """
        self.natal = natal_chart
        self.natal_jd = natal_chart.julian_day
        self.natal_sun_lon = natal_chart.planets['Sun'].longitude

    # ========================================================================
    # 1. 行运 (Transits)
    # ========================================================================

    def compute_transits(
        self,
        target_date: datetime,
        orb: float = 1.0,
        planets: Optional[List[str]] = None
    ) -> List[TransitEvent]:
        """
        计算指定日期的行运

        Args:
            target_date: 目标日期
            orb: 容许度（度）
            planets: 要检查的行运行星列表，None表示全部

        Returns:
            TransitEvent 列表
        """
        if planets is None:
            planets = ['Sun', 'Moon', 'Mercury', 'Venus', 'Mars',
                       'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto']

        target_jd = datetime_to_jd(target_date)
        events = []

        # 计算行运行星位置
        transit_positions = {}
        planet_ids = {
            'Sun': swe.SUN, 'Moon': swe.MOON, 'Mercury': swe.MERCURY,
            'Venus': swe.VENUS, 'Mars': swe.MARS, 'Jupiter': swe.JUPITER,
            'Saturn': swe.SATURN, 'Uranus': swe.URANUS, 'Neptune': swe.NEPTUNE,
            'Pluto': swe.PLUTO
        }

        for name in planets:
            if name in planet_ids:
                result = calc_ut(target_jd, planet_ids[name])
                transit_positions[name] = result[0][0]

        # 与本命行星和四轴比对相位
        natal_bodies = {**self.natal.planets}
        if self.natal.asc:
            natal_bodies['Asc'] = self.natal.asc
        if self.natal.mc:
            natal_bodies['MC'] = self.natal.mc
        if self.natal.dsc:
            natal_bodies['DSC'] = self.natal.dsc
        if self.natal.ic:
            natal_bodies['IC'] = self.natal.ic

        for t_name, t_lon in transit_positions.items():
            for n_name, n_planet in natal_bodies.items():
                n_lon = n_planet.longitude

                # 检查所有主要相位
                for angle, aspect_name in ASPECT_NAMES.items():
                    if abs(angular_distance(t_lon, n_lon) - angle) <= orb:
                        # 判断入相位
                        speed_t = 0
                        if t_name in planet_ids:
                            r = calc_ut(target_jd, planet_ids[t_name])
                            speed_t = r[0][3]

                        future_t_lon = (t_lon + speed_t * (1/24)) % 360
                        future_dist = angular_distance(future_t_lon, n_lon)
                        applying = abs(future_dist - angle) < abs(angular_distance(t_lon, n_lon) - angle)

                        events.append(TransitEvent(
                            transit_planet=t_name,
                            natal_planet=n_name,
                            aspect_type=aspect_name,
                            orb=abs(angular_distance(t_lon, n_lon) - angle),
                            exact_date=target_date,
                            applying=applying
                        ))

        # 按容许度排序
        events.sort(key=lambda e: e.orb)
        return events

    def find_transit_periods(
        self,
        start_date: datetime,
        end_date: datetime,
        transit_planet: str,
        natal_point: str,
        aspect: str,
        orb: float = 2.0
    ) -> List[Tuple[datetime, datetime]]:
        """
        查找某行运行星在一段时期内与本命点形成指定相位的时段

        Args:
            start_date, end_date: 搜索日期范围
            transit_planet: 行运行星名称
            natal_point: 本命行星或点位名称
            aspect: 相位名称
            orb: 容许度

        Returns:
            [(开始时间, 结束时间), ...]
        """
        planet_ids = {
            'Sun': swe.SUN, 'Moon': swe.MOON, 'Mercury': swe.MERCURY,
            'Venus': swe.VENUS, 'Mars': swe.MARS, 'Jupiter': swe.JUPITER,
            'Saturn': swe.SATURN, 'Uranus': swe.URANUS, 'Neptune': swe.NEPTUNE,
            'Pluto': swe.PLUTO
        }

        target_angle = {v: k for k, v in ASPECT_NAMES.items()}.get(aspect)
        if target_angle is None:
            return []

        natal_lon = None
        if natal_point in self.natal.planets:
            natal_lon = self.natal.planets[natal_point].longitude
        elif natal_point == 'Asc' and self.natal.asc:
            natal_lon = self.natal.asc.longitude
        elif natal_point == 'MC' and self.natal.mc:
            natal_lon = self.natal.mc.longitude

        if natal_lon is None:
            return []

        periods = []
        current_start = None

        # 逐日扫描
        current = start_date
        while current <= end_date:
            jd = datetime_to_jd(current)
            if transit_planet in planet_ids:
                result = calc_ut(jd, planet_ids[transit_planet])
                t_lon = result[0][0]
                dist = angular_distance(t_lon, natal_lon)

                if abs(dist - target_angle) <= orb:
                    if current_start is None:
                        current_start = current
                else:
                    if current_start is not None:
                        periods.append((current_start, current))
                        current_start = None

            current += timedelta(days=1)

        # 处理最后一个周期
        if current_start is not None:
            periods.append((current_start, end_date))

        return periods

    # ========================================================================
    # 2. 次限推进 (Secondary Progressions)
    # ========================================================================

    def compute_progressions(self, target_date: datetime) -> ProgressedChart:
        """
        计算次限推进星盘

        原理：出生后第N天的星盘状态 = 人生第N年的状态
        "一天代表一年"法则
        """
        # 计算年龄（年）
        delta = target_date - self.natal.original_datetime.replace(tzinfo=None)
        age_years = delta.days / 365.25

        # 推进的 Julian Day：出生JD + 年龄（天数）
        progressed_jd = self.natal_jd + age_years

        # 计算推进后的行星位置
        engine = NatalChartEngine(house_system=self.natal.house_system)

        # 只计算行星，不重新计算宫位（次限通常保留本命宫位或计算推进宫位）
        progressed_planets = {}
        planet_ids = {
            'Sun': swe.SUN, 'Moon': swe.MOON, 'Mercury': swe.MERCURY,
            'Venus': swe.VENUS, 'Mars': swe.MARS, 'Jupiter': swe.JUPITER,
            'Saturn': swe.SATURN, 'Uranus': swe.URANUS, 'Neptune': swe.NEPTUNE,
            'Pluto': swe.PLUTO
        }

        for name, pid in planet_ids.items():
            result = calc_ut(progressed_jd, pid)
            lon = result[0][0]
            lat = result[0][1]
            dist = result[0][2]
            speed = result[0][3]

            sign, sign_deg = longitude_to_sign_degree(lon)
            from astro_utils import ZODIAC_SYMBOLS, ZODIAC_ELEMENTS, ZODIAC_QUALITIES, ZODIAC_SIGNS

            progressed_planets[name] = Planet(
                id=pid,
                name=name,
                symbol={'Sun': '☉', 'Moon': '☽', 'Mercury': '☿', 'Venus': '♀',
                        'Mars': '♂', 'Jupiter': '♃', 'Saturn': '♄',
                        'Uranus': '♅', 'Neptune': '♆', 'Pluto': '♇'}[name],
                longitude=lon,
                latitude=lat,
                distance=dist,
                speed=speed,
                sign=sign,
                sign_degree=sign_deg,
                sign_symbol=ZODIAC_SYMBOLS[ZODIAC_SIGNS.index(sign)],
                element=ZODIAC_ELEMENTS[sign],
                quality=ZODIAC_QUALITIES[sign],
                house=0,  # 次限宫位另行计算
                retrograde=speed < 0,
            )

        # 推进宫位（可选：使用推进时间重新计算宫位）
        progressed_utc = jd_to_datetime(progressed_jd)
        houses = engine._compute_houses(progressed_jd, self.natal.latitude, self.natal.longitude)

        # 更新行星宫位
        for name, p in progressed_planets.items():
            p.house = engine._get_house_for_longitude(p.longitude, houses)

        # 四轴
        axes = engine._compute_axes(houses)

        return ProgressedChart(
            base_date=self.natal.original_datetime.replace(tzinfo=None),
            target_date=target_date,
            progressed_age=age_years,
            planets=progressed_planets,
            asc=axes.get('Asc'),
            mc=axes.get('MC'),
        )

    # ========================================================================
    # 3. 太阳弧向运 (Solar Arc Directions)
    # ========================================================================

    def compute_solar_arc(self, target_date: datetime) -> SolarArcChart:
        """
        计算太阳弧向运

        原理：本命盘所有点位沿次限太阳的弧度推进。
        solar_arc = 次限太阳位置 - 出生太阳位置，约等于每岁1°。
        """
        delta = target_date - self.natal.original_datetime.replace(tzinfo=None)
        age_years = delta.total_seconds() / (365.25 * 24 * 3600)
        progressed_jd = self.natal_jd + age_years

        # 次限太阳：出生后第N天的太阳位置对应人生第N年。
        sun_result = calc_ut(progressed_jd, swe.SUN)
        progressed_sun_lon = sun_result[0][0]

        solar_arc = (progressed_sun_lon - self.natal_sun_lon) % 360

        # 将太阳弧加到所有本命行星上
        directed_planets = {}
        for name, natal_p in self.natal.planets.items():
            directed_lon = (natal_p.longitude + solar_arc) % 360
            sign, sign_deg = longitude_to_sign_degree(directed_lon)
            from astro_utils import ZODIAC_SYMBOLS, ZODIAC_ELEMENTS, ZODIAC_QUALITIES, ZODIAC_SIGNS

            directed_planets[name] = Planet(
                id=natal_p.id,
                name=natal_p.name,
                symbol=natal_p.symbol,
                longitude=directed_lon,
                latitude=natal_p.latitude,
                distance=natal_p.distance,
                speed=0,
                sign=sign,
                sign_degree=sign_deg,
                sign_symbol=ZODIAC_SYMBOLS[ZODIAC_SIGNS.index(sign)],
                element=ZODIAC_ELEMENTS[sign],
                quality=ZODIAC_QUALITIES[sign],
                house=natal_p.house,  # 宫位不变，但会触发不同宫位的行星
                retrograde=natal_p.retrograde,
            )

        return SolarArcChart(
            base_date=self.natal.original_datetime.replace(tzinfo=None),
            target_date=target_date,
            solar_arc=solar_arc,
            directed_planets=directed_planets,
        )

    def find_solar_arc_hits(
        self,
        target_date: datetime,
        orb: float = 1.0
    ) -> List[Aspect]:
        """
        查找太阳弧推进行星与本命行星/四轴的相位

        这是生时校正中最敏感的判断依据之一
        """
        sa = self.compute_solar_arc(target_date)
        hits = []

        # 本命行星和四轴
        natal_bodies = {**self.natal.planets}
        if self.natal.asc:
            natal_bodies['Asc'] = self.natal.asc
        if self.natal.mc:
            natal_bodies['MC'] = self.natal.mc
        if self.natal.dsc:
            natal_bodies['DSC'] = self.natal.dsc
        if self.natal.ic:
            natal_bodies['IC'] = self.natal.ic

        # 太阳弧推进行星
        for sa_name, sa_p in sa.directed_planets.items():
            for nat_name, nat_p in natal_bodies.items():
                if sa_name == nat_name:
                    continue  # 跳过自身

                dist = angular_distance(sa_p.longitude, nat_p.longitude)
                for angle, aspect_name in ASPECT_NAMES.items():
                    if abs(dist - angle) <= orb:
                        hits.append(Aspect(
                            planet1=sa_name + "(SA)",
                            symbol1=sa_p.symbol,
                            planet2=nat_name,
                            symbol2=nat_p.symbol,
                            aspect_type=aspect_name,
                            angle=angle,
                            orb=abs(dist - angle),
                            applying=False,
                            waxing=True,
                        ))

        hits.sort(key=lambda a: a.orb)
        return hits

    # ========================================================================
    # 4. 法达星限 (Firdaria)
    # ========================================================================

    FIRDIRA_YEARS = {
        'Sun': 10, 'Moon': 9, 'Mercury': 13, 'Venus': 8,
        'Mars': 7, 'Jupiter': 12, 'Saturn': 11, 'North Node': 3, 'South Node': 2
    }

    def is_day_chart(self) -> bool:
        """判断是否为日生盘（太阳在地平线以上）"""
        sun = self.natal.planets.get('Sun')
        if not sun:
            return True

        # 占星宫位中，太阳落第7-12宫通常表示地平线上方（日生盘）。
        return 7 <= sun.house <= 12

    def compute_firdaria(self, target_date: datetime) -> FirdariaPeriod:
        """
        计算法达星限

        日生盘顺序：日 → 金 → 水 → 月 → 土 → 木 → 火 → 北交 → 南交
        夜生盘顺序：月 → 土 → 木 → 火 → 北交 → 南交 → 日 → 金 → 水
        """
        day_order = ['Sun', 'Venus', 'Mercury', 'Moon', 'Saturn',
                     'Jupiter', 'Mars', 'North Node', 'South Node']
        night_order = ['Moon', 'Saturn', 'Jupiter', 'Mars', 'North Node',
                       'South Node', 'Sun', 'Venus', 'Mercury']

        is_day = self.is_day_chart()
        order = day_order if is_day else night_order

        # 计算从出生到目标日期的年数
        delta = target_date - self.natal.original_datetime.replace(tzinfo=None)
        years = delta.days / 365.25

        # 计算主周期
        cycle_length = sum(self.FIRDIRA_YEARS.get(p, 0) for p in order)
        cycles = int(years / cycle_length)
        remaining = years - cycles * cycle_length

        current_year = 0
        main_planet = None
        sub_planet = None
        main_start = 0
        main_end = 0

        for planet in order:
            pyears = self.FIRDIRA_YEARS.get(planet, 0)
            if current_year + pyears > remaining:
                main_planet = planet
                main_start = current_year
                main_end = current_year + pyears

                # 计算子周期
                sub_remaining = remaining - current_year
                sub_cycle = pyears / len(order)
                sub_idx = int(sub_remaining / sub_cycle)
                sub_planet = order[sub_idx % len(order)]
                break
            current_year += pyears

        start_dt = self.natal.original_datetime.replace(tzinfo=None) + timedelta(
            days=main_start * 365.25 + cycles * cycle_length * 365.25)
        end_dt = self.natal.original_datetime.replace(tzinfo=None) + timedelta(
            days=main_end * 365.25 + cycles * cycle_length * 365.25)

        return FirdariaPeriod(
            planet=main_planet or "Unknown",
            sub_planet=sub_planet,
            start_date=start_dt,
            end_date=end_dt,
            is_day_chart=is_day,
        )

    # ========================================================================
    # 5. 综合推运报告
    # ========================================================================

    def generate_prediction_report(
        self,
        target_date: datetime,
        include_transits: bool = True,
        include_progressions: bool = True,
        include_solar_arc: bool = True,
        include_firdaria: bool = True,
    ) -> str:
        """生成指定日期的综合推运报告"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"           PREDICTION REPORT")
        lines.append(f"           Target: {target_date.strftime('%Y-%m-%d')}")
        lines.append("=" * 60)

        # 法达星限
        if include_firdaria:
            fird = self.compute_firdaria(target_date)
            lines.append(f"\n【法达星限】")
            lines.append(f"  主限: {fird.planet}")
            if fird.sub_planet:
                lines.append(f"  子限: {fird.sub_planet}")
            lines.append(f"  {'日生盘' if fird.is_day_chart else '夜生盘'}")

        # 次限推进
        if include_progressions:
            prog = self.compute_progressions(target_date)
            lines.append(f"\n【次限推进 (年龄: {prog.progressed_age:.1f}岁)】")
            lines.append(f"  推进太阳: {format_longitude(prog.planets['Sun'].longitude)}")
            lines.append(f"  推进月亮: {format_longitude(prog.planets['Moon'].longitude)}")
            if prog.asc:
                lines.append(f"  推进ASC: {format_longitude(prog.asc.longitude)}")

        # 太阳弧
        if include_solar_arc:
            sa = self.compute_solar_arc(target_date)
            lines.append(f"\n【太阳弧向运】")
            lines.append(f"  太阳弧: {sa.solar_arc:.2f}°")
            hits = self.find_solar_arc_hits(target_date, orb=1.5)
            if hits:
                lines.append(f"  触发相位:")
                for h in hits[:5]:
                    lines.append(f"    {h}")

        # 行运
        if include_transits:
            transits = self.compute_transits(target_date, orb=2.0)
            lines.append(f"\n【主要行运 (orb ≤ 2°)】")
            major = [t for t in transits if t.transit_planet in
                     ['Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto']]
            for t in major[:10]:
                lines.append(f"  {t}")

        lines.append("=" * 60)
        return "\n".join(lines)


# ============================================================================
# 便捷函数
# ============================================================================

def analyze_year(
    natal_chart: NatalChart,
    year: int,
    month: int = 1,
    day: int = 1
) -> str:
    """分析指定年份的推运（便捷函数）"""
    engine = ProgressionEngine(natal_chart)
    target = datetime(year, month, day)
    return engine.generate_prediction_report(target)


def find_major_returns(natal_chart: NatalChart) -> Dict[str, datetime]:
    """
    查找主要回归时间

    土星回归: ~29.5年
    木星回归: ~11.9年
    天王对冲: ~42年
    """
    engine = ProgressionEngine(natal_chart)
    birth = natal_chart.original_datetime.replace(tzinfo=None)

    returns = {
        'First Saturn Return': birth + timedelta(days=29.5 * 365.25),
        'Second Saturn Return': birth + timedelta(days=59 * 365.25),
        'First Jupiter Return': birth + timedelta(days=11.9 * 365.25),
        'Uranus Opposition': birth + timedelta(days=42 * 365.25),
    }

    return returns

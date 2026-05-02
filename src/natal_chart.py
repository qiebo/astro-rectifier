"""
本命盘引擎模块
负责生成完整的本命星盘（Natal Chart），包括行星位置、宫位、相位、四轴等
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta

import swisseph as swe

from astro_utils import (
    datetime_to_jd, longitude_to_sign, longitude_to_sign_degree,
    format_longitude, PLANET_NAMES, PLANET_SYMBOLS,
    ASPECT_NAMES, ASPECT_ORBS, angular_distance, get_aspect,
    get_house_system_code, ZODIAC_ELEMENTS, ZODIAC_QUALITIES,
    ZODIAC_SIGNS, ZODIAC_SYMBOLS, EPH_FLAGS, SWISS_EPHEMERIS_AVAILABLE,
    calc_ut, houses_ex as swe_houses_ex, fixstar_ut,
    KEY_FIXED_STARS, FIXED_STAR_CONJUNCTION_ORB
)


# ============================================================================
# 数据类定义
# ============================================================================

@dataclass
class Planet:
    """行星数据"""
    id: int                     # swisseph ID
    name: str                   # 名称
    symbol: str                 # 符号
    longitude: float            # 黄道经度 (0-360°)
    latitude: float             # 黄道纬度
    distance: float             # 距离 (AU)
    speed: float                # 每日运行速度 (度/天)
    sign: str                   # 所在星座
    sign_degree: float          # 星座内度数
    sign_symbol: str            # 星座符号
    element: str                # 元素
    quality: str                # 性质 (Cardinal/Fixed/Mutable)
    house: int                  # 所在宫位 (1-12)
    retrograde: bool            # 是否逆行
    dignity: Optional[str] = None  # 庙旺落陷 (可选)

    def __repr__(self) -> str:
        rx = " ℞" if self.retrograde else ""
        return f"{self.symbol} {self.name}{rx}: {format_longitude(self.longitude)} (House {self.house})"


@dataclass
class House:
    """宫位数据"""
    number: int                 # 宫位编号 (1-12)
    cusp: float                 # 宫头黄道经度
    sign: str                   # 宫头星座
    sign_symbol: str            # 星座符号
    element: str                # 元素
    quality: str                # 性质

    def __repr__(self) -> str:
        return f"House {self.number}: {format_longitude(self.cusp)}"


@dataclass
class Aspect:
    """相位数据"""
    planet1: str                # 行星1名称
    symbol1: str                # 行星1符号
    planet2: str                # 行星2名称
    symbol2: str                # 行星2符号
    aspect_type: str            # 相位类型
    angle: float                # 理论角度
    orb: float                  # 实际容许度
    applying: bool              # 是否入相位
    waxing: bool                # 是否增距 (w) / 减距 (n)

    def __repr__(self) -> str:
        app = " A" if self.applying else " S"
        return f"{self.symbol1} {self.aspect_type} {self.symbol2} (orb: {self.orb:.1f}°{app})"


@dataclass
class NatalChart:
    """本命盘完整数据"""
    # 基本信息
    datetime: datetime          # 出生时间（UTC）
    original_datetime: datetime # 用户输入的原始时间
    latitude: float             # 纬度
    longitude: float            # 经度
    house_system: str           # 宫位系统
    julian_day: float           # Julian Day
    timezone_offset: float = 0.0 # 出生地当时UTC偏移（小时）
    timezone_name: Optional[str] = None # IANA时区名（如 Asia/Shanghai）

    # 星盘数据
    planets: Dict[str, Planet] = field(default_factory=dict)
    houses: List[House] = field(default_factory=list)
    aspects: List[Aspect] = field(default_factory=list)

    # 四轴
    asc: Optional[Planet] = None
    mc: Optional[Planet] = None
    dsc: Optional[Planet] = None
    ic: Optional[Planet] = None

    # 恒星合相
    fixed_star_conjunctions: List[dict] = field(default_factory=list)

    # 推导信息
    sun_sign: str = ""
    moon_sign: str = ""
    asc_sign: str = ""
    mc_sign: str = ""

    def __post_init__(self):
        if self.planets:
            self.sun_sign = self.planets.get('Sun', Planet(0, '', '', 0, 0, 0, 0, '', 0, '', '', '', 0, False)).sign
            self.moon_sign = self.planets.get('Moon', Planet(0, '', '', 0, 0, 0, 0, '', 0, '', '', '', 0, False)).sign
        if self.asc:
            self.asc_sign = self.asc.sign
        if self.mc:
            self.mc_sign = self.mc.sign

    def get_planet(self, name: str) -> Optional[Planet]:
        """获取指定行星"""
        return self.planets.get(name)

    def get_house_cusp(self, house_num: int) -> Optional[float]:
        """获取指定宫头的经度"""
        for h in self.houses:
            if h.number == house_num:
                return h.cusp
        return None

    def get_house_ruler(self, house_num: int) -> Optional[Planet]:
        """获取宫位主星（古典守护星）"""
        # 古典守护星体系
        TRADITIONAL_RULERS = {
            'Aries': 'Mars', 'Taurus': 'Venus', 'Gemini': 'Mercury',
            'Cancer': 'Moon', 'Leo': 'Sun', 'Virgo': 'Mercury',
            'Libra': 'Venus', 'Scorpio': 'Mars', 'Sagittarius': 'Jupiter',
            'Capricorn': 'Saturn', 'Aquarius': 'Saturn', 'Pisces': 'Jupiter',
        }
        cusp = self.get_house_cusp(house_num)
        if cusp is None:
            return None
        sign = longitude_to_sign(cusp)
        ruler_name = TRADITIONAL_RULERS.get(sign)
        return self.planets.get(ruler_name) if ruler_name else None

    def get_stellium_houses(self) -> List[int]:
        """找出有3颗以上行星落入的宫位（星群）"""
        house_counts = {}
        for p in self.planets.values():
            if p.id in [swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS, swe.MARS,
                        swe.JUPITER, swe.SATURN, swe.URANUS, swe.NEPTUNE, swe.PLUTO]:
                house_counts[p.house] = house_counts.get(p.house, 0) + 1
        return [h for h, count in house_counts.items() if count >= 3]

    def print_chart(self, verbose: bool = True) -> str:
        """生成星盘文本报告"""
        lines = []
        lines.append("=" * 60)
        lines.append("                    N A T A L   C H A R T")
        lines.append("=" * 60)
        lines.append(f"  Date:     {self.original_datetime.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"  Location: Lat {self.latitude:.2f}°, Lon {self.longitude:.2f}°")
        lines.append(f"  UTC:      {self.datetime.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"  JD:       {self.julian_day:.4f}")
        lines.append(f"  House:    {self.house_system}")
        lines.append("-" * 60)

        # 四轴
        lines.append("\n  【四轴】")
        if self.asc:
            lines.append(f"    ASC: {format_longitude(self.asc.longitude)}")
        if self.mc:
            lines.append(f"    MC:  {format_longitude(self.mc.longitude)}")
        if self.dsc:
            lines.append(f"    DSC: {format_longitude(self.dsc.longitude)}")
        if self.ic:
            lines.append(f"    IC:  {format_longitude(self.ic.longitude)}")

        # 行星
        lines.append("\n  【行星】")
        planet_order = ['Sun', 'Moon', 'Mercury', 'Venus', 'Mars',
                        'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto',
                        'North Node', 'True Node', 'Chiron',
                        'Ceres', 'Pallas', 'Juno', 'Vesta']
        for name in planet_order:
            if name in self.planets:
                lines.append(f"    {self.planets[name]}")

        # 宫位
        lines.append("\n  【宫位】")
        for h in self.houses:
            # 找出落入该宫位的行星
            occupants = [p.symbol for p in self.planets.values()
                         if p.house == h.number and p.id in [
                             swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS, swe.MARS,
                             swe.JUPITER, swe.SATURN, swe.URANUS, swe.NEPTUNE, swe.PLUTO]]
            occ_str = " " + " ".join(occupants) if occupants else ""
            lines.append(f"    {h}{occ_str}")

        # 主要相位
        if verbose and self.aspects:
            lines.append("\n  【主要相位 (orb ≤ 6°)】")
            major_aspects = [a for a in self.aspects
                             if a.aspect_type in ['Conjunction', 'Opposition',
                                                  'Trine', 'Square', 'Sextile']]
            for a in major_aspects[:20]:  # 最多显示20个
                lines.append(f"    {a}")

        # 星群
        stelliums = self.get_stellium_houses()
        if stelliums:
            lines.append(f"\n  【星群宫位】: {stelliums}")

        lines.append("=" * 60)
        return "\n".join(lines)


# ============================================================================
# 本命盘计算引擎
# ============================================================================

class NatalChartEngine:
    """本命盘计算引擎"""

    # 默认计算的行星列表。Swiss 文件不完整时降级为 Moshier 支持的核心星体。
    DEFAULT_PLANETS = [
        swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS, swe.MARS,
        swe.JUPITER, swe.SATURN, swe.URANUS, swe.NEPTUNE, swe.PLUTO,
        swe.MEAN_NODE, swe.TRUE_NODE,
    ]
    if SWISS_EPHEMERIS_AVAILABLE:
        DEFAULT_PLANETS += [swe.CHIRON, swe.CERES, swe.PALLAS, swe.JUNO, swe.VESTA]

    # 四轴ID（非swisseph标准，自定义）
    ASC_ID = 100
    MC_ID = 101
    DSC_ID = 102
    IC_ID = 103

    def __init__(self, house_system: str = 'Placidus'):
        """
        Args:
            house_system: 宫位系统名称，默认 Placidus
        """
        self.house_system = house_system
        self.hsys_code = get_house_system_code(house_system)

    def compute(
        self,
        dt: datetime,
        latitude: float,
        longitude: float,
        planets: Optional[List[int]] = None,
        original_dt: Optional[datetime] = None,
        timezone_offset: float = 0.0,
        timezone_name: Optional[str] = None,
    ) -> NatalChart:
        """
        计算本命盘

        Args:
            dt: 出生时间（建议传入UTC时间）
            latitude: 纬度
            longitude: 经度
            planets: 要计算的行星列表，默认全部主要行星
            original_dt: 用户输入的原始时间（用于显示）

        Returns:
            NatalChart 对象
        """
        if planets is None:
            planets = self.DEFAULT_PLANETS.copy()

        # 1. 计算 Julian Day
        jd = datetime_to_jd(dt)

        # 2. 计算宫位
        houses_data = self._compute_houses(jd, latitude, longitude)

        # 3. 计算行星位置
        planets_data = self._compute_planets(jd, planets, houses_data)

        # 4. 计算四轴
        axes = self._compute_axes(houses_data)

        # 5. 计算相位
        aspects = self._compute_aspects(planets_data, axes)

        # 6. 计算恒星合相
        fixed_star_conjs = self._compute_fixed_star_conjunctions(jd, axes)

        # 7. 组装星盘
        chart = NatalChart(
            datetime=dt,
            original_datetime=original_dt or dt,
            latitude=latitude,
            longitude=longitude,
            house_system=self.house_system,
            julian_day=jd,
            timezone_offset=timezone_offset,
            timezone_name=timezone_name,
            planets=planets_data,
            houses=houses_data,
            aspects=aspects,
            asc=axes.get('Asc'),
            mc=axes.get('MC'),
            dsc=axes.get('DSC'),
            ic=axes.get('IC'),
            fixed_star_conjunctions=fixed_star_conjs,
        )

        return chart

    def _compute_houses(self, jd: float, lat: float, lon: float) -> List[House]:
        """计算宫位"""
        result = swe_houses_ex(jd, lat, lon, self.hsys_code)
        cusps = result[0]  # 12个宫头

        houses = []
        for i, cusp in enumerate(cusps):
            sign = longitude_to_sign(cusp)
            houses.append(House(
                number=i + 1,
                cusp=cusp,
                sign=sign,
                sign_symbol=ZODIAC_SYMBOLS[ZODIAC_SIGNS.index(sign)],
                element=ZODIAC_ELEMENTS[sign],
                quality=ZODIAC_QUALITIES[sign],
            ))

        return houses

    def _compute_planets(
        self, jd: float, planet_ids: List[int], houses: List[House]
    ) -> Dict[str, Planet]:
        """计算行星位置"""
        planets = {}

        for pid in planet_ids:
            result = calc_ut(jd, pid)
            lon = result[0][0]
            lat = result[0][1]
            dist = result[0][2]
            speed = result[0][3]

            sign, sign_deg = longitude_to_sign_degree(lon)
            retrograde = speed < 0  # 速度为负表示逆行

            # 计算所在宫位
            house_num = self._get_house_for_longitude(lon, houses)

            name = PLANET_NAMES.get(pid, f'Planet_{pid}')
            symbol = PLANET_SYMBOLS.get(name, '?')
            sign_symbol = ZODIAC_SYMBOLS[ZODIAC_SIGNS.index(sign)]

            planets[name] = Planet(
                id=pid,
                name=name,
                symbol=symbol,
                longitude=lon,
                latitude=lat,
                distance=dist,
                speed=speed,
                sign=sign,
                sign_degree=sign_deg,
                sign_symbol=sign_symbol,
                element=ZODIAC_ELEMENTS[sign],
                quality=ZODIAC_QUALITIES[sign],
                house=house_num,
                retrograde=retrograde,
            )

        return planets

    def _get_house_for_longitude(self, longitude: float, houses: List[House]) -> int:
        """判断某经度落入哪个宫位"""
        for i in range(12):
            cusp1 = houses[i].cusp
            cusp2 = houses[(i + 1) % 12].cusp

            # 处理跨越0度（白羊座0°）的情况
            if cusp2 < cusp1:
                if longitude >= cusp1 or longitude < cusp2:
                    return i + 1
            else:
                if cusp1 <= longitude < cusp2:
                    return i + 1

        # 默认返回第1宫（理论上不会走到这里）
        return 1

    def _compute_axes(self, houses: List[House]) -> Dict[str, Planet]:
        """计算四轴（ASC, MC, DSC, IC）"""
        axes = {}

        if len(houses) >= 12:
            asc_lon = houses[0].cusp
            mc_lon = houses[9].cusp
            dsc_lon = (asc_lon + 180) % 360
            ic_lon = (mc_lon + 180) % 360

            for name, lon, num in [
                ('Asc', asc_lon, self.ASC_ID),
                ('MC', mc_lon, self.MC_ID),
                ('DSC', dsc_lon, self.DSC_ID),
                ('IC', ic_lon, self.IC_ID),
            ]:
                sign, sign_deg = longitude_to_sign_degree(lon)
                axes[name] = Planet(
                    id=num,
                    name=name,
                    symbol={'Asc': 'ASC', 'MC': 'MC', 'DSC': 'DSC', 'IC': 'IC'}[name],
                    longitude=lon,
                    latitude=0.0,
                    distance=0.0,
                    speed=0.0,
                    sign=sign,
                    sign_degree=sign_deg,
                    sign_symbol=ZODIAC_SYMBOLS[ZODIAC_SIGNS.index(sign)],
                    element=ZODIAC_ELEMENTS[sign],
                    quality=ZODIAC_QUALITIES[sign],
                    house={
                        'Asc': 1, 'MC': 10, 'DSC': 7, 'IC': 4
                    }[name],
                    retrograde=False,
                )

        return axes

    def _compute_aspects(
        self, planets: Dict[str, Planet], axes: Dict[str, Planet]
    ) -> List[Aspect]:
        """计算所有行星和四轴之间的主要相位"""
        aspects = []

        # 合并行星和四轴
        all_bodies = {**planets, **axes}

        names = list(all_bodies.keys())
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                p1 = all_bodies[names[i]]
                p2 = all_bodies[names[j]]

                dist = angular_distance(p1.longitude, p2.longitude)

                for angle, asp_name in ASPECT_NAMES.items():
                    if angle == 0:
                        continue  # 合相单独处理（排除自身）
                    orb = ASPECT_ORBS.get(asp_name, 2.0)
                    if abs(dist - angle) <= orb:
                        # 判断是否入相位
                        applying = self._is_applying(p1, p2, angle)
                        waxing = (p1.longitude - p2.longitude) % 360 < 180

                        aspects.append(Aspect(
                            planet1=p1.name,
                            symbol1=p1.symbol,
                            planet2=p2.name,
                            symbol2=p2.symbol,
                            aspect_type=asp_name,
                            angle=angle,
                            orb=abs(dist - angle),
                            applying=applying,
                            waxing=waxing,
                        ))

                # 合相
                if abs(dist) <= ASPECT_ORBS.get('Conjunction', 8.0):
                    if p1.id != p2.id:
                        applying = self._is_applying(p1, p2, 0)
                        aspects.append(Aspect(
                            planet1=p1.name,
                            symbol1=p1.symbol,
                            planet2=p2.name,
                            symbol2=p2.symbol,
                            aspect_type='Conjunction',
                            angle=0,
                            orb=dist,
                            applying=applying,
                            waxing=True,
                        ))

        # 按容许度排序
        aspects.sort(key=lambda a: a.orb)
        return aspects

    def _is_applying(self, p1: Planet, p2: Planet, target_angle: float) -> bool:
        """
        判断相位是否入相位（applying）

        入相位：两个行星正在靠近目标角度
        出相位：两个行星正在远离目标角度
        """
        current_dist = angular_distance(p1.longitude, p2.longitude)

        # 计算未来一小段时间后的距离
        dt = 1.0 / 24.0  # 1小时
        future_lon1 = (p1.longitude + p1.speed * dt) % 360
        future_lon2 = (p2.longitude + p2.speed * dt) % 360
        future_dist = angular_distance(future_lon1, future_lon2)

        # 如果未来距离更接近目标角度，则为入相位
        return abs(future_dist - target_angle) < abs(current_dist - target_angle)

    def _compute_fixed_star_conjunctions(
        self, jd: float, axes: Dict[str, Planet]
    ) -> List[dict]:
        """
        计算关键恒星与ASC/MC的合相
        恒星与角点合相在传统占星中是极高权重事件
        """
        conjunctions = []
        orb = FIXED_STAR_CONJUNCTION_ORB

        for star_name, cn_name, meaning, magnitude in KEY_FIXED_STARS:
            try:
                result = fixstar_ut(star_name, jd)
                star_lon = result[0][0]

                # 检查与ASC合相
                if axes.get('Asc'):
                    dist = angular_distance(star_lon, axes['Asc'].longitude)
                    if dist <= orb:
                        conjunctions.append({
                            'star': star_name,
                            'star_cn': cn_name,
                            'star_lon': round(star_lon, 2),
                            'point': 'ASC',
                            'orb': round(dist, 2),
                            'meaning': meaning,
                            'magnitude': magnitude,
                        })

                # 检查与MC合相
                if axes.get('MC'):
                    dist = angular_distance(star_lon, axes['MC'].longitude)
                    if dist <= orb:
                        conjunctions.append({
                            'star': star_name,
                            'star_cn': cn_name,
                            'star_lon': round(star_lon, 2),
                            'point': 'MC',
                            'orb': round(dist, 2),
                            'meaning': meaning,
                            'magnitude': magnitude,
                        })

                # 检查与DSC合相
                if axes.get('DSC'):
                    dist = angular_distance(star_lon, axes['DSC'].longitude)
                    if dist <= orb:
                        conjunctions.append({
                            'star': star_name,
                            'star_cn': cn_name,
                            'star_lon': round(star_lon, 2),
                            'point': 'DSC',
                            'orb': round(dist, 2),
                            'meaning': meaning,
                            'magnitude': magnitude,
                        })

                # 检查与IC合相
                if axes.get('IC'):
                    dist = angular_distance(star_lon, axes['IC'].longitude)
                    if dist <= orb:
                        conjunctions.append({
                            'star': star_name,
                            'star_cn': cn_name,
                            'star_lon': round(star_lon, 2),
                            'point': 'IC',
                            'orb': round(dist, 2),
                            'meaning': meaning,
                            'magnitude': magnitude,
                        })

            except Exception:
                continue

        return conjunctions


# ============================================================================
# 便捷函数
# ============================================================================

def create_chart(
    year: int, month: int, day: int,
    hour: int, minute: int,
    latitude: float, longitude: float,
    timezone_offset: float = 8.0,
    timezone_name: Optional[str] = None,
    second: int = 0,
    house_system: str = 'Placidus',
    use_true_solar_time: bool = False
) -> NatalChart:
    """
    便捷函数：从用户友好的参数直接生成本命盘

    Args:
        year, month, day: 出生日期（公历）
        hour, minute, second: 出生时间
        latitude, longitude: 出生地点经纬度
        timezone_offset: 时区偏移（小时），默认东八区
        house_system: 宫位系统
        use_true_solar_time: 是否转换为真太阳时

    Returns:
        NatalChart 对象
    """
    from astro_utils import correct_to_true_solar_time

    # 确保整数
    year, month, day = int(year), int(month), int(day)
    hour, minute, second = int(hour), int(minute), int(second)

    # 构建原始时间（本地时间）
    original_dt = datetime(year, month, day, hour, minute, second)

    if use_true_solar_time:
        # 转换为真太阳时
        true_dt = correct_to_true_solar_time(
            year, month, day, hour, minute, second,
            longitude=longitude,
            timezone_offset_hours=timezone_offset
        )
        # 再转回UTC
        utc_dt = true_dt - timedelta(hours=timezone_offset)
    else:
        # 直接按标准时间处理
        utc_dt = original_dt - timedelta(hours=timezone_offset)

    engine = NatalChartEngine(house_system=house_system)
    return engine.compute(
        utc_dt,
        latitude,
        longitude,
        original_dt=original_dt,
        timezone_offset=timezone_offset,
        timezone_name=timezone_name,
    )

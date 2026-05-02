"""
天文计算工具模块
负责时间转换、真太阳时计算、地理坐标处理等基础天文运算
"""

import math
import os
from datetime import datetime, timedelta, timezone
from typing import Tuple, Optional

import swisseph as swe

# 设置瑞士星历表数据文件路径。默认使用项目内 src/ephe，也可通过
# ASTRO_EPHE_PATH 指向外部星历目录。
_script_dir = os.path.dirname(os.path.abspath(__file__))
_default_ephe_path = os.path.join(_script_dir, 'ephe')
EPHE_PATH = os.path.abspath(os.environ.get('ASTRO_EPHE_PATH', _default_ephe_path))
REQUIRED_SWIEPH_FILES = ('sepl_18.se1', 'semo_18.se1', 'seas_18.se1', 'sefstars.txt')

if os.path.isdir(EPHE_PATH):
    swe.set_ephe_path(EPHE_PATH.replace('\\', '/') + '/')

MISSING_SWIEPH_FILES = tuple(
    filename for filename in REQUIRED_SWIEPH_FILES
    if not os.path.isfile(os.path.join(EPHE_PATH, filename))
)
SWISS_EPHEMERIS_AVAILABLE = len(MISSING_SWIEPH_FILES) == 0

# Moshier 备用（不需要外部文件，但不支持凯龙/小行星/恒星）
EPH_FLAGS_MOSEPH = swe.FLG_MOSEPH
# Swiss Ephemeris（支持凯龙、小行星、恒星）
EPH_FLAGS_SWIEPH = swe.FLG_SWIEPH
# 文件齐全时默认使用 Swiss Ephemeris；否则降级到 Moshier，避免核心命令直接崩溃。
EPH_FLAGS = EPH_FLAGS_SWIEPH if SWISS_EPHEMERIS_AVAILABLE else EPH_FLAGS_MOSEPH


def ephemeris_status() -> dict:
    """返回当前星历配置，供 runner/Web/API 做诊断输出。"""
    return {
        'path': EPHE_PATH,
        'mode': 'swisseph' if SWISS_EPHEMERIS_AVAILABLE else 'moshier',
        'missing_files': list(MISSING_SWIEPH_FILES),
    }


def calc_ut(jd: float, planet_id: int, flags: int = None) -> tuple:
    """计算行星位置，星历文件不完整时默认使用 Moshier。"""
    if flags is None:
        flags = EPH_FLAGS
    return swe.calc_ut(jd, planet_id, flags)


def houses_ex(jd: float, lat: float, lon: float, hsys: bytes = b'P', flags: int = None) -> tuple:
    """计算宫位。"""
    if flags is None:
        flags = EPH_FLAGS
    return swe.houses_ex(jd, lat, lon, hsys, flags)


def fixstar_ut(star_name: str, jd: float, flags: int = None) -> tuple:
    """计算恒星位置。"""
    if flags is None:
        flags = EPH_FLAGS
    return swe.fixstar_ut(star_name, jd, flags)


def ecl_to_equ(jd: float, lon: float, lat: float) -> Tuple[float, float]:
    """
    黄道坐标 → 赤道坐标
    返回: (赤经RA, 赤纬Dec)，单位：度
    """
    return swe.cotrans(lon, lat, 0, -23.4371)  # obliquity approx


def equ_to_ecl(jd: float, ra: float, dec: float) -> Tuple[float, float]:
    """
    赤道坐标 → 黄道坐标
    返回: (黄道经度, 黄道纬度)，单位：度
    """
    return swe.cotrans(ra, dec, 0, 23.4371)


# ============================================================================
# Julian Day 转换
# ============================================================================

def datetime_to_jd(dt: datetime) -> float:
    """将 datetime 转换为 Julian Day"""
    return swe.julday(dt.year, dt.month, dt.day,
                      dt.hour + dt.minute / 60.0 + dt.second / 3600.0)


def jd_to_datetime(jd: float) -> datetime:
    """将 Julian Day 转换为 UTC datetime"""
    year, month, day, hour = swe.revjul(jd)
    h = int(hour)
    m = int((hour - h) * 60)
    s = int(((hour - h) * 60 - m) * 60)
    return datetime(year, month, day, h, m, s, tzinfo=timezone.utc)


# ============================================================================
# 真太阳时计算
# ============================================================================

def equation_of_time(year: int, month: int, day: int) -> float:
    """
    计算均时差（Equation of Time），单位：分钟

    均时差是真太阳时与平太阳时之间的偏差，由于地球公转轨道为椭圆
    且自转轴倾斜导致，最大可达 ±16 分钟。

    使用天文近似公式，精度足够用于占星排盘。
    """
    # 计算日序数（从1月1日起算的天数）
    dt = datetime(year, month, day)
    day_of_year = dt.timetuple().tm_yday

    # 近似公式（ NOAA 简化算法 ）
    # 参考: https://gml.noaa.gov/grad/solcalc/calcdetails.html
    gamma = (2 * math.pi / 365) * (day_of_year - 1)

    eot = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )

    return eot  # 分钟


def longitude_offset(lon: float, central_meridian: float = 120.0) -> float:
    """
    计算经度时差，单位：分钟

    每差1度经度，时间差4分钟。
    central_meridian 默认为东八区中央经线 120°E。
    """
    return (lon - central_meridian) * 4.0


def correct_to_true_solar_time(
    year: int, month: int, day: int,
    hour: int, minute: int, second: int = 0,
    longitude: float = 120.0,
    timezone_offset_hours: float = 8.0
) -> datetime:
    """
    将标准时间（手表时间）转换为真太阳时（视太阳时）

    公式: 真太阳时 = 标准时间 + 经度时差 + 均时差

    Args:
        year, month, day: 出生日期
        hour, minute, second: 标准时间（24小时制）
        longitude: 出生地经度（东经为正）
        timezone_offset_hours: 所在时区偏移（如北京时间+8）

    Returns:
        真太阳时对应的 datetime（本地时间）
    """
    # 1. 计算标准时间（以UTC为基准）
    standard_dt = datetime(year, month, day, hour, minute, second)

    # 2. 计算经度时差
    lon_offset_minutes = longitude_offset(longitude)

    # 3. 计算均时差
    eot_minutes = equation_of_time(year, month, day)

    # 4. 总修正量
    total_correction = timedelta(minutes=lon_offset_minutes + eot_minutes)

    # 5. 真太阳时
    true_solar_dt = standard_dt + total_correction

    return true_solar_dt


# ============================================================================
# 地理/时区工具
# ============================================================================

def city_to_coordinates(city_name: str) -> Optional[Tuple[float, float]]:
    """
    城市名 → 经纬度
    当前使用内置简表，未来可接入地理编码API
    """
    CITY_DB = {
        'beijing': (39.9042, 116.4074),
        'shanghai': (31.2304, 121.4737),
        'guangzhou': (23.1291, 113.2644),
        'shenzhen': (22.5431, 114.0579),
        'chengdu': (30.5728, 104.0668),
        'hangzhou': (30.2741, 120.1551),
        'wuhan': (30.5928, 114.3055),
        'xian': (34.3416, 108.9398),
        'nanjing': (32.0603, 118.7969),
        'chongqing': (29.5630, 106.5516),
        'tianjin': (39.0842, 117.2009),
        'suzhou': (31.2989, 120.5853),
        'hongkong': (22.3193, 114.1694),
        'taipei': (25.0330, 121.5654),
        # 国际城市
        'newyork': (40.7128, -74.0060),
        'london': (51.5074, -0.1278),
        'paris': (48.8566, 2.3522),
        'tokyo': (35.6762, 139.6503),
        'sydney': (-33.8688, 151.2093),
        'moscow': (55.7558, 37.6173),
        'losangeles': (34.0522, -118.2437),
    }
    key = city_name.lower().replace(' ', '').replace('-', '')
    return CITY_DB.get(key)


def parse_coordinates(lat_str: str, lon_str: str) -> Tuple[float, float]:
    """
    解析经纬度字符串

    支持格式:
        - 39.9042, 116.4074
        - 39n54, 116e23  (度分格式)
        - 39N54, 116E23
    """
    def parse_coord(s: str) -> float:
        s = s.strip().upper()
        negative = False
        if s.endswith('S') or s.endswith('W'):
            negative = True
            s = s[:-1]
        elif s.endswith('N') or s.endswith('E'):
            s = s[:-1]

        # 尝试度分格式 (如 39n54 = 39 + 54/60)
        if len(s) >= 3 and not '.' in s:
            # 假设最后两位是分
            try:
                deg = float(s[:-2])
                minute = float(s[-2:])
                val = deg + minute / 60.0
                return -val if negative else val
            except ValueError:
                pass

        # 普通小数格式
        val = float(s)
        return -val if negative else val

    return parse_coord(lat_str), parse_coord(lon_str)


# ============================================================================
# 占星常用工具
# ============================================================================

ZODIAC_SIGNS = [
    'Aries', 'Taurus', 'Gemini', 'Cancer',
    'Leo', 'Virgo', 'Libra', 'Scorpio',
    'Sagittarius', 'Capricorn', 'Aquarius', 'Pisces'
]

ZODIAC_SYMBOLS = [
    '♈', '♉', '♊', '♋', '♌', '♍',
    '♎', '♏', '♐', '♑', '♒', '♓'
]

ZODIAC_ELEMENTS = {
    'Aries': 'Fire', 'Leo': 'Fire', 'Sagittarius': 'Fire',
    'Taurus': 'Earth', 'Virgo': 'Earth', 'Capricorn': 'Earth',
    'Gemini': 'Air', 'Libra': 'Air', 'Aquarius': 'Air',
    'Cancer': 'Water', 'Scorpio': 'Water', 'Pisces': 'Water',
}

ZODIAC_QUALITIES = {
    'Aries': 'Cardinal', 'Cancer': 'Cardinal', 'Libra': 'Cardinal', 'Capricorn': 'Cardinal',
    'Taurus': 'Fixed', 'Leo': 'Fixed', 'Scorpio': 'Fixed', 'Aquarius': 'Fixed',
    'Gemini': 'Mutable', 'Virgo': 'Mutable', 'Sagittarius': 'Mutable', 'Pisces': 'Mutable',
}


def longitude_to_sign(longitude: float) -> str:
    """黄道经度 → 星座名称"""
    idx = int(longitude / 30) % 12
    return ZODIAC_SIGNS[idx]


def longitude_to_sign_degree(longitude: float) -> Tuple[str, float]:
    """黄道经度 → (星座, 星座内度数)"""
    idx = int(longitude / 30) % 12
    degree = longitude % 30
    return ZODIAC_SIGNS[idx], degree


def format_longitude(longitude: float) -> str:
    """格式化经度显示: 28°15' Capricorn"""
    sign, deg = longitude_to_sign_degree(longitude)
    d = int(deg)
    m = int((deg - d) * 60)
    return f"{d}°{m:02d}' {sign}"


PLANET_NAMES = {
    swe.SUN: 'Sun',
    swe.MOON: 'Moon',
    swe.MERCURY: 'Mercury',
    swe.VENUS: 'Venus',
    swe.MARS: 'Mars',
    swe.JUPITER: 'Jupiter',
    swe.SATURN: 'Saturn',
    swe.URANUS: 'Uranus',
    swe.NEPTUNE: 'Neptune',
    swe.PLUTO: 'Pluto',
    swe.MEAN_NODE: 'North Node',
    swe.TRUE_NODE: 'True Node',
    swe.CHIRON: 'Chiron',
    swe.CERES: 'Ceres',
    swe.PALLAS: 'Pallas',
    swe.JUNO: 'Juno',
    swe.VESTA: 'Vesta',
}

PLANET_SYMBOLS = {
    'Sun': '☉', 'Moon': '☽', 'Mercury': '☿', 'Venus': '♀',
    'Mars': '♂', 'Jupiter': '♃', 'Saturn': '♄',
    'Uranus': '♅', 'Neptune': '♆', 'Pluto': '♇',
    'North Node': '☊', 'True Node': '☊', 'Chiron': '⚷',
    'Ceres': '⚳', 'Pallas': '⚴', 'Juno': '⚵', 'Vesta': '⚶',
}

# 关键恒星列表（Ptolemy 15星 + 四大皇家恒星 + 其他重要亮星）
# 格式: (sefstars.txt中的名称, 中文, 占星意义, 星等)
KEY_FIXED_STARS = [
    # 四大皇家恒星（Royal Stars）
    ('Regulus', '轩辕十四', '权力、荣耀、王者', 1.4),
    ('Aldebaran', '毕宿五', '军事、力量、成功', 0.9),
    ('Antares', '心宿二', '战争、激情、极端', 1.0),
    ('Fomalhaut', '北落师门', '神秘、理想、灵性', 1.2),
    # Ptolemy 15星（其余11颗）
    ('Spica', '角宿一', '才华、丰收、荣誉', 1.0),
    ('Sirius', '天狼星', '声望、燃烧、启蒙', -1.5),
    ('Capella', '五车二', '荣誉、独立、自由', 0.1),
    ('Vega', '织女星', '艺术、魅力、短暂', 0.0),
    ('Rigel', '参宿七', '技术、创造力、成功', 0.1),
    ('Betelgeuse', '参宿四', '冒险、暴力、突发', 0.5),
    ('Procyon', '南河三', '短期成功、突然衰落', 0.4),
    ('Pollux', '北河三', '勇气、恶名、法律', 1.2),
    ('Castor', '北河二', '智慧、写作、双面性', 1.6),
    ('Deneb', '天津四', '事业成就、远见', 1.3),
    ('Algol', '大陵五', '暴力、斩首、极端', 2.1),
    # 其他重要恒星
    ('Alcyone', '昴宿星', '视力、情感、悲伤', 2.9),
    ('Alhena', '井宿七', '艺术、口才、足伤', 1.9),
    ('Denebola', '五帝座一', '不幸、批评、审判', 2.1),
    ('Arcturus', '大角星', '财富、荣誉、旅行', -0.05),
    ('Acrux', '十字架二', '宗教、神秘、魔法', 0.8),
    ('Canopus', '老人星', '航行、虔诚、名声', -0.7),
    ('Markab', '壁宿一', '荣誉、旅行、危险', 2.5),
    ('Schedar', '王良一', '权威、智慧', 2.2),
    ('Hamal', '娄宿三', '暴力、残忍、领导', 2.0),
    ('Mirfak', '天船三', '冒险、勇气', 1.8),
]

# 恒星与ASC/MC合相的容许度（传统占星标准）
FIXED_STAR_CONJUNCTION_ORB = 2.0  # 度


ASPECT_NAMES = {
    0: 'Conjunction', 30: 'Semi-sextile', 45: 'Semi-square',
    60: 'Sextile', 72: 'Quintile', 90: 'Square',
    120: 'Trine', 135: 'Sesquiquadrate', 150: 'Quincunx',
    180: 'Opposition'
}

ASPECT_ORBS = {
    'Conjunction': 8.0, 'Opposition': 8.0, 'Trine': 6.0,
    'Square': 6.0, 'Sextile': 4.0, 'Quincunx': 2.0,
    'Semi-sextile': 1.5, 'Semi-square': 1.5,
    'Sesquiquadrate': 1.5, 'Quintile': 1.0,
}


def angular_distance(lon1: float, lon2: float) -> float:
    """计算两个经度之间的最短角度距离（0-180°）"""
    diff = abs(lon1 - lon2)
    return min(diff, 360 - diff)


def is_aspect(lon1: float, lon2: float, aspect_angle: float, orb: float) -> bool:
    """判断两个经度是否形成指定相位"""
    return abs(angular_distance(lon1, lon2) - aspect_angle) <= orb


def get_aspect(lon1: float, lon2: float) -> Optional[Tuple[str, float]]:
    """
    判断两个经度之间的相位
    返回: (相位名称, 容许度) 或 None
    """
    dist = angular_distance(lon1, lon2)
    for angle, name in ASPECT_NAMES.items():
        orb = ASPECT_ORBS.get(name, 2.0)
        if abs(dist - angle) <= orb:
            return name, abs(dist - angle)
    return None


# ============================================================================
# 宫位系统常量
# ============================================================================

HOUSE_SYSTEMS = {
    'Placidus': b'P',
    'Koch': b'K',
    'Equal': b'E',
    'Whole Sign': b'W',
    'Campanus': b'C',
    'Regiomontanus': b'R',
    'Porphyry': b'O',
    'Morinus': b'M',
}


def get_house_system_code(name: str) -> bytes:
    """获取宫位系统代码"""
    return HOUSE_SYSTEMS.get(name, b'P')

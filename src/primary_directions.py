"""
主方向（Primary Directions）算法模块

主方向是古典占星学中最核心的预测技法之一，基于天球自转原理：
- 出生后天球继续旋转，每旋转1°约对应1年生命
- 4分钟的出生时间差异 ≈ 1°方向弧 ≈ 1年事件偏移
- 这使得主方向成为生时校正中精度最高的技法

核心概念：
- Promissor（先行者）：被方向推进的星体/恒星，沿赤道按赤经移动
- Significator（象征者）：出生图中的关键点（ASC/MC/日/月），保持不动
- 方向弧(Arc) = RA_promissor - RA_significator
- 用钥匙(Key)换算为年龄：Ptolemy Key: 1° = 1年；Naibod Key: 0°59'08" = 1年
"""

import math
import swisseph as swe
from typing import List, Tuple, Dict, Optional
from datetime import datetime

from astro_utils import (
    datetime_to_jd, calc_ut, fixstar_ut, EPH_FLAGS,
    angular_distance, KEY_FIXED_STARS, PLANET_NAMES
)


# ============================================================================
# 钥匙（Key）定义：方向弧 → 年龄的换算率
# ============================================================================

# Ptolemy Key: 1° 方向弧 = 1年（最古老、最常用）
PTOLEMY_KEY = 1.0

# Naibod Key: 太阳平均日行度 = 0°59'08" = 0.9856°/年
NAIBOD_KEY = 0.9856

# 半弧法(Placidus)的key需要逐点计算，这里先实现Ptolemy和Naibod


# ============================================================================
# 赤道坐标转换
# ============================================================================

def ecliptic_to_equatorial(jd: float, lon: float, lat: float = 0.0) -> Tuple[float, float]:
    """
    黄道坐标 → 赤道坐标
    
    使用swisseph的cotrans函数，自动获取正确的黄赤交角
    
    Args:
        jd: Julian Day
        lon: 黄道经度 (0-360°)
        lat: 黄道纬度 (度)
    
    Returns:
        (赤经RA, 赤纬Dec)，单位：度
    """
    # 获取黄赤交角
    obliquity = swe.calc_ut(jd, 0, EPH_FLAGS)[0][0]  # 不直接获取obliquity，用cotrans
    # swisseph cotrans: 输入(经度, 纬度, 距离), 输出(赤经, 赤纬, ?)
    # 第三个参数是黄赤交角，需用负值表示从黄道转赤道
    # 实际上swe.cotrans的参数是 (lon, lat, dist, obliquity)
    # 但pyswisseph的cotrans可能接口不同，用swe.cotrans_sp更可靠
    
    # 使用 swe.calc_ut 获取 obliquity 的方法：
    # 从太阳位置计算中无法直接获取，需要用 swe.nut_equinox 或直接查表
    # 更简单的方法：使用 J2000.0 的黄赤交角 23°26'21" = 23.4392°
    # 更精确的方法：用公式计算
    
    # 精确计算黄赤交角（IAU2006简化公式）
    T = (jd - 2451545.0) / 36525.0  # 儒略世纪数
    obliquity = 23.4392911 - 0.0130042 * T - 1.64e-7 * T * T
    
    # 黄道 → 赤道转换
    xxe = lon
    yye = lat
    
    # 转换为弧度
    lon_rad = math.radians(xxe)
    lat_rad = math.radians(yye)
    obl_rad = math.radians(obliquity)
    
    # 赤纬 Dec
    sin_dec = math.sin(lat_rad) * math.cos(obl_rad) + math.cos(lat_rad) * math.sin(obl_rad) * math.sin(lon_rad)
    dec = math.degrees(math.asin(sin_dec))
    
    # 赤经 RA
    y = math.sin(lon_rad) * math.cos(obl_rad) - math.tan(lat_rad) * math.sin(obl_rad)
    x = math.cos(lon_rad)
    ra = math.degrees(math.atan2(y, x)) % 360
    
    return ra, dec


def get_obliquity(jd: float) -> float:
    """计算黄赤交角（度）"""
    T = (jd - 2451545.0) / 36525.0
    return 23.4392911 - 0.0130042 * T - 1.64e-7 * T * T


def ra_to_arc_ratio(jd: float, ra: float, dec: float, latitude: float) -> float:
    """
    计算赤经 → 弧长转换比率
    
    对于主方向，需要考虑天体在观测地纬度下的半弧（semi-arc）
    这是 Placidus key 的核心计算
    
    简化版本：直接使用 Ptolemy key（1°RA = 1°Arc = 1年）
    修正版本：考虑天体赤纬和地理纬度的修正
    
    Args:
        jd: Julian Day
        ra: 赤经 (度)
        dec: 赤纬 (度)
        latitude: 观测地纬度 (度)
    
    Returns:
        弧长修正系数
    """
    # 对于 Ptolemy Key，直接返回1.0
    # 对于 Placidus/半弧法，需要更复杂的计算
    # 当前先实现 Ptolemy Key
    return 1.0


# ============================================================================
# 主方向计算核心
# ============================================================================

class PrimaryDirectionEngine:
    """
    主方向计算引擎
    
    用法：
        engine = PrimaryDirectionEngine(natal_jd, natal_planets, latitude)
        directions = engine.compute_all_directions()
        hits = engine.find_direction_hits(event_age, orb=1.0)
    """
    
    # 用于方向推进的行星（promissors）
    PROMISSOR_PLANETS = [
        swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS, swe.MARS,
        swe.JUPITER, swe.SATURN, swe.URANUS, swe.NEPTUNE, swe.PLUTO,
        swe.CHIRON, swe.MEAN_NODE,
    ]
    
    # 作为目标点的星体（significators）——通常是光体和角点
    SIGNIFICATOR_NAMES = ['Asc', 'MC', 'Sun', 'Moon', 'DSC', 'IC']
    
    # 重要的相位角度（主方向中只使用主要相位）
    ASPECT_ANGLES = {
        'Conjunction': 0,
        'Opposition': 180,
        'Trine': 120,
        'Square': 90,
        'Sextile': 60,
    }
    
    def __init__(
        self,
        natal_jd: float,
        natal_planets: dict,  # {name: Planet}
        natal_axes: dict,     # {name: Planet} for ASC/MC/DSC/IC
        latitude: float,
        key: str = 'ptolemy',
    ):
        """
        Args:
            natal_jd: 出生时间 Julian Day
            natal_planets: 本命行星字典 {name: Planet对象}
            natal_axes: 本命四轴字典 {name: Planet对象}
            latitude: 出生地纬度
            key: 换算钥匙 ('ptolemy' or 'naibod')
        """
        self.natal_jd = natal_jd
        self.natal_planets = natal_planets
        self.natal_axes = natal_axes
        self.latitude = latitude
        
        if key == 'naibod':
            self.key_value = NAIBOD_KEY
        else:
            self.key_value = PTOLEMY_KEY
        
        # 计算本命所有点的赤道坐标
        self._natal_equatorial = {}
        self._compute_natal_equatorial()
        
        # 计算恒星的赤道坐标
        self._star_equatorial = {}
        self._compute_star_equatorial()
    
    def _compute_natal_equatorial(self):
        """计算本命所有点的赤道坐标"""
        # 四轴
        for name, planet in self.natal_axes.items():
            ra, dec = ecliptic_to_equatorial(self.natal_jd, planet.longitude, 0.0)
            self._natal_equatorial[name] = {'ra': ra, 'dec': dec, 'lon': planet.longitude}
        
        # 行星
        for name, planet in self.natal_planets.items():
            ra, dec = ecliptic_to_equatorial(self.natal_jd, planet.longitude, planet.latitude)
            self._natal_equatorial[name] = {'ra': ra, 'dec': dec, 'lon': planet.longitude}
    
    def _compute_star_equatorial(self):
        """计算关键恒星的赤道坐标"""
        for star_name, cn_name, meaning, mag in KEY_FIXED_STARS:
            try:
                result = fixstar_ut(star_name, self.natal_jd)
                lon = result[0][0]
                lat = result[0][1]
                ra, dec = ecliptic_to_equatorial(self.natal_jd, lon, lat)
                self._star_equatorial[star_name] = {
                    'ra': ra, 'dec': dec, 'lon': lon, 'lat': lat,
                    'cn': cn_name, 'meaning': meaning, 'magnitude': mag,
                }
            except Exception:
                continue
    
    def compute_direction_arc(
        self, promissor_ra: float, promissor_dec: float,
        significator_ra: float, significator_dec: float,
        aspect_angle: float = 0,
        converse: bool = False,
    ) -> float:
        """
        计算方向弧（度数）
        
        Arc = RA_promissor - RA_significator (考虑相位角度)
        
        直接方向(Direct): promissor在significator之后上升
        逆方向(Converse): promissor在significator之前上升
        
        Args:
            promissor_ra: 先行者赤经
            promissor_dec: 先行者赤纬
            significator_ra: 象征者赤经
            significator_dec: 象征者赤纬
            aspect_angle: 相位角度 (0=合相, 90=刑, 120=三合, etc.)
            converse: 是否逆方向
        
        Returns:
            方向弧（度数），正数表示直接方向
        """
        # 修正后的significator赤经（考虑相位角度）
        # 相位角度也需要转到赤经空间
        # 简化处理：直接在RA空间上加减相位角度
        # 更精确的处理需要考虑赤纬，但Ptolemy的简化方法就是这样
        adjusted_sig_ra = (significator_ra + aspect_angle) % 360
        
        if converse:
            # 逆方向：promissor在significator之前上升
            arc = (significator_ra - promissor_ra + aspect_angle) % 360
            if arc > 180:
                arc = arc - 360
        else:
            # 直接方向：promissor在significator之后上升
            arc = (promissor_ra - adjusted_sig_ra) % 360
            if arc > 180:
                arc = arc - 360
        
        return arc
    
    def arc_to_age(self, arc: float) -> float:
        """方向弧（度）→ 年龄（年）"""
        return abs(arc) / self.key_value
    
    def age_to_arc(self, age: float) -> float:
        """年龄（年）→ 方向弧（度）"""
        return age * self.key_value
    
    def compute_all_directions(
        self, include_stars: bool = True, include_converse: bool = True,
    ) -> List[dict]:
        """
        计算所有主方向弧
        
        Returns:
            方向列表，每项包含：
            - promissor: 先行者名称
            - significator: 象征者名称
            - aspect: 相位类型
            - arc: 方向弧（度）
            - age: 对应年龄（年）
            - converse: 是否逆方向
        """
        directions = []
        
        # 构建promissor列表（行星 + 恒星）
        promissors = {}
        for pid in self.PROMISSOR_PLANETS:
            name = PLANET_NAMES.get(pid, f'Planet_{pid}')
            if name in self._natal_equatorial:
                promissors[name] = self._natal_equatorial[name]
        
        if include_stars:
            for star_name, data in self._star_equatorial.items():
                promissors[f'★{star_name}'] = data
        
        # 构建significator列表
        significators = {}
        for name in self.SIGNIFICATOR_NAMES:
            if name in self._natal_equatorial:
                significators[name] = self._natal_equatorial[name]
        
        # 计算所有组合
        for p_name, p_data in promissors.items():
            for s_name, s_data in significators.items():
                # 跳过自身合相
                if p_name == s_name:
                    continue
                
                for asp_name, asp_angle in self.ASPECT_ANGLES.items():
                    # 直接方向
                    arc = self.compute_direction_arc(
                        p_data['ra'], p_data['dec'],
                        s_data['ra'], s_data['dec'],
                        asp_angle, converse=False
                    )
                    age = self.arc_to_age(arc)
                    
                    if 0 <= age <= 90:  # 只保留0-90岁的方向
                        directions.append({
                            'promissor': p_name,
                            'significator': s_name,
                            'aspect': asp_name,
                            'arc': round(arc, 4),
                            'age': round(age, 2),
                            'converse': False,
                        })
                    
                    # 逆方向
                    if include_converse:
                        arc_c = self.compute_direction_arc(
                            p_data['ra'], p_data['dec'],
                            s_data['ra'], s_data['dec'],
                            asp_angle, converse=True
                        )
                        age_c = self.arc_to_age(arc_c)
                        
                        if 0 <= age_c <= 90:
                            directions.append({
                                'promissor': p_name,
                                'significator': s_name,
                                'aspect': asp_name,
                                'arc': round(arc_c, 4),
                                'age': round(age_c, 2),
                                'converse': True,
                            })
        
        # 按年龄排序
        directions.sort(key=lambda d: d['age'])
        return directions
    
    def find_directions_at_age(
        self, target_age: float, orb_years: float = 1.0,
        include_stars: bool = True,
    ) -> List[dict]:
        """
        找出在指定年龄（±orb_years）内触发的所有主方向
        
        Args:
            target_age: 目标年龄（年）
            orb_years: 容许度（年），默认±1年
            include_stars: 是否包含恒星
        
        Returns:
            命中的方向列表
        """
        all_dirs = self.compute_all_directions(include_stars=include_stars)
        
        hits = []
        for d in all_dirs:
            if abs(d['age'] - target_age) <= orb_years:
                hit = d.copy()
                hit['orb_years'] = round(abs(d['age'] - target_age), 2)
                # 计算权重：涉及角点=高权重，恒星=中权重
                weight = 1.0
                if d['significator'] in ['Asc', 'MC']:
                    weight = 2.0
                if d['promissor'].startswith('★'):
                    weight *= 1.5  # 恒星方向权重加成
                if d['aspect'] in ['Conjunction', 'Opposition']:
                    weight *= 1.5
                if d['converse']:
                    weight *= 0.7  # 逆方向略低权重
                hit['weight'] = round(weight, 2)
                hits.append(hit)
        
        return hits


# ============================================================================
# 便捷函数
# ============================================================================

def compute_primary_directions_for_chart(chart, key: str = 'ptolemy') -> List[dict]:
    """
    为已有星盘计算主方向
    
    Args:
        chart: NatalChart对象
        key: 换算钥匙 ('ptolemy' or 'naibod')
    
    Returns:
        所有主方向列表
    """
    # 构建axes字典
    axes = {}
    if chart.asc:
        axes['Asc'] = chart.asc
    if chart.mc:
        axes['MC'] = chart.mc
    if chart.dsc:
        axes['DSC'] = chart.dsc
    if chart.ic:
        axes['IC'] = chart.ic
    
    engine = PrimaryDirectionEngine(
        natal_jd=chart.julian_day,
        natal_planets=chart.planets,
        natal_axes=axes,
        latitude=chart.latitude,
        key=key,
    )
    
    return engine.compute_all_directions(include_stars=True, include_converse=True)


def find_primary_direction_hits(
    chart, event_age: float, orb_years: float = 1.0, key: str = 'ptolemy'
) -> List[dict]:
    """
    找出在指定年龄触发的所有主方向
    
    Args:
        chart: NatalChart对象
        event_age: 事件年龄（年）
        orb_years: 容许度（年）
        key: 换算钥匙
    
    Returns:
        命中的方向列表
    """
    axes = {}
    if chart.asc:
        axes['Asc'] = chart.asc
    if chart.mc:
        axes['MC'] = chart.mc
    if chart.dsc:
        axes['DSC'] = chart.dsc
    if chart.ic:
        axes['IC'] = chart.ic
    
    engine = PrimaryDirectionEngine(
        natal_jd=chart.julian_day,
        natal_planets=chart.planets,
        natal_axes=axes,
        latitude=chart.latitude,
        key=key,
    )
    
    return engine.find_directions_at_age(event_age, orb_years, include_stars=True)

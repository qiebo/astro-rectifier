"""
星盘SVG可视化模块
生成专业的圆形星盘图，显示行星位置、宫位线、相位连线
"""

import math
from typing import Dict, List, Tuple, Optional

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from natal_chart import NatalChart, Planet, House, Aspect
from astro_utils import ZODIAC_SIGNS, ZODIAC_SYMBOLS


# ============================================================================
# SVG 星盘生成器
# ============================================================================

class ChartRenderer:
    """星盘SVG渲染器"""

    # 颜色方案
    COLORS = {
        'bg': '#1a1a2e',
        'circle': '#e0d5c1',
        'circle_inner': '#c4b69c',
        'zodiac_ring': '#2d2d44',
        'house_line': '#8a8a9a',
        'planet_dot': '#ffdd57',
        'text': '#e0d5c1',
        'text_dim': '#8a8a9a',
        'aspect_conjunction': '#ff6b6b',
        'aspect_opposition': '#ff6b6b',
        'aspect_trine': '#51cf66',
        'aspect_square': '#ff922b',
        'aspect_sextile': '#339af0',
        'aspect_default': '#868e96',
        'fire': '#ff6b6b',
        'earth': '#82c91e',
        'air': '#339af0',
        'water': '#845ef7',
    }

    # 行星符号
    PLANET_SYMBOLS = {
        'Sun': '☉', 'Moon': '☽', 'Mercury': '☿', 'Venus': '♀',
        'Mars': '♂', 'Jupiter': '♃', 'Saturn': '♄',
        'Uranus': '♅', 'Neptune': '♆', 'Pluto': '♇',
        'North Node': '☊', 'Chiron': '⚷', 'ASC': 'ASC', 'MC': 'MC',
    }

    # 星座符号
    ZODIAC_SYMBOLS = ['♈', '♉', '♊', '♋', '♌', '♍', '♎', '♏', '♐', '♑', '♒', '♓']

    ASPECT_COLORS = {
        'Conjunction': '#ff6b6b',
        'Opposition': '#ff6b6b',
        'Trine': '#51cf66',
        'Square': '#ff922b',
        'Sextile': '#339af0',
    }

    def __init__(self, width: int = 600, height: int = 600):
        self.width = width
        self.height = height
        self.cx = width / 2
        self.cy = height / 2
        self.outer_r = min(width, height) / 2 - 30
        self.zodiac_r = self.outer_r - 25
        self.inner_r = self.outer_r - 60
        self.planet_r = self.outer_r - 90
        self.aspect_r = self.outer_r - 100

    def render(self, chart: NatalChart) -> str:
        """渲染完整星盘SVG"""
        parts = []
        parts.append(self._svg_header())
        parts.append(self._draw_background())
        parts.append(self._draw_zodiac_ring(chart))
        parts.append(self._draw_house_lines(chart))
        parts.append(self._draw_aspect_lines(chart))
        parts.append(self._draw_planets(chart))
        parts.append(self._draw_axes(chart))
        parts.append(self._draw_info(chart))
        parts.append('</svg>')
        return '\n'.join(parts)

    def _svg_header(self) -> str:
        return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}"
     width="{self.width}" height="{self.height}" style="background: {self.COLORS['bg']}; font-family: 'Segoe UI', sans-serif;">'''

    def _draw_background(self) -> str:
        """绘制外圈和内圈"""
        o_r = self.outer_r
        z_r = self.zodiac_r
        i_r = self.inner_r
        cx, cy = self.cx, self.cy

        return f'''
    <circle cx="{cx}" cy="{cy}" r="{o_r}" fill="none" stroke="{self.COLORS['circle']}" stroke-width="2"/>
    <circle cx="{cx}" cy="{cy}" r="{z_r}" fill="none" stroke="{self.COLORS['circle']}" stroke-width="1"/>
    <circle cx="{cx}" cy="{cy}" r="{i_r}" fill="none" stroke="{self.COLORS['circle_inner']}" stroke-width="1"/>'''

    def _draw_zodiac_ring(self, chart: NatalChart) -> str:
        """绘制星座环"""
        parts = []
        cx, cy = self.cx, self.cy
        r1 = self.zodiac_r
        r2 = self.outer_r

        for i in range(12):
            # 星座分界线
            angle = math.radians(i * 30 - 90)  # 从白羊座0°开始，逆时针
            x1 = cx + r1 * math.cos(angle)
            y1 = cy + r1 * math.sin(angle)
            x2 = cx + r2 * math.cos(angle)
            y2 = cy + r2 * math.sin(angle)
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{self.COLORS["circle"]}" stroke-width="0.5"/>')

            # 星座符号
            mid_angle = math.radians(i * 30 + 15 - 90)
            mid_r = (r1 + r2) / 2
            tx = cx + mid_r * math.cos(mid_angle)
            ty = cy + mid_r * math.sin(mid_angle)

            element_colors = {
                'fire': self.COLORS['fire'], 'earth': self.COLORS['earth'],
                'air': self.COLORS['air'], 'water': self.COLORS['water'],
            }
            elements = ['fire', 'earth', 'air', 'water', 'fire', 'earth',
                        'air', 'water', 'fire', 'earth', 'air', 'water']
            color = element_colors.get(elements[i], self.COLORS['text'])

            parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-size="16" fill="{color}">{self.ZODIAC_SYMBOLS[i]}</text>')

        return '\n    '.join(parts)

    def _draw_house_lines(self, chart: NatalChart) -> str:
        """绘制宫位线"""
        parts = []
        cx, cy = self.cx, self.cy
        r1 = self.inner_r
        r2 = self.zodiac_r

        for h in chart.houses:
            # 宫位线角度（需要转换：占星经度 → SVG角度）
            angle = self._longitude_to_angle(h.cusp)
            x1 = cx + r1 * math.cos(angle)
            y1 = cy + r1 * math.sin(angle)
            x2 = cx + r2 * math.cos(angle)
            y2 = cy + r2 * math.sin(angle)

            # 主要宫位（角宫1/4/7/10）用粗线
            is_angle = h.number in [1, 4, 7, 10]
            sw = 1.5 if is_angle else 0.5
            color = self.COLORS['text'] if is_angle else self.COLORS['text_dim']

            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                        f'stroke="{color}" stroke-width="{sw}"/>')

            # 宫位编号
            mid_angle = self._longitude_to_angle(
                (h.cusp + chart.houses[h.number % 12].cusp) / 2
                if h.number < 12 else (h.cusp + chart.houses[0].cusp + 360) / 2
            )
            num_r = self.inner_r - 15
            nx = cx + num_r * math.cos(mid_angle)
            ny = cy + num_r * math.sin(mid_angle)
            parts.append(f'<text x="{nx:.1f}" y="{ny:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-size="10" fill="{self.COLORS["text_dim"]}">{h.number}</text>')

        return '\n    '.join(parts)

    def _draw_aspect_lines(self, chart: NatalChart) -> str:
        """绘制相位连线"""
        parts = []
        cx, cy = self.cx, self.cy

        # 只绘制主要相位
        major_aspects = [a for a in chart.aspects
                        if a.aspect_type in ['Conjunction', 'Opposition', 'Trine', 'Square', 'Sextile']
                        and a.orb <= 6.0
                        and not a.planet1.startswith(('ASC', 'MC', 'DSC', 'IC'))
                        and not a.planet2.startswith(('ASC', 'MC', 'DSC', 'IC'))]

        # 限制显示数量
        shown = set()
        for a in major_aspects[:30]:
            key = tuple(sorted([a.planet1, a.planet2]))
            if key in shown:
                continue
            shown.add(key)

            p1 = chart.planets.get(a.planet1)
            p2 = chart.planets.get(a.planet2)
            if not p1 or not p2:
                continue

            x1 = cx + self.aspect_r * math.cos(self._longitude_to_angle(p1.longitude))
            y1 = cy + self.aspect_r * math.sin(self._longitude_to_angle(p1.longitude))
            x2 = cx + self.aspect_r * math.cos(self._longitude_to_angle(p2.longitude))
            y2 = cy + self.aspect_r * math.sin(self._longitude_to_angle(p2.longitude))

            color = self.ASPECT_COLORS.get(a.aspect_type, self.COLORS['aspect_default'])
            dash = 'stroke-dasharray="4,2"' if a.aspect_type in ['Sextile', 'Square'] else ''
            opacity = max(0.15, 1 - a.orb / 6.0)

            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                        f'stroke="{color}" stroke-width="0.8" opacity="{opacity:.2f}" {dash}/>')

        return '\n    '.join(parts)

    def _draw_planets(self, chart: NatalChart) -> str:
        """绘制行星"""
        parts = []
        cx, cy = self.cx, self.cy

        # 避免行星重叠的简单偏移算法
        planet_positions = []
        for name, p in chart.planets.items():
            if p.id > 100:  # 跳过四轴
                continue
            planet_positions.append((name, p.longitude, p.retrograde))

        # 按经度排序，检测重叠
        planet_positions.sort(key=lambda x: x[1])
        adjusted = self._adjust_overlapping(planet_positions, min_gap=8)

        for name, adj_lon, retro in adjusted:
            angle = self._longitude_to_angle(adj_lon)
            px = cx + self.planet_r * math.cos(angle)
            py = cy + self.planet_r * math.sin(angle)

            symbol = self.PLANET_SYMBOLS.get(name, '?')
            color = self.COLORS['planet_dot']

            # 逆行行星用不同颜色
            if retro:
                color = '#ff922b'

            # 行星符号
            parts.append(f'<text x="{px:.1f}" y="{py:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-size="13" fill="{color}" font-weight="bold">{symbol}</text>')

            # 行星名字缩写（小字）
            abbr = name[:2]
            nx = px + 12 * math.cos(angle)
            ny = py + 12 * math.sin(angle)
            parts.append(f'<text x="{nx:.1f}" y="{ny:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-size="7" fill="{self.COLORS["text_dim"]}">{abbr}</text>')

        return '\n    '.join(parts)

    def _draw_axes(self, chart: NatalChart) -> str:
        """绘制四轴（ASC/DSC/MC/IC）"""
        parts = []
        cx, cy = self.cx, self.cy
        r1 = self.inner_r - 5
        r2 = self.outer_r + 5

        axes = [
            ('ASC', chart.asc, '#ff6b6b', 'ASC'),
            ('MC', chart.mc, '#339af0', 'MC'),
            ('DSC', chart.dsc, '#ff6b6b', 'DSC'),
            ('IC', chart.ic, '#339af0', 'IC'),
        ]

        for name, planet, color, label in axes:
            if not planet:
                continue

            angle = self._longitude_to_angle(planet.longitude)
            x1 = cx + r1 * math.cos(angle)
            y1 = cy + r1 * math.sin(angle)
            x2 = cx + (self.outer_r + 20) * math.cos(angle)
            y2 = cy + (self.outer_r + 20) * math.sin(angle)

            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                        f'stroke="{color}" stroke-width="1.5" stroke-dasharray="6,3"/>')

            # 标签
            lx = cx + (self.outer_r + 28) * math.cos(angle)
            ly = cy + (self.outer_r + 28) * math.sin(angle)
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-size="10" fill="{color}" font-weight="bold">{label}</text>')

        return '\n    '.join(parts)

    def _draw_info(self, chart: NatalChart) -> str:
        """绘制星盘信息"""
        parts = []
        x, y = 15, 20

        dt_str = chart.original_datetime.strftime('%Y-%m-%d %H:%M')
        parts.append(f'<text x="{x}" y="{y}" font-size="12" fill="{self.COLORS["text"]}">'
                    f'{dt_str}</text>')
        parts.append(f'<text x="{x}" y="{y+16}" font-size="10" fill="{self.COLORS["text_dim"]}">'
                    f'Lat {chart.latitude:.2f}° Lon {chart.longitude:.2f}° | {chart.house_system}</text>')

        # 行星列表
        y_start = self.height - 180
        parts.append(f'<text x="{x}" y="{y_start}" font-size="10" fill="{self.COLORS["text"]}" font-weight="bold">行星位置:</text>')

        planet_order = ['Sun', 'Moon', 'Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto']
        for i, name in enumerate(planet_order):
            if name in chart.planets:
                p = chart.planets[name]
                symbol = self.PLANET_SYMBOLS.get(name, '?')
                rx = ' ℞' if p.retrograde else ''
                text = f'{symbol} {name}{rx}: {int(p.sign_degree)}°{p.sign[:3]} H{p.house}'
                yy = y_start + 16 + i * 15
                parts.append(f'<text x="{x}" y="{yy}" font-size="9" fill="{self.COLORS["text_dim"]}">{text}</text>')

        return '\n    '.join(parts)

    def _longitude_to_angle(self, longitude: float) -> float:
        """
        将黄道经度转换为SVG绘图角度

        占星经度：0° = 白羊座0°（春分点），逆时针增加
        SVG角度：0° = 右侧（3点钟方向），顺时针增加

        转换：SVG角度 = 90° - 占星经度（取模360°）
        注意：ASC通常在左侧（9点钟方向），所以需要翻转
        """
        # ASC在左侧：角度 = -(longitude - 90) = 90 - longitude
        angle_deg = 90 - longitude
        angle_rad = math.radians(angle_deg % 360)
        return angle_rad

    def _adjust_overlapping(
        self, positions: List[Tuple[str, float, bool]], min_gap: float = 8
    ) -> List[Tuple[str, float, bool]]:
        """调整重叠的行星位置"""
        if not positions:
            return positions

        adjusted = list(positions)
        for _ in range(10):  # 最多迭代10次
            moved = False
            for i in range(len(adjusted)):
                for j in range(i + 1, len(adjusted)):
                    diff = abs(adjusted[i][1] - adjusted[j][1])
                    if diff > 180:
                        diff = 360 - diff
                    if diff < min_gap:
                        # 向两边推开
                        push = (min_gap - diff) / 2 + 0.5
                        name_i, lon_i, rx_i = adjusted[i]
                        name_j, lon_j, rx_j = adjusted[j]
                        adjusted[i] = (name_i, (lon_i - push) % 360, rx_i)
                        adjusted[j] = (name_j, (lon_j + push) % 360, rx_j)
                        moved = True
            if not moved:
                break

        return adjusted


def render_chart_svg(chart: NatalChart, width: int = 600, height: int = 600) -> str:
    """便捷函数：渲染星盘SVG"""
    renderer = ChartRenderer(width, height)
    return renderer.render(chart)

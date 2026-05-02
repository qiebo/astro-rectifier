"""
占星生时校正系统 - Flask Web应用
"""

import sys
import os
import json
from datetime import datetime, timedelta

# 确保路径正确
_web_dir = os.path.dirname(os.path.abspath(__file__))
_project_dir = os.path.dirname(_web_dir)
_src_dir = os.path.join(_project_dir, 'src')

sys.path.insert(0, _src_dir)
sys.path.insert(0, _web_dir)

from flask import Flask, render_template, request, jsonify, session

from astro_utils import format_longitude, ZODIAC_SIGNS, ZODIAC_ELEMENTS

from natal_chart import create_chart
from progressions import ProgressionEngine, find_major_returns
from rectification import RectificationEngine, LifeEvent, EventCategory
from geocoder import search_city, get_coordinates, get_timezone_info, get_city_list_for_frontend
from chart_svg import render_chart_svg

app = Flask(__name__)
app.secret_key = 'astro-rectification-2026'

# ============================================================================
# 路由
# ============================================================================

@app.route('/')
def index():
    """首页：出生信息输入"""
    return render_template('index.html')


@app.route('/api/search_city', methods=['GET'])
def api_search_city():
    """城市搜索API"""
    query = request.args.get('q', '')
    if len(query) < 1:
        return jsonify([])

    results = search_city(query)
    return jsonify([{
        'label': r[0],
        'cn': r[1],
        'en': r[2],
        'lat': r[3],
        'lon': r[4],
    } for r in results])


@app.route('/api/rectify', methods=['POST'])
def api_rectify():
    """生时校正API"""
    try:
        data = request.json

        # 解析输入
        birth_date = data.get('birth_date')  # "1990-01-01"
        birth_time = data.get('birth_time')  # "14:00"
        city_query = data.get('city', '')
        lat = data.get('lat')
        lon = data.get('lon')
        events_data = data.get('events', [])

        # 验证输入
        if not birth_date or not birth_time:
            return jsonify({'error': '请填写出生日期和时间'}), 400

        # 解析时间
        date_parts = birth_date.split('-')
        time_parts = birth_time.split(':')
        year, month, day = int(date_parts[0]), int(date_parts[1]), int(date_parts[2])
        hour, minute = int(time_parts[0]), int(time_parts[1])

        # 解析地点
        if lat is None or lon is None:
            if city_query:
                coords = get_coordinates(city_query)
                if coords:
                    lat, lon = coords[0], coords[1]
                else:
                    return jsonify({'error': f'无法找到城市: {city_query}'}), 400
            else:
                return jsonify({'error': '请选择出生地点'}), 400

        birth_dt = datetime(year, month, day, hour, minute)

        # 获取出生时刻的历史时区
        tz_info = get_timezone_info(lat, lon, birth_dt)
        tz_offset = tz_info['offset']
        tz_name = tz_info['timezone_name']

        # 解析事件
        events = []
        for e in events_data:
            try:
                ed = e.get('date', '').split('-')
                events.append(LifeEvent(
                    date=datetime(int(ed[0]), int(ed[1]), int(ed[2])),
                    category=EventCategory(e.get('category', 'other')),
                    description=e.get('description', ''),
                    confidence=e.get('confidence', 1.0),
                ))
            except (ValueError, IndexError):
                continue

        # 先排一个粗略的盘
        rough_chart = create_chart(
            year=year, month=month, day=day,
            hour=hour, minute=minute,
            latitude=lat, longitude=lon,
            timezone_offset=tz_offset,
            timezone_name=tz_name,
        )

        rough_svg = render_chart_svg(rough_chart)

        # 如果有事件，执行校正
        rect_result = None
        corrected_chart = None
        corrected_svg = None

        if events and len(events) >= 3:
            engine = RectificationEngine(
                latitude=lat, longitude=lon,
                timezone_offset=tz_offset,
                timezone_name=tz_name,
                scan_range_minutes=120,
                step_minutes=1,
            )
            rect_result = engine.rectificate(birth_dt, events)

            # 用校正后的时间排盘
            best_time = rect_result.best_time.time
            corrected_chart = create_chart(
                year=best_time.year, month=best_time.month, day=best_time.day,
                hour=best_time.hour, minute=best_time.minute,
                latitude=lat, longitude=lon,
                timezone_offset=tz_offset,
                timezone_name=tz_name,
            )
            corrected_svg = render_chart_svg(corrected_chart)

        # 准备返回数据
        result = {
            'rough_chart': _chart_to_dict(rough_chart),
            'rough_svg': rough_svg,
        }

        if rect_result and corrected_chart:
            # 校正信息
            result['rectification'] = {
                'original_time': rect_result.rough_time.strftime('%H:%M'),
                'corrected_time': rect_result.best_time.time.strftime('%H:%M:%S'),
                'score': round(rect_result.best_time.total_score, 2),
                'confidence': round(rect_result.confidence, 1),
                'top_candidates': [
                    {'time': c.time.strftime('%H:%M:%S'), 'score': round(c.total_score, 2)}
                    for c in rect_result.top_candidates[:5]
                ],
                'evidence': rect_result.best_time.details[:15],
                'warnings': rect_result.warnings,
            }
            result['corrected_chart'] = _chart_to_dict(corrected_chart)
            result['corrected_svg'] = corrected_svg

            # 存入session供后续使用
            session['corrected_time'] = rect_result.best_time.time.strftime('%Y-%m-%d %H:%M:%S')
            session['lat'] = lat
            session['lon'] = lon
            session['tz_offset'] = tz_offset
            session['tz_name'] = tz_name

        return jsonify(result)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/predict', methods=['POST'])
def api_predict():
    """未来推算API"""
    try:
        data = request.json
        chart_data = data.get('chart')
        years = data.get('years', 3)

        if not chart_data:
            return jsonify({'error': '缺少星盘数据'}), 400

        # 重建星盘
        lat = chart_data.get('latitude', 31.23)
        lon = chart_data.get('longitude', 121.47)
        dt_str = chart_data.get('datetime', '')
        tz = chart_data.get('tz_offset', 8.0)
        tz_name = chart_data.get('timezone_name')

        parts = dt_str.replace('-', ' ').replace(':', ' ').split()
        chart = create_chart(
            year=int(parts[0]), month=int(parts[1]), day=int(parts[2]),
            hour=int(parts[3]), minute=int(parts[4]),
            latitude=lat, longitude=lon,
            timezone_offset=tz,
            timezone_name=tz_name,
        )

        prog_engine = ProgressionEngine(chart)

        # 主要人生周期
        returns = find_major_returns(chart)
        returns_data = []
        for name, dt in returns.items():
            age = (dt - chart.original_datetime).days / 365.25
            returns_data.append({
                'name': name,
                'date': dt.strftime('%Y-%m-%d'),
                'age': round(age),
            })

        # 每年推算
        current_year = datetime.now().year
        yearly = []
        for y in range(current_year, current_year + years):
            report = prog_engine.generate_prediction_report(
                datetime(y, 7, 1),
                include_transits=True,
                include_progressions=True,
                include_solar_arc=True,
                include_firdaria=True,
            )
            yearly.append({
                'year': y,
                'report': report,
            })

        return jsonify({
            'returns': returns_data,
            'yearly': yearly,
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/chart_svg', methods=['POST'])
def api_chart_svg():
    """生成星盘SVG"""
    try:
        data = request.json
        year = data['year']
        month = data['month']
        day = data['day']
        hour = data['hour']
        minute = data['minute']
        lat = data.get('lat', 39.9)
        lon = data.get('lon', 116.4)
        tz = data.get('tz', 8.0)
        tz_name = data.get('timezone_name')

        chart = create_chart(
            year=year, month=month, day=day,
            hour=hour, minute=minute,
            latitude=lat, longitude=lon,
            timezone_offset=tz,
            timezone_name=tz_name,
        )

        svg = render_chart_svg(chart, width=700, height=700)
        return jsonify({'svg': svg})

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# 辅助函数
# ============================================================================

def _chart_to_dict(chart) -> dict:
    """将星盘对象转为JSON可序列化的字典"""
    planets = {}
    for name, p in chart.planets.items():
        planets[name] = {
            'name': p.name,
            'symbol': p.symbol,
            'longitude': round(p.longitude, 2),
            'sign': p.sign,
            'sign_degree': round(p.sign_degree, 2),
            'house': p.house,
            'retrograde': p.retrograde,
            'formatted': format_longitude(p.longitude),
        }

    houses = []
    for h in chart.houses:
        houses.append({
            'number': h.number,
            'cusp': round(h.cusp, 2),
            'sign': h.sign,
            'formatted': format_longitude(h.cusp),
        })

    aspects = []
    for a in chart.aspects:
        if a.aspect_type in ['Conjunction', 'Opposition', 'Trine', 'Square', 'Sextile']:
            aspects.append({
                'planet1': a.planet1,
                'planet2': a.planet2,
                'type': a.aspect_type,
                'orb': round(a.orb, 1),
            })

    return {
        'datetime': chart.original_datetime.strftime('%Y-%m-%d %H:%M:%S'),
        'latitude': chart.latitude,
        'longitude': chart.longitude,
        'tz_offset': chart.timezone_offset,
        'timezone_offset': chart.timezone_offset,
        'timezone_name': chart.timezone_name,
        'house_system': chart.house_system,
        'planets': planets,
        'houses': houses,
        'aspects': aspects[:30],
        'asc': {
            'sign': chart.asc.sign,
            'formatted': format_longitude(chart.asc.longitude),
        } if chart.asc else None,
        'mc': {
            'sign': chart.mc.sign,
            'formatted': format_longitude(chart.mc.longitude),
        } if chart.mc else None,
        'sun_sign': chart.sun_sign,
        'moon_sign': chart.moon_sign,
        'asc_sign': chart.asc_sign,
    }


# ============================================================================
# 启动
# ============================================================================

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)

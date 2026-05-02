"""
占星生时校正 Skill 运行器
供AI Agent通过Bash调用，接收JSON输入，输出JSON结果
"""
import sys
import os
import json
from datetime import datetime, timedelta

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')
if hasattr(sys.stdin, 'reconfigure'):
    sys.stdin.reconfigure(encoding='utf-8-sig')

# 路径设置: 从 .workbuddy/skills/astro-rectifier/ 回到项目根目录
_script_dir = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.normpath(os.path.join(_script_dir, '..', '..', '..'))
_src_dir = os.path.join(_project_root, 'src')
sys.path.insert(0, _src_dir)

from natal_chart import create_chart, format_longitude
from rectification import RectificationEngine, LifeEvent, EventCategory
from progressions import ProgressionEngine, find_major_returns
from astro_utils import ephemeris_status

# 尝试导入geocoder（在web目录）
_web_dir = os.path.join(_project_root, 'web')
sys.path.insert(0, _web_dir)
try:
    from geocoder import get_coordinates, search_city
except ImportError:
    get_coordinates = None
    search_city = None

def chart_to_dict(chart):
    """将星盘对象转为字典"""
    result = {
        'datetime': chart.original_datetime.strftime('%Y-%m-%d %H:%M:%S'),
        'latitude': chart.latitude,
        'longitude': chart.longitude,
        'timezone_offset': chart.timezone_offset,
        'timezone_name': chart.timezone_name,
        'sun_sign': chart.sun_sign,
        'moon_sign': chart.moon_sign,
        'asc_sign': chart.asc_sign,
        'mc_sign': chart.mc_sign,
        'planets': {},
        'houses': [],
        'aspects': [],
        'fixed_star_conjunctions': [],
    }
    
    for name, p in chart.planets.items():
        result['planets'][name] = {
            'name': p.name,
            'symbol': p.symbol,
            'sign': p.sign,
            'sign_degree': round(p.sign_degree, 2),
            'house': p.house,
            'retrograde': p.retrograde,
            'longitude': round(p.longitude, 2),
            'formatted': format_longitude(p.longitude),
        }
    
    for h in chart.houses:
        result['houses'].append({
            'number': h.number,
            'sign': h.sign,
            'cusp': round(h.cusp, 2),
            'formatted': format_longitude(h.cusp),
        })
    
    for a in chart.aspects:
        if a.aspect_type in ['Conjunction', 'Opposition', 'Trine', 'Square', 'Sextile']:
            result['aspects'].append({
                'planet1': a.planet1,
                'planet2': a.planet2,
                'type': a.aspect_type,
                'orb': round(a.orb, 2),
                'applying': a.applying,
            })
    
    for fc in chart.fixed_star_conjunctions:
        result['fixed_star_conjunctions'].append(fc)
    
    return result


def cmd_chart(args):
    """排盘命令"""
    chart = create_chart(
        year=args['year'], month=args['month'], day=args['day'],
        hour=args['hour'], minute=args['minute'],
        latitude=args['latitude'], longitude=args['longitude'],
        timezone_offset=args.get('timezone_offset', 8.0),
        timezone_name=args.get('timezone_name'),
    )
    return {'status': 'ok', 'chart': chart_to_dict(chart)}


def cmd_rectify(args):
    """生时校正命令"""
    events = []
    for e in args['events']:
        ed = e['date'].split('-')
        events.append(LifeEvent(
            date=datetime(int(ed[0]), int(ed[1]), int(ed[2])),
            category=EventCategory(e.get('category', 'other')),
            description=e.get('description', ''),
            confidence=e.get('confidence', 1.0),
        ))
    
    engine = RectificationEngine(
        latitude=args['latitude'],
        longitude=args['longitude'],
        timezone_offset=args.get('timezone_offset', 8.0),
        timezone_name=args.get('timezone_name'),
        scan_range_minutes=args.get('scan_range', 120),
        step_minutes=args.get('step', 5),
        asc_sign_constraint=args.get('asc_sign_constraint', None),
    )
    
    rough_time = datetime(args['year'], args['month'], args['day'],
                         args['hour'], args['minute'])
    result = engine.rectificate(rough_time, events)
    
    # 生成校正后的星盘
    best = result.best_time.time
    corrected_chart = create_chart(
        year=best.year, month=best.month, day=best.day,
        hour=best.hour, minute=best.minute,
        latitude=args['latitude'], longitude=args['longitude'],
        timezone_offset=args.get('timezone_offset', 8.0),
        timezone_name=args.get('timezone_name'),
    )
    
    return {
        'status': 'ok',
        'rectification': {
            'original_time': rough_time.strftime('%H:%M'),
            'corrected_time': best.strftime('%H:%M:%S'),
            'confidence': round(result.confidence, 1),
            'score': round(result.best_time.total_score, 2),
            'top_candidates': [
                {'time': c.time.strftime('%H:%M:%S'), 'score': round(c.total_score, 2)}
                for c in result.top_candidates[:5]
            ],
            'evidence': result.best_time.details[:15],
            'warnings': result.warnings,
        },
        'corrected_chart': chart_to_dict(corrected_chart),
    }


def cmd_predict(args):
    """未来推算命令"""
    chart = create_chart(
        year=args['year'], month=args['month'], day=args['day'],
        hour=args['hour'], minute=args['minute'],
        latitude=args['latitude'], longitude=args['longitude'],
        timezone_offset=args.get('timezone_offset', 8.0),
        timezone_name=args.get('timezone_name'),
    )
    
    prog = ProgressionEngine(chart)
    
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
    
    # 年度推算
    current_year = datetime.now().year
    years = args.get('years', 3)
    yearly = []
    for y in range(current_year, current_year + years):
        report = prog.generate_prediction_report(
            datetime(y, 7, 1),
            include_transits=True,
            include_progressions=True,
            include_solar_arc=True,
            include_firdaria=True,
        )
        yearly.append({'year': y, 'report': report})
    
    return {
        'status': 'ok',
        'chart': chart_to_dict(chart),
        'returns': returns_data,
        'yearly': yearly,
    }


def cmd_probe(args):
    """
    探测命令：比较不同候选时间的星盘差异，找出最有区分度的点
    用于对话式校准——告诉AI应该问用户什么问题来收窄时间范围
    """
    lat = args['latitude']
    lon = args['longitude']
    tz = args.get('timezone_offset', 8.0)
    year = args['year']
    month = args['month']
    day = args['day']
    hour = args['hour']
    
    # 默认在粗略时间的±60分钟范围内，每15分钟采样一次
    scan_range = args.get('range_minutes', 60)
    step = args.get('step_minutes', 15)
    
    charts = {}
    failures = []
    base_minute = args.get('minute', 0)
    base_time = datetime(year, month, day, hour, base_minute)
    for offset in range(-scan_range, scan_range + 1, step):
        candidate_time = base_time + timedelta(minutes=offset)
        label = candidate_time.strftime('%Y-%m-%d %H:%M')
        try:
            chart = create_chart(
                candidate_time.year, candidate_time.month, candidate_time.day,
                candidate_time.hour, candidate_time.minute,
                lat, lon, tz,
                timezone_name=args.get('timezone_name'),
            )
            charts[label] = chart
        except Exception as exc:
            failures.append({'time': label, 'error': str(exc)})
            continue

    if not charts:
        return {
            'status': 'error',
            'message': 'No candidate charts could be generated for the probe range.',
            'ephemeris': ephemeris_status(),
            'failures': failures[:10],
        }
    
    # 分析差异
    differences = {}
    
    # 1. 上升星座变化
    asc_changes = []
    prev_asc = None
    for label in sorted(charts.keys()):
        asc = charts[label].asc_sign
        if asc != prev_asc:
            asc_changes.append({'time': label, 'asc_sign': asc})
            prev_asc = asc
    differences['asc_changes'] = asc_changes
    
    # 2. 各宫位星座变化
    house_changes = {}
    for house_num in [1, 4, 7, 10]:  # 四角宫最重要
        changes = []
        prev_sign = None
        for label in sorted(charts.keys()):
            h_obj = [h for h in charts[label].houses if h.number == house_num]
            if h_obj:
                sign = h_obj[0].sign
                if sign != prev_sign:
                    changes.append({'time': label, 'sign': sign})
                    prev_sign = sign
        if len(changes) > 1:
            house_changes[f'house_{house_num}'] = changes
    differences['house_changes'] = house_changes
    
    # 3. 行星宫位变化（最有区分度的）
    planet_house_changes = {}
    for pname in ['Sun', 'Moon', 'Venus', 'Mars', 'Jupiter', 'Saturn']:
        changes = []
        prev_house = None
        for label in sorted(charts.keys()):
            p = charts[label].planets.get(pname)
            if p:
                if p.house != prev_house:
                    changes.append({'time': label, 'house': p.house, 'sign': p.sign})
                    prev_house = p.house
        if len(changes) > 1:
            planet_house_changes[pname] = changes
    differences['planet_house_changes'] = planet_house_changes
    
    # 4. 生成一个样本星盘（取中点时间）
    mid_labels = sorted(charts.keys())
    mid_chart = charts[mid_labels[len(mid_labels) // 2]]
    
    return {
        'status': 'ok',
        'sample_chart': chart_to_dict(mid_chart),
        'differences': differences,
        'sampled_times': sorted(charts.keys()),
    }


def cmd_verify(args):
    """
    验证命令：根据校正后的星盘，生成高概率过去事件列表
    用于阶段四——验证校准是否准确
    """
    chart = create_chart(
        year=args['year'], month=args['month'], day=args['day'],
        hour=args['hour'], minute=args['minute'],
        latitude=args['latitude'], longitude=args['longitude'],
        timezone_offset=args.get('timezone_offset', 8.0),
        timezone_name=args.get('timezone_name'),
    )
    
    prog = ProgressionEngine(chart)
    birth = chart.original_datetime
    
    events = []
    
    # 1. 土星回归（约29-30岁）
    returns = find_major_returns(chart)
    for name, dt in returns.items():
        age = (dt - birth).days / 365.25
        if 25 <= age <= 65:  # 只报告合理的年龄范围
            # 分析该时间点的推运
            report = prog.generate_prediction_report(dt)
            sa_hits = prog.find_solar_arc_hits(dt, orb=2.0)
            sa_desc = [f"SA {h.planet1} {h.aspect_type} {h.planet2}" for h in sa_hits[:3]]
            
            events.append({
                'year': dt.year,
                'age': round(age),
                'type': name,
                'description': _describe_return(name, age),
                'astro_basis': sa_desc,
            })
    
    # 2. 法达星限切换年
    # 遍历每一年，检测法达主限/子限是否变化
    prev_main = None
    prev_sub = None
    for age in range(20, 65):
        dt_year = birth.year + age
        dt = datetime(dt_year, birth.month, birth.day)
        fird = prog.compute_firdaria(dt)
        if fird.planet != prev_main or fird.sub_planet != prev_sub:
            if prev_main is not None and age >= 20:
                events.append({
                    'year': dt_year,
                    'age': age,
                    'type': 'firdaria_change',
                    'description': f"法达星限切换：{prev_main}/{prev_sub} → {fird.planet}/{fird.sub_planet}",
                    'astro_basis': [f"主限从{prev_main}切换到{fird.planet}"],
                })
            prev_main = fird.planet
            prev_sub = fird.sub_planet
    
    # 3. 次限月亮换星座（约每2.5年一次）
    prev_moon_sign = None
    for month_offset in range(0, 65 * 12):
        prog_date = datetime(birth.year, birth.month, birth.day) + timedelta(days=month_offset * 30)
        prog_chart = prog.compute_progressions(prog_date)
        moon_sign = prog_chart.planets.get('Moon')
        if moon_sign:
            if moon_sign.sign != prev_moon_sign and prev_moon_sign is not None:
                age = month_offset / 12.0
                if 18 <= age <= 60:
                    events.append({
                        'year': prog_date.year,
                        'age': round(age, 1),
                        'type': 'progressed_moon_sign_change',
                        'description': f"次限月亮从{prev_moon_sign}进入{moon_sign.sign}",
                        'astro_basis': [f"次限月亮换座，情感/生活环境变化"],
                    })
            prev_moon_sign = moon_sign.sign
    
    # 按年份排序
    events.sort(key=lambda e: e['year'])
    
    # 过滤，只保留最有价值的事件
    # 优先保留：土星回归、法达切换、次限月亮换座
    filtered = []
    seen_years = set()
    for e in events:
        if e['year'] not in seen_years:
            filtered.append(e)
            seen_years.add(e['year'])
    
    return {
        'status': 'ok',
        'chart': chart_to_dict(chart),
        'verification_events': filtered,
    }


def _describe_return(name, age):
    """描述回归事件的典型表现"""
    descriptions = {
        'First Saturn Return': '土星回归（29-30岁）：人生最重要的转折点，几乎必有重大事件——结婚、离婚、换工作、搬家、亲人去世、或人生方向彻底改变',
        'Second Saturn Return': '第二次土星回归（58-60岁）：退休、人生总结、或再次面对重大责任',
        'First Jupiter Return': '木星回归（12岁、24岁）：机遇期、扩展期、好消息',
        'Uranus Opposition': '天王星对冲（42岁）：中年觉醒，打破旧模式，可能有突然的职业/关系/居住地变化',
    }
    return descriptions.get(name, f'{name}（约{round(age)}岁）')


def cmd_search_city(args):
    """城市搜索"""
    if search_city is None:
        return {'status': 'error', 'message': 'geocoder module is not available'}

    results = search_city(args['query'])
    return {
        'status': 'ok',
        'results': [
            {'label': r[0], 'cn': r[1], 'en': r[2], 'lat': r[3], 'lon': r[4]}
            for r in results
        ]
    }


def cmd_ephemeris_status(args):
    """星历文件状态"""
    return {'status': 'ok', 'ephemeris': ephemeris_status()}


if __name__ == '__main__':
    # 从stdin读取JSON命令
    raw_input = sys.stdin.read()
    try:
        input_data = json.loads(raw_input)
    except json.JSONDecodeError as e:
        result = {
            'status': 'error',
            'message': f'Invalid JSON input: {e}',
            'input_preview': raw_input[:200],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1)

    command = input_data.get('command')
    args = input_data.get('args', {})
    
    try:
        if command == 'chart':
            result = cmd_chart(args)
        elif command == 'rectify':
            result = cmd_rectify(args)
        elif command == 'predict':
            result = cmd_predict(args)
        elif command == 'search_city':
            result = cmd_search_city(args)
        elif command == 'probe':
            result = cmd_probe(args)
        elif command == 'verify':
            result = cmd_verify(args)
        elif command == 'ephemeris_status':
            result = cmd_ephemeris_status(args)
        else:
            result = {'status': 'error', 'message': f'Unknown command: {command}'}
    except Exception as e:
        import traceback
        result = {'status': 'error', 'message': str(e), 'traceback': traceback.format_exc()}
    
    print(json.dumps(result, ensure_ascii=False, indent=2))

"""
占星生时校正与未来推算系统 - 主程序入口

功能：
1. 接收用户出生信息（日期、地点、粗略时间）
2. 通过性格特征问答初步验证上升星座
3. 收集人生大事事件
4. 执行全谱扫描生时校正
5. 输出校正后的精确本命盘
6. 进行未来推算

使用方法：
    python main.py                    # 交互式模式
    python main.py --demo             # 演示模式（使用示例数据）
    python main.py --chart 1990 6 15 14 30 31.23 121.47  # 直接排盘
"""

import sys
import os
import argparse
from datetime import datetime

# 确保 src 目录在路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from natal_chart import create_chart
from progressions import ProgressionEngine, find_major_returns
from rectification import RectificationEngine, LifeEvent, EventCategory
from interactive import InteractiveSession, batch_rectify


def demo_mode():
    """演示模式：用示例数据展示完整流程"""
    print("\n" + "=" * 70)
    print("    ✦  DEMO MODE  ✦")
    print("    用模拟数据演示完整校正流程")
    print("=" * 70)

    # 模拟：上海某人，粗略知道下午2点左右出生
    year, month, day = 1990, 6, 15
    rough_hour, rough_minute = 14, 0
    lat, lon = 31.23, 121.47

    # 模拟人生大事
    events = [
        LifeEvent(
            date=datetime(2008, 9, 1),
            category=EventCategory.EDUCATION,
            description="考上大学，离开家乡",
            confidence=1.0,
        ),
        LifeEvent(
            date=datetime(2012, 6, 15),
            category=EventCategory.EDUCATION,
            description="研究生毕业",
            confidence=1.0,
        ),
        LifeEvent(
            date=datetime(2015, 3, 1),
            category=EventCategory.CAREER,
            description="跳槽到大厂，薪资翻倍",
            confidence=0.9,
        ),
        LifeEvent(
            date=datetime(2017, 10, 1),
            category=EventCategory.RELATIONSHIP,
            description="结婚",
            confidence=1.0,
        ),
        LifeEvent(
            date=datetime(2019, 8, 15),
            category=EventCategory.FAMILY,
            description="孩子出生",
            confidence=1.0,
        ),
        LifeEvent(
            date=datetime(2022, 1, 10),
            category=EventCategory.CAREER,
            description="升职为部门主管",
            confidence=0.8,
        ),
        LifeEvent(
            date=datetime(2023, 5, 20),
            category=EventCategory.RELOCATION,
            description="全家搬到深圳",
            confidence=0.9,
        ),
    ]

    print(f"\n  输入信息:")
    print(f"    出生日期: {year}-{month}-{day}")
    print(f"    粗略时间: {rough_hour}:{rough_minute:02d}")
    print(f"    出生地点: 上海 ({lat}, {lon})")
    print(f"    人生事件: {len(events)} 件")
    print()

    # 第一步：先排一个粗略的盘，展示基础信息
    print("-" * 70)
    print("  STEP 1: 初步排盘 (粗略时间)")
    print("-" * 70)

    rough_chart = create_chart(
        year=year, month=month, day=day,
        hour=rough_hour, minute=rough_minute,
        latitude=lat, longitude=lon,
        timezone_offset=8.0,
    )
    print(rough_chart.print_chart(verbose=False))

    # 第二步：生时校正
    print("\n" + "-" * 70)
    print("  STEP 2: 生时校正 (全谱扫描)")
    print("-" * 70)

    engine = RectificationEngine(
        latitude=lat, longitude=lon,
        timezone_offset=8.0,
        scan_range_minutes=120,
        step_minutes=1,
    )

    rough_time = datetime(year, month, day, rough_hour, rough_minute)
    result = engine.rectificate(rough_time, events, verbose=True)
    print(result.print_report())

    # 第三步：生成校正后的精确本命盘
    print("\n" + "-" * 70)
    print("  STEP 3: 校正后的精确本命盘")
    print("-" * 70)

    best_time = result.best_time.time
    corrected_chart = create_chart(
        year=best_time.year, month=best_time.month, day=best_time.day,
        hour=best_time.hour, minute=best_time.minute,
        latitude=lat, longitude=lon,
        timezone_offset=8.0,
    )
    print(corrected_chart.print_chart())

    # 第四步：未来推算
    print("\n" + "-" * 70)
    print("  STEP 4: 未来推算")
    print("-" * 70)

    prog_engine = ProgressionEngine(corrected_chart)

    # 主要人生周期
    print("\n  【主要人生周期】")
    returns = find_major_returns(corrected_chart)
    for name, dt in returns.items():
        age = (dt - datetime(year, month, day)).days / 365.25
        print(f"    {name}: {dt.strftime('%Y-%m-%d')} (约 {age:.0f} 岁)")

    # 未来3年推算
    current_year = datetime.now().year
    for y in range(current_year, current_year + 3):
        print(f"\n  【{y}年推算】")
        report = prog_engine.generate_prediction_report(
            datetime(y, 7, 1),
            include_transits=True,
            include_progressions=True,
            include_solar_arc=True,
            include_firdaria=True,
        )
        # 提取关键行
        for line in report.split('\n'):
            if any(kw in line for kw in ['法达', '主限', '子限', '太阳弧:',
                                          '推进太阳', '推进月亮', '触发相位',
                                          'Conjunction', 'Trine', 'Square',
                                          'Opposition', '主要行运']):
                print(f"    {line.strip()}")

    print("\n" + "=" * 70)
    print("  ✦  DEMO 完成  ✦")
    print("=" * 70)


def quick_chart_mode(args):
    """快速排盘模式：直接生成本命盘"""
    chart = create_chart(
        year=args.year, month=args.month, day=args.day,
        hour=args.hour, minute=args.minute,
        latitude=args.lat, longitude=args.lon,
        timezone_offset=8.0,
    )
    print(chart.print_chart())

    # 未来推算
    prog_engine = ProgressionEngine(chart)
    current_year = datetime.now().year
    print(f"\n  【{current_year}年推算概览】")
    report = prog_engine.generate_prediction_report(datetime(current_year, 7, 1))
    for line in report.split('\n'):
        if any(kw in line for kw in ['法达', '主限', '子限', '太阳弧', '触发']):
            print(f"    {line.strip()}")


def main():
    parser = argparse.ArgumentParser(
        description='占星生时校正与未来推算系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py --demo                            # 演示模式
  python main.py --chart 1990 6 15 14 30 31.23 121.47  # 直接排盘
  python main.py                                   # 交互式模式
        """
    )
    parser.add_argument('--demo', action='store_true', help='使用示例数据演示完整流程')
    parser.add_argument('--chart', nargs=7, metavar=('YEAR', 'MONTH', 'DAY', 'HOUR', 'MINUTE', 'LAT', 'LON'),
                        help='直接排盘模式')

    args = parser.parse_args()

    if args.demo:
        demo_mode()
    elif args.chart:
        class ChartArgs:
            pass
        a = ChartArgs()
        a.year, a.month, a.day, a.hour, a.minute = [int(x) for x in args.chart[:5]]
        a.lat, a.lon = float(args.chart[5]), float(args.chart[6])
        quick_chart_mode(a)
    else:
        # 交互式模式
        session = InteractiveSession(
            latitude=31.23,
            longitude=121.47,
            timezone_offset=8.0,
        )
        session.run_full_session()


if __name__ == '__main__':
    main()

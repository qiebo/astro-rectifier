"""
城市地理编码模块
支持城市名 → 经纬度自动转换，内置全球主要城市数据库 + 在线API备选
"""

from datetime import datetime
from typing import Optional, Tuple, List, Dict


# ============================================================================
# 内置城市数据库（全球主要城市，按使用频率排序）
# ============================================================================

CITY_DATABASE: Dict[str, Tuple[float, float, str, str]] = {
    # (纬度, 经度, 中文名, 英文名)

    # 中国一线城市
    '北京':     (39.9042, 116.4074, '北京', 'Beijing'),
    '上海':     (31.2304, 121.4737, '上海', 'Shanghai'),
    '广州':     (23.1291, 113.2644, '广州', 'Guangzhou'),
    '深圳':     (22.5431, 114.0579, '深圳', 'Shenzhen'),
    '成都':     (30.5728, 104.0668, '成都', 'Chengdu'),
    '杭州':     (30.2741, 120.1551, '杭州', 'Hangzhou'),
    '武汉':     (30.5928, 114.3055, '武汉', 'Wuhan'),
    '西安':     (34.3416, 108.9398, '西安', 'Xian'),
    '南京':     (32.0603, 118.7969, '南京', 'Nanjing'),
    '重庆':     (29.5630, 106.5516, '重庆', 'Chongqing'),
    '天津':     (39.0842, 117.2009, '天津', 'Tianjin'),
    '苏州':     (31.2989, 120.5853, '苏州', 'Suzhou'),
    '长沙':     (28.2282, 112.9388, '长沙', 'Changsha'),
    '郑州':     (34.7466, 113.6254, '郑州', 'Zhengzhou'),
    '青岛':     (36.0671, 120.3826, '青岛', 'Qingdao'),
    '大连':     (38.9140, 121.6147, '大连', 'Dalian'),
    '沈阳':     (41.8057, 123.4315, '沈阳', 'Shenyang'),
    '哈尔滨':   (45.8038, 126.5350, '哈尔滨', 'Harbin'),
    '昆明':     (25.0389, 102.7183, '昆明', 'Kunming'),
    '厦门':     (24.4798, 118.0894, '厦门', 'Xiamen'),
    '福州':     (26.0745, 119.2965, '福州', 'Fuzhou'),
    '济南':     (36.6512, 117.1201, '济南', 'Jinan'),
    '合肥':     (31.8206, 117.2272, '合肥', 'Hefei'),
    '南昌':     (28.6820, 115.8579, '南昌', 'Nanchang'),
    '贵阳':     (26.6470, 106.6302, '贵阳', 'Guiyang'),
    '兰州':     (36.0611, 103.8343, '兰州', 'Lanzhou'),
    '太原':     (37.8706, 112.5489, '太原', 'Taiyuan'),
    '石家庄':   (38.0428, 114.5149, '石家庄', 'Shijiazhuang'),
    '乌鲁木齐': (43.8256, 87.6168, '乌鲁木齐', 'Urumqi'),
    '拉萨':     (29.6500, 91.1000, '拉萨', 'Lhasa'),
    '呼和浩特': (40.8424, 111.7500, '呼和浩特', 'Hohhot'),
    '南宁':     (22.8170, 108.3665, '南宁', 'Nanning'),
    '海口':     (20.0440, 110.3521, '海口', 'Haikou'),
    '三亚':     (18.2528, 109.5120, '三亚', 'Sanya'),
    '珠海':     (22.2710, 113.5767, '珠海', 'Zhuhai'),
    '东莞':     (23.0207, 113.7518, '东莞', 'Dongguan'),
    '佛山':     (23.0218, 113.1218, '佛山', 'Foshan'),
    '无锡':     (31.4912, 120.3119, '无锡', 'Wuxi'),
    '宁波':     (29.8683, 121.5440, '宁波', 'Ningbo'),
    '温州':     (28.0000, 120.6722, '温州', 'Wenzhou'),
    '烟台':     (37.4638, 121.4479, '烟台', 'Yantai'),
    '常州':     (31.8107, 119.9742, '常州', 'Changzhou'),
    '徐州':     (34.2610, 117.1950, '徐州', 'Xuzhou'),
    '潍坊':     (36.7068, 119.1618, '潍坊', 'Weifang'),

    # 中国港澳台
    '香港':     (22.3193, 114.1694, '香港', 'Hong Kong'),
    '澳门':     (22.1987, 113.5439, '澳门', 'Macau'),
    '台北':     (25.0330, 121.5654, '台北', 'Taipei'),
    '高雄':     (22.6273, 120.3014, '高雄', 'Kaohsiung'),
    '台中':     (24.1477, 120.6736, '台中', 'Taichung'),

    # 亚洲
    '东京':     (35.6762, 139.6503, '东京', 'Tokyo'),
    '大阪':     (34.6937, 135.5023, '大阪', 'Osaka'),
    '首尔':     (37.5665, 126.9780, '首尔', 'Seoul'),
    '釜山':     (35.1796, 129.0756, '釜山', 'Busan'),
    '新加坡':   (1.3521, 103.8198, '新加坡', 'Singapore'),
    '曼谷':     (13.7563, 100.5018, '曼谷', 'Bangkok'),
    '吉隆坡':   (3.1390, 101.6869, '吉隆坡', 'Kuala Lumpur'),
    '雅加达':   (-6.2088, 106.8456, '雅加达', 'Jakarta'),
    '河内':     (21.0285, 105.8542, '河内', 'Hanoi'),
    '胡志明市': (10.8231, 106.6297, '胡志明市', 'Ho Chi Minh City'),
    '马尼拉':   (14.5995, 120.9842, '马尼拉', 'Manila'),
    '新德里':   (28.6139, 77.2090, '新德里', 'New Delhi'),
    '孟买':     (19.0760, 72.8777, '孟买', 'Mumbai'),
    '迪拜':     (25.2048, 55.2708, '迪拜', 'Dubai'),
    '多哈':     (25.2854, 51.5310, '多哈', 'Doha'),
    '伊斯坦布尔': (41.0082, 28.9784, '伊斯坦布尔', 'Istanbul'),
    '莫斯科':   (55.7558, 37.6173, '莫斯科', 'Moscow'),

    # 欧洲
    '伦敦':     (51.5074, -0.1278, '伦敦', 'London'),
    '巴黎':     (48.8566, 2.3522, '巴黎', 'Paris'),
    '柏林':     (52.5200, 13.4050, '柏林', 'Berlin'),
    '慕尼黑':   (48.1351, 11.5820, '慕尼黑', 'Munich'),
    '罗马':     (41.9028, 12.4964, '罗马', 'Rome'),
    '米兰':     (45.4642, 9.1900, '米兰', 'Milan'),
    '马德里':   (40.4168, -3.7038, '马德里', 'Madrid'),
    '巴塞罗那': (41.3851, 2.1734, '巴塞罗那', 'Barcelona'),
    '阿姆斯特丹': (52.3676, 4.9041, '阿姆斯特丹', 'Amsterdam'),
    '布鲁塞尔': (50.8503, 4.3517, '布鲁塞尔', 'Brussels'),
    '维也纳':   (48.2082, 16.3738, '维也纳', 'Vienna'),
    '苏黎世':   (47.3769, 8.5417, '苏黎世', 'Zurich'),
    '斯德哥尔摩': (59.3293, 18.0686, '斯德哥尔摩', 'Stockholm'),
    '哥本哈根': (55.6761, 12.5683, '哥本哈根', 'Copenhagen'),
    '雅典':     (37.9838, 23.7275, '雅典', 'Athens'),
    '里斯本':   (38.7223, -9.1393, '里斯本', 'Lisbon'),
    '华沙':     (52.2297, 21.0122, '华沙', 'Warsaw'),
    '布拉格':   (50.0755, 14.4378, '布拉格', 'Prague'),
    '都柏林':   (53.3498, -6.2603, '都柏林', 'Dublin'),
    '爱丁堡':   (55.9533, -3.1883, '爱丁堡', 'Edinburgh'),

    # 北美洲
    '纽约':     (40.7128, -74.0060, '纽约', 'New York'),
    '洛杉矶':   (34.0522, -118.2437, '洛杉矶', 'Los Angeles'),
    '旧金山':   (37.7749, -122.4194, '旧金山', 'San Francisco'),
    '芝加哥':   (41.8781, -87.6298, '芝加哥', 'Chicago'),
    '华盛顿':   (38.9072, -77.0369, '华盛顿', 'Washington DC'),
    '波士顿':   (42.3601, -71.0589, '波士顿', 'Boston'),
    '西雅图':   (47.6062, -122.3321, '西雅图', 'Seattle'),
    '迈阿密':   (25.7617, -80.1918, '迈阿密', 'Miami'),
    '拉斯维加斯': (36.1699, -115.1398, '拉斯维加斯', 'Las Vegas'),
    '休斯顿':   (29.7604, -95.3698, '休斯顿', 'Houston'),
    '达拉斯':   (32.7767, -96.7970, '达拉斯', 'Dallas'),
    '亚特兰大': (33.7490, -84.3880, '亚特兰大', 'Atlanta'),
    '多伦多':   (43.6532, -79.3832, '多伦多', 'Toronto'),
    '温哥华':   (49.2827, -123.1207, '温哥华', 'Vancouver'),
    '蒙特利尔': (45.5017, -73.5673, '蒙特利尔', 'Montreal'),
    '墨西哥城': (19.4326, -99.1332, '墨西哥城', 'Mexico City'),

    # 南美洲
    '圣保罗':   (-23.5505, -46.6333, '圣保罗', 'São Paulo'),
    '布宜诺斯艾利斯': (-34.6037, -58.3816, '布宜诺斯艾利斯', 'Buenos Aires'),
    '波哥大':   (4.7110, -74.0721, '波哥大', 'Bogotá'),
    '利马':     (-12.0464, -77.0428, '利马', 'Lima'),
    '圣地亚哥': (-33.4489, -70.6693, '圣地亚哥', 'Santiago'),

    # 大洋洲
    '悉尼':     (-33.8688, 151.2093, '悉尼', 'Sydney'),
    '墨尔本':   (-37.8136, 144.9631, '墨尔本', 'Melbourne'),
    '奥克兰':   (-36.8485, 174.7633, '奥克兰', 'Auckland'),

    # 非洲
    '开罗':     (30.0444, 31.2357, '开罗', 'Cairo'),
    '开普敦':   (-33.9249, 18.4241, '开普敦', 'Cape Town'),
    '约翰内斯堡': (-26.2041, 28.0473, '约翰内斯堡', 'Johannesburg'),
}


def search_city(query: str) -> List[Tuple[str, str, str, float, float]]:
    """
    搜索城市（支持中文名、英文名、拼音模糊匹配）

    Returns:
        [(显示名, 中文名, 英文名, 纬度, 经度), ...]
    """
    results = []
    query_lower = query.lower().strip()

    for key, (lat, lon, cn_name, en_name) in CITY_DATABASE.items():
        # 精确匹配 key（拼音/英文key）
        if query_lower == key.lower():
            results.insert(0, (f"{cn_name} ({en_name})", cn_name, en_name, lat, lon))
            continue

        # 中文名匹配
        if query in cn_name:
            results.append((f"{cn_name} ({en_name})", cn_name, en_name, lat, lon))
            continue

        # 英文名匹配
        if query_lower in en_name.lower():
            results.append((f"{cn_name} ({en_name})", cn_name, en_name, lat, lon))

    return results[:10]  # 最多返回10个结果


def get_coordinates(query: str) -> Optional[Tuple[float, float, str]]:
    """
    获取城市坐标

    Args:
        query: 城市名（中文或英文）

    Returns:
        (纬度, 经度, 城市显示名) 或 None
    """
    # 1. 先在内置数据库中查找
    query_key = query.strip()

    # 直接key匹配
    if query_key in CITY_DATABASE:
        lat, lon, cn, en = CITY_DATABASE[query_key]
        return lat, lon, f"{cn} ({en})"

    # 模糊匹配
    results = search_city(query)
    if results:
        _, cn, en, lat, lon = results[0]
        return lat, lon, f"{cn} ({en})"

    # 2. 尝试在线API（geopy）
    try:
        from geopy.geocoders import Nominatim
        geolocator = Nominatim(user_agent="astro_app", timeout=5)
        location = geolocator.geocode(query, language='zh')
        if location:
            return location.latitude, location.longitude, location.address[:30]
    except Exception:
        pass

    return None


def get_timezone_info(lat: float, lon: float, local_dt: Optional[datetime] = None) -> Dict:
    """
    根据经纬度和当地日期时间获取历史时区信息。
    """
    try:
        from timezonefinder import TimezoneFinder
        from zoneinfo import ZoneInfo

        tf = TimezoneFinder()
        tz_name = tf.timezone_at(lat=lat, lng=lon)
        if tz_name:
            tz = ZoneInfo(tz_name)
            dt = local_dt or datetime.now()
            if dt.tzinfo is None:
                localized = dt.replace(tzinfo=tz)
            else:
                localized = dt.astimezone(tz)

            return {
                'timezone_name': tz_name,
                'offset': localized.utcoffset().total_seconds() / 3600,
            }
    except (ImportError, Exception):
        pass

    return {
        'timezone_name': None,
        'offset': round(lon / 15),
    }


def get_timezone_offset(lat: float, lon: float, local_dt: Optional[datetime] = None) -> float:
    """
    根据经纬度和当地日期时间获取UTC偏移。
    """
    return get_timezone_info(lat, lon, local_dt)['offset']


def get_city_list_for_frontend() -> List[Dict]:
    """获取前端城市下拉列表数据"""
    cities = []
    seen = set()

    for key, (lat, lon, cn_name, en_name) in CITY_DATABASE.items():
        display = f"{cn_name} ({en_name})"
        if display not in seen:
            seen.add(display)
            cities.append({
                'label': display,
                'value': key,
                'lat': lat,
                'lon': lon,
            })

    # 按中文名排序
    cities.sort(key=lambda c: c['label'])
    return cities

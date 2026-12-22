"""Vietnam leave calendar for a Monday–Saturday work week, offline.

Only lunar conversions are tabulated. Annual company choices and Vietnamese
law are applied below, independently of any public-sector weekend schedule.
"""
from datetime import date, timedelta

# Gregorian dates of 1/1 and 10/3 lunar (Vietnamese calendar).
# Calculated with python-holidays 0.111 (Vietnam, language='vi', observed=False).
# 2026 and 2027 checked against the government publications linked in README.
LUNAR = {
    2026: ('02-17', '04-26'),
    2027: ('02-06', '04-16'),
    2028: ('01-26', '04-04'),
    2029: ('02-13', '04-23'),
    2030: ('02-02', '04-12'),
    2031: ('01-23', '04-01'),
    2032: ('02-11', '04-19'),
    2033: ('01-31', '04-09'),
    2034: ('02-19', '04-28'),
    2035: ('02-08', '04-17'),
    2036: ('01-28', '04-06'),
    2037: ('02-15', '04-24'),
    2038: ('02-04', '04-13'),
    2039: ('01-24', '04-03'),
    2040: ('02-12', '04-20'),
    2041: ('02-01', '04-10'),
    2042: ('01-22', '04-29'),
    2043: ('02-10', '04-19'),
    2044: ('01-30', '04-07'),
    2045: ('02-17', '04-26'),
    2046: ('02-06', '04-15'),
    2047: ('01-26', '04-04'),
    2048: ('02-14', '04-22'),
    2049: ('02-02', '04-11'),
    2050: ('01-23', '04-01'),
    2051: ('02-11', '04-20'),
    2052: ('02-01', '04-09'),
    2053: ('02-18', '04-28'),
    2054: ('02-08', '04-17'),
    2055: ('01-28', '04-06'),
    2056: ('02-15', '04-24'),
    2057: ('02-04', '04-13'),
    2058: ('01-24', '04-02'),
    2059: ('02-12', '04-21'),
    2060: ('02-02', '04-10'),
    2061: ('01-21', '03-31'),
    2062: ('02-09', '04-19'),
    2063: ('01-29', '04-08'),
    2064: ('02-17', '04-26'),
    2065: ('02-05', '04-15'),
    2066: ('01-26', '04-04'),
    2067: ('02-14', '04-23'),
    2068: ('02-03', '04-11'),
    2069: ('01-23', '04-01'),
    2070: ('02-11', '04-20'),
    2071: ('01-31', '04-09'),
    2072: ('02-19', '04-27'),
    2073: ('02-07', '04-16'),
    2074: ('01-27', '04-05'),
    2075: ('02-15', '04-24'),
    2076: ('02-05', '04-13'),
    2077: ('01-24', '04-02'),
    2078: ('02-12', '04-21'),
    2079: ('02-02', '04-11'),
    2080: ('01-22', '03-30'),
    2081: ('02-09', '04-18'),
    2082: ('01-29', '04-07'),
    2083: ('02-17', '04-26'),
    2084: ('02-06', '04-14'),
    2085: ('01-26', '04-03'),
    2086: ('02-14', '04-22'),
    2087: ('02-03', '04-12'),
    2088: ('01-24', '04-01'),
    2089: ('02-10', '04-20'),
    2090: ('01-30', '04-09'),
    2091: ('02-18', '04-28'),
    2092: ('02-07', '04-16'),
    2093: ('01-27', '04-05'),
    2094: ('02-15', '04-24'),
    2095: ('02-05', '04-13'),
    2096: ('01-25', '04-02'),
    2097: ('02-12', '04-21'),
    2098: ('02-01', '04-11'),
    2099: ('01-21', '04-29'),
    2100: ('02-09', '04-18'),
}

# Days before the lunar new year, and the September day next to 2 September.
NOTICES = {
    2026: (1, 1, '9441/TB-BNV',
           'https://xaydungchinhsach.chinhphu.vn/lich-nghi-tet-am-lich-nghi-le-quoc-khanh-2026-cua-can-bo-cong-chuc-vien-chuc-nguoi-lao-dong-thanh-pho-ha-noi-119251024164121427.htm'),
    2027: (2, 3, '11483/TB-BNV',
           'https://luutru.moha.gov.vn/tin-tong-hop/lich-nghi-tet-nguyen-dan-dinh-mui-va-le-quoc-khanh-nam-2027.htm'),
}


def defaults(year):
    return NOTICES[year][:2] if year in NOTICES else (2, 3)


def tet_dates(year, before):
    first = date.fromisoformat(f'{year}-{LUNAR[year][0]}')
    return [first + timedelta(days=i-before) for i in range(5)]


def schedule(year, before, adjacent):
    if year not in LUNAR or before not in (1, 2, 3) or adjacent not in (1, 3):
        raise ValueError('Phương án nghỉ lễ không hợp lệ.')
    days = {
        date(year, 1, 1): 'Tết Dương lịch',
        date.fromisoformat(f'{year}-{LUNAR[year][1]}'): 'Giỗ Tổ Hùng Vương',
        date(year, 4, 30): 'Ngày Chiến thắng',
        date(year, 5, 1): 'Quốc tế Lao động',
        date(year, 9, 2): 'Quốc khánh',
        date(year, 9, adjacent): 'Quốc khánh · ngày liền kề',
        date(year, 11, 24): 'Ngày Văn hóa Việt Nam',  # NQ 28/2026/QH16
    }
    if year >= 2027:  # Law 52/2026/QH16, effective 1 March 2027
        days[date(year, 7, 27)] = 'Ngày Tổ quốc tri ân – Ngày Thương binh, liệt sĩ'
    days.update(dict.fromkeys(tet_dates(year, before), 'Tết Nguyên đán'))
    result = {str(d): (name, '') for d, name in days.items()}
    # Article 111(3). Saturday is a working day. Skip the whole holiday block.
    for day, name in sorted(days.items()):
        if day.weekday() != 6:
            continue
        replacement = day + timedelta(days=1)
        while replacement.weekday() == 6 or str(replacement) in result:
            replacement += timedelta(days=1)
        result[str(replacement)] = ('Nghỉ bù · ' + name, str(day))
    return result


def tet_choices(year):
    choices = []
    for before in (1, 2, 3):
        days = tet_dates(year, before)
        label = f'{days[0]:%d/%m} – {days[-1]:%d/%m}'
        for day, (_, origin) in schedule(year, before, 1).items():
            if origin and date.fromisoformat(origin) in days:
                label += ' · bù ' + date.fromisoformat(day).strftime('%d/%m')
        choices.append((before, label))
    return choices

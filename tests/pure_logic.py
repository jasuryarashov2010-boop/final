from app.utils.text import parse_positive_int, parse_duration, valid_username, human_duration, local_dt

assert parse_positive_int('1 000') == 1000
assert parse_positive_int('100.000') == 100000
assert parse_positive_int('100,000') == 100000
assert parse_duration('1 soat') == 3600
assert parse_duration('2 soat 30 daqiqa') == 9000
assert parse_duration('90 daqiqa') == 5400
assert parse_duration('1 kun') == 86400
assert human_duration(7200) == '2 soat'
assert valid_username('@example_user')
assert not valid_username('@123456')
assert not valid_username('@abc')
print('V43 pure logic checks: OK')

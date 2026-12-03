"""Public CFC website listings; no account, user token, or seat locking."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

BASE = 'https://www.cfc.com.cn'
CINEMA = '51017641'
URL = BASE + '/filmSchedule?cinemaNo=' + CINEMA
TZ = timezone(timedelta(hours=8))
MOVIE = re.compile(r'复仇者联盟\s*5|复仇者联盟.*毁灭之日|Avengers.*Doomsday', re.I)

def read(url, data=None):
    if urlparse(url).hostname != 'www.cfc.com.cn':
        raise ValueError('Unexpected CFC host')
    req = Request(url, data=data, headers={'User-Agent':'Mozilla/5.0',
        'Referer':BASE + '/movies', 'Content-Type':'application/x-www-form-urlencoded',
        'Cache-Control':'no-cache'})
    with urlopen(req, timeout=25) as response:
        if urlparse(response.url).hostname != 'www.cfc.com.cn':
            raise ValueError('Unexpected CFC redirect')
        return response.read().decode('utf-8')

def website_config():
    html = read(BASE + '/')
    script = re.search(r'(?:src|href)=["\']?([^"\'\s<>]*/app\.[a-f0-9]+\.js)(?:["\'\s>])', html)
    if not script:
        raise ValueError('CFC website bundle changed')
    js = read(urljoin(BASE, script[1]))
    # These are public website protocol parameters, not user credentials.
    key = re.search(r'pwd:\{dev:"([^"]+)"', js)
    version = re.search(r'versions:"([^"]+)"', js)
    if not key or not version:
        raise ValueError('CFC public request format changed')
    return key[1], version[1]

def request(trade, config):
    key, version = config
    stamp = datetime.now(TZ).strftime('%Y%m%d%H%M%S')
    param = {'head':{'appKey':'C10000005','tradeId':trade,'timestamp':stamp,
        'validCode':hashlib.md5((stamp+key).encode()).hexdigest()},
        'body':{'cinemaNo':CINEMA}}
    result = json.loads(read(BASE + '/proxy/cfc/api/app/handler.do',
        urlencode({'token':'','version':version,'param':json.dumps(param)}).encode()))
    head = result.get('head', {})
    if str(head.get('errCode')) != '0' or head.get('tradeId') != trade:
        raise ValueError('CFC request rejected')
    server_time = datetime.strptime(head['timestamp'], '%Y%m%d%H%M%S').replace(tzinfo=TZ)
    if abs((datetime.now(TZ)-server_time).total_seconds()) > 900:
        raise ValueError('Stale CFC response')
    if not isinstance(result.get('body'), dict):
        raise ValueError('CFC response has no body')
    return result['body']

def parse(info, schedule, today, target_day):
    if not all(s in info.get('cinemaName','') for s in ('中影紫荆','环球中心')):
        raise ValueError('CFC cinema identity mismatch')
    films = schedule.get('films')
    if not isinstance(films, list) or not films:
        raise ValueError('CFC schedule missing')
    matches, count, fresh = [], 0, False
    for film in films:
        title = film['cName']
        for day in film['weekList']:
            date = datetime.strptime(day['showdate'], '%Y/%m/%d %H:%M:%S').date()
            rows = day['shows']
            if date == today and rows:
                fresh = True
            count += len(rows)
            if date.isoformat() != target_day or not MOVIE.search(title):
                continue
            for row in rows:
                if str(row['cinemaNo']) != CINEMA:
                    raise ValueError('CFC show belongs to another cinema')
                start, hall = row['showTime'], row['hallName']
                datetime.strptime(start, '%H:%M')
                if len(start) != 5:
                    raise ValueError('CFC time format changed')
                fmt = row['showType'] + ' ' + row['lang']
                if start < '18:00' or 'IMAX' not in (hall+' '+fmt).upper():
                    continue
                if str(row['isHaltSale']) != '0' or not row['showNo']:
                    continue
                stop = datetime.strptime(row['stopSellTime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=TZ)
                if stop <= datetime.now(TZ):
                    continue
                matches.append({'source':'中影电影通','movie':title,'date':target_day,
                    'time':start,'hall':hall,'format':fmt,'url':URL+'&'+urlencode({
                    'filmNo':film['filmNo'],'showDate':target_day})})
    if not fresh:
        raise ValueError('CFC has no current-day schedule; cannot infer no tickets')
    return matches, count

def check(today, target_day):
    config = website_config()
    return parse(request('getCinemaInfo',config),request('getCinemaShowTimeV2',config),today,target_day)

if __name__ == '__main__':
    print(json.dumps(check(datetime.now(TZ).date(),'2026-12-16'),ensure_ascii=False))

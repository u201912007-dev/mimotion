"""Maoyan cinema watch. Standard library only; no login cookies or passwords stored."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import http.cookiejar
import json
import os
import re
import smtplib
import ssl
import urllib.request
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path

URL = 'https://www.maoyan.com/cinema/38297'
DAY = '2026-12-16'
TZ = timezone(timedelta(hours=8))
STATE = Path('cinema-alert/state.json')

class Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []
    def text(self):
        return ''.join(x if isinstance(x, str) else x.text() for x in self.children)
    def find(self, tag=None, cls=None):
        out = []
        for x in self.children:
            if isinstance(x, Node):
                if (tag is None or x.tag == tag) and (cls is None or cls in x.attrs.get('class', '').split()):
                    out.append(x)
                out.extend(x.find(tag, cls))
        return out

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.root = Node(); self.stack = [self.root]
    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs); self.stack[-1].children.append(n)
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:
            self.stack.append(n)
    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]; break
    def handle_data(self, data):
        self.stack[-1].children.append(data)

def parse(html, today, target_day=DAY):
    p = Parser(); p.feed(html); root = p.root
    headings = root.find('h1')
    if not headings or not all(s in headings[0].text() for s in ('中影紫荆','环球中心')):
        raise ValueError('影院页面未通过身份校验，可能是验证页或错误页')
    sections = root.find(cls='show-list')
    if not sections or not root.find('table', 'plist'):
        raise ValueError('没有可解析的场次结构，不能判定为尚未开售')
    dates = root.find(cls='date-item')
    expected = f'{today.month}月{today.day}'
    if not any('今天' in d.text() and re.search(r'今天\s*'+re.escape(expected)+r'(?!\d)',d.text()) for d in dates):
        raise ValueError('场次页面日期不新鲜或结构改变')
    matches, total_rows = [], len(root.find('tr'))
    for section in sections:
        titles = section.find(cls='movie-name')
        if not titles:
            raise ValueError('影片标题结构缺失')
        title = titles[0].text().strip()
        if not re.search(r'复仇者联盟\s*5|复仇者联盟.*毁灭之日|Avengers.*Doomsday', title, re.I):
            continue
        for row in section.find('tr'):
            if not row.find('td'): continue
            def field(cls):
                found = row.find(cls=cls)
                if not found: raise ValueError('目标影片场次字段缺失: '+cls)
                return found[0].text().strip()
            start, hall, lang = field('begin-time'), field('hall'), field('lang')
            if not re.fullmatch(r'\d{2}:\d{2}',start): raise ValueError('开场时间格式异常')
            if 'IMAX' not in (hall+' '+lang).upper() or start < '18:00': continue
            for a in row.find('a'):
                href = a.attrs.get('href','')
                m = re.match(r'/xseats/(\d{8})\d+\?',href)
                if m and m[1] == target_day.replace('-','') and 'cinemaId=38297' in href and 'normal' in a.attrs.get('class','').split():
                    matches.append({'source':'猫眼','movie':title,'date':target_day,'time':start,'hall':hall,'format':lang,'url':'https://www.maoyan.com'+href})
    return sorted({m['url']:m for m in matches}.values(),key=lambda m:m['time']), total_rows

def fetch():
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    req = urllib.request.Request(URL, headers={'User-Agent':'Mozilla/5.0','Cache-Control':'no-cache'})
    with opener.open(req, timeout=35) as r:
        if urlparse(r.url).hostname not in {'www.maoyan.com','maoyan.com'}:
            raise ValueError('页面跳转至非影院域名')
        return r.read().decode('utf-8')

def mail(subject, body):
    user, password = os.environ.get('MOVIE_SMTP_USER'), os.environ.get('MOVIE_SMTP_PASSWORD')
    if not user or not password or not os.environ.get('MOVIE_TO'): raise ValueError('缺少 MOVIE_SMTP_USER / MOVIE_SMTP_PASSWORD / MOVIE_TO')
    msg = EmailMessage(); msg['From'] = user; msg['To'] = os.environ['MOVIE_TO']; msg['Subject'] = subject
    msg.set_content(body)
    with smtplib.SMTP_SSL('smtp.qq.com',465,context=ssl.create_default_context(),timeout=30) as server:
        server.login(user,password); server.send_message(msg)

def match_key(m):
    hall = re.search(r'(\d+)号',m['hall'])
    return '|'.join([m['date'],m['time'],hall[1] if hall else 'IMAX'])

def run(mode):
    now = datetime.now(TZ)
    if mode == 'test-email':
        mail('【测试】复联5首日 IMAX 晚场提醒', '这是一封连通性测试邮件，不代表已开售。\n目标：成都中影紫荆环球中心旗舰店，2026-12-16，IMAX，18:00及以后。')
        print('测试邮件已交给 SMTP 服务器，请确认收件箱。'); return
    if mode == 'monitor' and now.date().isoformat() > DAY:
        print('目标日期已过，停止查询和发信。'); return
    if mode == 'monitor' and not all(os.environ.get(k) for k in ('MOVIE_SMTP_USER','MOVIE_SMTP_PASSWORD','MOVIE_TO')):
        raise ValueError('邮件授权未配置，监测尚未启动')
    state = json.loads(STATE.read_text('utf-8')) if STATE.exists() else {}
    if mode == 'monitor' and state.get('sent'):
        print('已发送开售提醒，停止查询。'); return
    def save():
        STATE.parent.mkdir(parents=True,exist_ok=True)
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),'utf-8')
    def maoyan(): return parse(fetch(),now.date())
    from taopiaopiao import check
    from dongfang import check as check_dongfang
    from cfc import check as check_cfc
    matches, errors, health = [], [], {}
    with ThreadPoolExecutor(4) as pool:
        jobs = {"猫眼":pool.submit(maoyan), "淘票票":pool.submit(check,now.date(),DAY), "东方福利网":pool.submit(check_dongfang,now.date(),DAY), "中影电影通":pool.submit(check_cfc,now.date(),DAY)}
        for source, job in jobs.items():
            try:
                items, count = job.result()
                matches.extend(items); health[source] = {'ok':True,'rows':count,'matches':len(items)}
            except Exception as exc:
                health[source] = {'ok':False,'error':type(exc).__name__}
                errors.append(source)
    print(json.dumps({'checked_at':now.isoformat(),'sources':health,'matches':matches,'mode':mode},ensure_ascii=False))
    if mode == 'probe':
        if errors: raise RuntimeError('以下票源尚未通过检查：'+','.join(errors))
        return
    if errors and state.get('last_error_day') != now.date().isoformat():
        mail('【监测异常】复联5部分票源检查失败','以下平台当前无法检查：'+','.join(errors)+'。其他正常平台仍继续监测。请手动核对。')
        state['last_error_day'] = now.date().isoformat(); save()
    if len(errors) == len(jobs): raise RuntimeError('所有票源均检查失败')
    if not state.get('started'):
        mail('【已启动】复联5首日 IMAX 晚场提醒', '监测程序已成功读取票务平台排片。目标：成都中影紫荆环球中心旗舰店，2026-12-16，IMAX，18:00及以后。\n此邮件不代表开售。GitHub 定时任务可能延迟。\n'+URL)
        state['started'] = now.isoformat(); save()
    sent = set(state.get('sent',[]))
    fresh = [m for m in matches if match_key(m) not in sent]
    fresh = list({match_key(m):m for m in reversed(fresh)}.values())
    if not fresh: return
    lines = ['票务平台出现符合条件的可选座场次，请尽快打开链接核对余座并购票。', '中影紫荆国际影城（环球中心旗舰店）', '检测时间：'+now.isoformat()]
    for m in fresh: lines.append(f"{m['date']} {m['time']} {m['hall']} {m['format']} [{m['source']}]\n{m['url']}")
    mail('【开售提醒】复联5首日 IMAX 晚场 · 成都环球中心', '\n\n'.join(lines))
    sent.update(match_key(m) for m in fresh)
    state.update(sent=sorted(sent),updated_at=now.isoformat()); save()

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--mode',choices=['probe','monitor','test-email'],default='probe')
    run(a.parse_args().mode)

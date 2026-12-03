"""东方福利网：通过正常浏览器加载获取公开影院排片，登录/验证失败不视作没票。"""
import re
import os
from datetime import datetime, timezone, timedelta

URL = 'https://www.dongfangfuli.com/newmovie/cinema/detail?cinemaId=119157'
TZ = timezone(timedelta(hours=8))

def check(today, target_day, pattern=r'复仇者联盟\s*5|复仇者联盟.*毁灭之日'):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True,channel='chrome' if os.getenv('USE_SYSTEM_CHROME') else None)
        try:
            page = browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai')
            page.set_default_timeout(25000)
            page.goto('https://www.dongfangfuli.com/newmovie/',wait_until='commit',timeout=45000)
            page.locator('[class^="searchCity___"]:visible').click()
            page.get_by_text('成都',exact=True).click()
            with page.expect_response(lambda r: '/gw/app/cinema/detail' in r.url and r.request.method == 'POST',timeout=45000) as response:
                page.goto(URL,wait_until='commit',timeout=45000)
            payload = response.value.json()
            data = payload.get('body') or payload.get('data')
            if not isinstance(data,dict) or not all(s in data.get('name','') for s in ('中影紫荆','环球中心')):
                raise ValueError('东方福利网影院身份或响应结构异常')
            movies = data.get('movies')
            if not isinstance(movies,list) or not movies:
                raise ValueError('东方福利网影片列表为空，不能判定为没票')
            if not any(today.isoformat() in m.get('showDates',[]) for m in movies):
                raise ValueError('东方福利网未返回当日排片')
            page.locator('[class^="rotation___"] img').first.wait_for()
            candidates = [(i,m) for i,m in enumerate(movies) if re.search(pattern,m.get('name',''))]
            results = []
            for index,movie in candidates:
                if target_day not in movie.get('showDates',[]): continue
                page.locator('[class^="rotation___"] img').nth(index).click()
                page.locator('[class^="title___"]').filter(has_text=movie['name']).wait_for()
                day = datetime.fromisoformat(target_day).strftime('%m-%d')
                date = page.locator('[class^="tag___"]').filter(has_text=day)
                if date.count() != 1: raise ValueError('东方福利网目标日期控件不唯一')
                if 'tagActive' not in (date.get_attribute('class') or ''):
                    with page.expect_response(lambda r: '/gw/app/session/list' in r.url and (r.request.post_data_json or {}).get('showDate') == target_day):
                        date.click()
                page.locator('[class^="tag___"][class*="tagActive"]').filter(has_text=day).wait_for()
                # Require a visible enabled buy control in the same row as the start time and IMAX hall.
                page.locator('[class^="row___"]').first.wait_for()
                seen_pages = set()
                for page_number in range(20):
                    signature = page.locator('[class^="row___"]').all_text_contents()
                    signature = tuple(signature)
                    if signature in seen_pages: raise ValueError('东方福利网分页未前进')
                    seen_pages.add(signature)
                    for row in page.locator('[class^="row___"]').all():
                        time = row.locator('[class^="beginTime___"]').inner_text().strip()
                        fields = row.locator('[class^="span___"]').all_text_contents()
                        if len(fields)!=2: raise ValueError('东方福利网场次字段异常')
                        lang,hall = fields
                        if not re.fullmatch(r'\d{2}:\d{2}',time): raise ValueError('东方福利网时间格式异常')
                        if time < '18:00' or 'IMAX' not in (lang+hall).upper(): continue
                        button = row.locator('[class^="addButton___"]').filter(has_text='选座购票')
                        if button.count()!=1 or not button.is_visible() or not button.is_enabled(): continue
                        results.append({'movie':movie['name'],'date':target_day,'time':time,'hall':hall,'format':lang,'source':'东方福利网','url':URL})

                    next_button = page.get_by_role('button',name='right',exact=True)
                    if not next_button.count() or not next_button.is_enabled(): break
                    with page.expect_response(lambda r: '/gw/app/session/list' in r.url and (r.request.post_data_json or {}).get('showDate') == target_day):
                        next_button.click()
                else:
                    raise ValueError('东方福利网超过分页上限')
            return results,len(movies)
        finally:
            browser.close()

if __name__ == '__main__':
    import json
    print('CURRENT-FILM PARSER CHECK (not an alert):')
    print(json.dumps(check(datetime.now(TZ).date(),datetime.now(TZ).date().isoformat(),r'^泥面人$'),ensure_ascii=False))
    print('TARGET-FILM CHECK:')
    print(json.dumps(check(datetime.now(TZ).date(),'2026-12-16'),ensure_ascii=False))

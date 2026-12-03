"""Independent Tao Piao Piao browser adapter; stops at login/verification pages."""
import re
from urllib.parse import parse_qs

URL = 'https://www.taopiaopiao.com/cinemaDetail.htm?cinemaId=77759'

def check(today, target_day):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(locale='zh-CN', timezone_id='Asia/Shanghai')
            page.set_default_timeout(20000)
            page.goto(URL,wait_until='domcontentloaded',timeout=45000)
            title = page.locator('h4.title').inner_text()
            if not all(t in title for t in ('中影紫荆','环球中心')):
                raise ValueError('淘票票影院身份不匹配')
            page.locator('a.movie-name').wait_for()
            page.locator('table.hall-table').filter(has_text='放映时间').wait_for()
            links = page.locator('a[data-param]').all()
            found = []
            today_ok = False
            for link in links:
                text = link.inner_text()
                params = parse_qs(link.get_attribute('data-param') or '')
                if '今天' in text and params.get('showDate') == [today.isoformat()]: today_ok = True
                if re.search(r'复仇者联盟\s*5|复仇者联盟.*毁灭之日',text): found.append(link)
            if not today_ok: raise ValueError('淘票票未加载当前日期排片，不能判定为没票')
            if not found: return [], len(links)
            if len(found) != 1: raise ValueError('淘票票目标影片不唯一')
            found[0].click()
            page.locator('a.movie-name').filter(has_text=re.compile(r'复仇者联盟')).wait_for()
            day_links = [a for a in page.locator('a[data-param]').all() if '日' in a.inner_text() and parse_qs(a.get_attribute('data-param') or '').get('showDate') == [target_day]]
            if not day_links: return [],len(links)
            day_links[0].click()
            page.locator('a.current[data-param]').filter(has_text=re.compile(r'\d+月\d+日')).wait_for()
            active = [parse_qs(a.get_attribute('data-param') or '') for a in page.locator('a.current[data-param]').all() if '日' in a.inner_text()]
            if not active or active[0].get('showDate') != [target_day]: raise ValueError('淘票票日期切换未完成')
            rows = page.locator('table.hall-table').filter(has_text='放映时间').locator('tbody tr').all()
            results = []
            for row in rows:
                if row.locator('td.hall-time em').count() == 0: continue
                start = row.locator('td.hall-time em').inner_text().strip()
                hall = row.locator('td.hall-name').inner_text().strip()
                lang = row.locator('td.hall-type').inner_text().strip()
                seats = row.locator('.to-choose-seat-btn')
                if 'IMAX' not in (hall+' '+lang).upper() or not re.fullmatch(r'\d{2}:\d{2}',start) or start < '18:00': continue
                if seats.count() != 1 or not seats.is_visible() or not seats.is_enabled(): continue
                if 'disabled' in (seats.get_attribute('class') or ''): continue
                if seats.get_attribute('data-cinema-id') != '77759': raise ValueError('淘票票场次影院编号不符')
                if not seats.get_attribute('data-schedule-id'): raise ValueError('淘票票场次编号缺失')
                results.append({'movie':'复仇者联盟5','date':target_day,'time':start,'hall':hall,'format':lang,'url':URL,'source':'淘票票'})
            return results,len(rows)
        finally:
            browser.close()

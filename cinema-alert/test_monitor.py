import unittest
from datetime import date
from monitor import parse, match_key

def page(title='复仇者联盟5', day='20261216', start='20:00', hall='10号IMAX4K激光', button='normal'):
    return f'''<h1>中影紫荆国际影城（环球中心旗舰店）</h1>
    <div class="show-list"><h2 class="movie-name">{title}</h2>
    <span class="date-item">今天 12月3</span><table class="plist"><tr><td>
    <span class="begin-time">{start}</span><span class="hall">{hall}</span><span class="lang">原版2D</span>
    <a class="modal-buy-btn {button}" href="/xseats/{day}0001?movieId=1474442&amp;cinemaId=38297">选座</a>
    </td></tr></table></div>'''

class TestParse(unittest.TestCase):
    def test_cross_platform_dedup(self):
        a = {'date':'2026-12-16','time':'20:00','hall':'10号IMAX4K激光','source':'猫眼'}
        b = dict(a,hall='10号激光IMAX厅',source='淘票票')
        self.assertEqual(match_key(a),match_key(b))
    def test_match(self):
        self.assertEqual(parse(page(),date(2026,12,3))[0][0]['time'],'20:00')
    def test_exclusions(self):
        for kwargs in [{'title':'复仇者联盟4'},{'day':'20261217'},{'start':'17:59'},{'hall':'CINITY'},{'button':'disabled'}]:
            with self.subTest(kwargs=kwargs): self.assertEqual(parse(page(**kwargs),date(2026,12,3))[0],[])
    def test_boundary(self):
        self.assertEqual(len(parse(page(start='18:00'),date(2026,12,3))[0]),1)
    def test_failure_not_empty(self):
        for html in ['<h1>验证页面</h1>',page().replace('今天 12月3','今天 12月2'),page().replace('begin-time','other')]:
            with self.subTest(html=html):
                with self.assertRaises(ValueError): parse(html,date(2026,12,3))
    def test_film_scope(self):
        html = page(title='另一部电影')+page(hall='CINITY')
        self.assertEqual(parse(html,date(2026,12,3))[0],[])

if __name__ == '__main__': unittest.main()

import copy
import unittest
from datetime import date
from cfc import parse

INFO = {'cinemaName':'中影紫荆国际影城（环球中心旗舰店）'}
ROW = {'cinemaNo':'51017641','showTime':'18:00','hallName':'10号IMAX4K激光',
    'showType':'2D','lang':'原声','isHaltSale':0,'showNo':'123',
    'stopSellTime':'2099-12-16 17:59:00'}

def fixture():
    return {'films':[{'cName':'复仇者联盟5','filmNo':'test', 'weekList':[
        {'showdate':'2099/12/03 00:00:00','shows':[dict(ROW)]},
        {'showdate':'2099/12/16 00:00:00','shows':[dict(ROW)]}]}]}

class TestCFC(unittest.TestCase):
    def check(self, data):
        return parse(INFO,data,date(2099,12,3),'2099-12-16')[0]
    def test_opening_day_boundary(self):
        rows=self.check(fixture())
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['time'],'18:00')
        self.assertEqual(rows[0]['source'],'中影电影通')
    def test_no_false_ticket_alert(self):
        for change in [{'showTime':'17:59'},{'hallName':'CINITY'},
                       {'isHaltSale':1},{'showNo':''},
                       {'stopSellTime':'2000-01-01 00:00:00'}]:
            with self.subTest(change=change):
                data=fixture()
                data['films'][0]['weekList'][1]['shows'][0].update(change)
                self.assertEqual(self.check(data),[])
    def test_missing_and_stale_not_treated_as_empty(self):
        for data in [{}, {'films':[]}, fixture()]:
            data=copy.deepcopy(data)
            if data.get('films'):
                data['films'][0]['weekList'].pop(0)
            with self.subTest(data=data), self.assertRaises((ValueError,KeyError)):
                self.check(data)
    def test_wrong_film_and_date(self):
        data=fixture();data['films'][0]['cName']='另一部电影'
        self.assertEqual(self.check(data),[])
        data=fixture();data['films'][0]['weekList'][1]['showdate']='2099/12/17 00:00:00'
        self.assertEqual(self.check(data),[])

if __name__=='__main__': unittest.main()

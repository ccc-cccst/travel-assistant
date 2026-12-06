import hashlib,json,sys,tempfile,time,unittest,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from amap_route import RouteService,CITYCODE

class RouteGeometryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.cache=Path(self.tmp.name)
        self.service=RouteService('',self.cache)
        self.a=[30.17,120.27];self.b=[30.16,120.07]
        self.result={'ok':True,'source':'amap','mode':'car','minutes':26,'km':19.2,
                     'path':[self.a,[30.18,120.19],[30.17,120.12],self.b],
                     'retrievedAt':'2026-11-20T10:00:00+0800'}
        ck=hashlib.sha1(json.dumps(['car',self.a,self.b,CITYCODE['杭州']]).encode()).hexdigest()
        self.file=self.cache/(ck+'.json');self.file.write_text(json.dumps(self.result))
        os.utime(self.file,(time.time()-30*86400,)*2)
    def tearDown(self):self.tmp.cleanup()
    def test_old_geometry_is_available_without_key(self):
        result=self.service.cached_geometry(self.a,self.b,'car','杭州')
        self.assertEqual(result['path'],self.result['path']);self.assertTrue(result['geometryOnly'])
        self.assertEqual(result['retrievedAt'],self.result['retrievedAt'])
    def test_historical_geometry_does_not_replace_current_timing(self):
        result=self.service.route(self.a,self.b,'car','杭州')
        self.assertEqual(result['source'],'estimate');self.assertNotIn('geometryOnly',result)
    def test_mode_direction_and_city_must_match(self):
        self.assertIsNone(self.service.cached_geometry(self.a,self.b,'walk','杭州'))
        self.assertIsNone(self.service.cached_geometry(self.b,self.a,'car','杭州'))
        self.assertIsNone(self.service.cached_geometry(self.a,self.b,'car','上海'))
    def test_estimates_and_corrupt_cache_are_not_road_geometry(self):
        self.file.write_text(json.dumps({**self.result,'source':'estimate'}))
        self.assertIsNone(self.service.cached_geometry(self.a,self.b,'car','杭州'))
        self.file.write_text('{invalid')
        self.assertIsNone(self.service.cached_geometry(self.a,self.b,'car','杭州'))

if __name__=='__main__':unittest.main()

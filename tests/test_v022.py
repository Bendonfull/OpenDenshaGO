import copy, unittest
from engine import Route, ReverseRoute, create_game, continue_service
from test_v016 import fixture


class OriginTimetable(unittest.TestCase):
    def data(self):
        data=fixture()
        data['start_time']=28800
        data['stations'][-1]['arrival']=2945  # 08:49:05 on the forward service.
        return data

    def test_reverse_origin_is_departure_not_forward_arrival(self):
        data=self.data();before=copy.deepcopy(data)
        reverse=ReverseRoute(Route(data))
        self.assertIsNone(reverse.origin['arrival'])
        state=create_game(data,direction='backward').state()
        start,*stops=state['service_stations']
        self.assertEqual(start['name'],'C')
        self.assertIsNone(start['arrival'])
        self.assertEqual(state['service_start_time'],28800)
        arrivals=[state['service_start_time']+(s['arrival'] or 0) for s in [start]+stops]
        self.assertEqual(arrivals,sorted(arrivals))
        self.assertGreater(stops[0]['arrival'],0)
        self.assertEqual(data,before)

    def test_forward_and_middle_origins(self):
        data=self.data()
        for direction,station_id,name in [('forward',None,'S'),('forward',1,'B'),('backward',1,'B')]:
            with self.subTest(direction=direction,station_id=station_id):
                state=create_game(data,direction=direction,start_station=station_id).state()
                self.assertEqual(state['service_stations'][0]['name'],name)
                self.assertIsNone(state['service_stations'][0]['arrival'])
                self.assertEqual(state['service_start_time'],28800)

    def test_turnback_origin_uses_new_service_start_time(self):
        g=create_game(self.data());g.index=2;g.s=g.target()['stop'];g.t=g.target()['arrival'];g.paused=False
        g.station_action()
        self.assertTrue(g.done)
        state=continue_service(g).state()
        self.assertIsNone(state['service_stations'][0]['arrival'])
        self.assertEqual(state['service_start_time'],g.route.start_time+g.release)
        self.assertGreater(state['service_stations'][1]['arrival'],0)


if __name__=='__main__':unittest.main()

"""Run with: python -m unittest -v test_simulator.py"""
import unittest
from network_simulator import Simulator, PROTOCOLS, App


def simulation(protocol='Pure ALOHA', arrivals=None, **overrides):
    args = dict(devices=2, packets=10, load=0, duration=3, ticks=6,
                backoff_min=10, backoff_max=10, seed=42, arrivals=arrivals)
    args.update(overrides)
    return Simulator(protocol, **args)


class EngineTests(unittest.TestCase):
    def test_partial_overlap_corrupts_both_whole_attempts(self):
        s = simulation(arrivals={0: [0], 2: [1]}, ticks=5)
        r = s.run()
        self.assertEqual((r['success'], r['collisions']), (0, 2))
        self.assertEqual(s.history[4]['status'][1], 'collision')
        self.assertEqual(s.history[4]['channel'], 'BUSY')

    def test_adjacent_packets_do_not_collide(self):
        r = simulation(arrivals={0: [0], 3: [1]}).run()
        self.assertEqual((r['success'], r['collisions'], r['throughput']), (2, 0, 1))
        self.assertEqual(r['delay'], 3)

    def test_csma_simultaneous_starts_can_collide(self):
        r = simulation('CSMA', arrivals={0: [0, 1]}, ticks=3).run()
        self.assertEqual((r['attempts'], r['success'], r['collisions']), (2, 0, 2))

    def test_csma_defers_for_busy_channel(self):
        s = simulation('CSMA', arrivals={0: [0], 1: [1]}, backoff_min=2, backoff_max=2)
        r = s.run()
        self.assertEqual((r['success'], r['collisions']), (2, 0))
        self.assertEqual(s.history[1]['attempts'], 1)
        self.assertEqual(s.history[3]['attempts'], 2)

    def test_slotted_waits_for_boundary(self):
        s = simulation('Slotted ALOHA', arrivals={1: [0]}, duration=5, ticks=10)
        r = s.run()
        self.assertEqual(s.history[4]['attempts'], 0)
        self.assertEqual(s.history[5]['attempts'], 1)
        self.assertEqual((r['success'], r['delay']), (1, 9))

    def test_slotted_retries_also_start_at_boundaries(self):
        s = simulation('Slotted ALOHA', arrivals={0: [0, 1]}, duration=5,
                       ticks=60, backoff_min=2, backoff_max=8)
        s.run()
        previous = 0
        for h in s.history:
            if h['attempts'] > previous:
                self.assertEqual(h['tick'] % 5, 0)
            previous = h['attempts']

    def test_same_arrivals_and_repeatable_results(self):
        sims = [simulation(p, load=.2, ticks=100) for p in PROTOCOLS]
        self.assertEqual(sims[0].arrivals, sims[1].arrivals)
        self.assertEqual(sims[0].arrivals, sims[2].arrivals)
        for s in sims:
            self.assertEqual(s.run(), simulation(s.protocol, load=.2, ticks=100).run())

    def test_undecided_attempt_is_not_counted_as_failure(self):
        r = simulation(arrivals={0: [0]}, ticks=2).run()
        self.assertEqual((r['attempts'], r['completed'], r['in_flight']), (1, 0, 1))
        self.assertEqual((r['generated'], r['pending']), (1, 1))
        self.assertIsNone(r['delay'])

    def test_zero_traffic(self):
        r = simulation().run()
        self.assertEqual((r['generated'], r['attempts'], r['throughput']), (0, 0, 0))
        self.assertIsNone(r['delay'])

    def test_packet_conservation_and_metric_bounds_each_tick(self):
        for protocol in PROTOCOLS:
            for seed in range(6):
                s = simulation(protocol, devices=5, load=.1, ticks=100, packets=4,
                               backoff_min=2, backoff_max=8, seed=seed)
                s.run()
                for r in s.history:
                    self.assertEqual(r['attempts'], r['completed'] + r['in_flight'])
                    self.assertEqual(r['generated'], r['success'] + r['pending'])
                    self.assertLessEqual(r['generated'], 20)
                    self.assertTrue(0 <= r['throughput'] <= 1)
                    self.assertTrue(0 <= r['collision_rate'] <= 1)
                    if r['delay'] is not None:
                        self.assertGreaterEqual(r['delay'], 3)

    def test_validation(self):
        for params in ({'devices': 0}, {'load': 1.1}, {'duration': 0},
                       {'backoff_min': 20, 'backoff_max': 1}):
            with self.assertRaises(ValueError):
                simulation(**params)
        s = simulation()
        s.run()
        with self.assertRaises(ValueError):
            s.run()


class PlaybackTests(unittest.TestCase):
    def test_repeated_resume_keeps_one_timer_and_pause_cancels_it(self):
        class Root:
            def __init__(self):
                self.callbacks = {}
            def after(self, delay, callback):
                self.callbacks['timer'] = callback
                return 'timer'
            def after_cancel(self, token):
                del self.callbacks[token]
        app = App.__new__(App)
        app.root = Root()
        app.history = [None] * 3
        app.step, app.playing, app.timer = -1, False, None
        app.advance = lambda: setattr(app, 'step', app.step + 1)
        app.resume()
        app.resume()
        self.assertEqual(app.step, 0)
        self.assertEqual(len(app.root.callbacks), 1)
        app.pause()
        self.assertFalse(app.root.callbacks)
        app.next_step()
        self.assertEqual(app.step, 1)
        self.assertFalse(app.playing)


if __name__ == '__main__':
    unittest.main()

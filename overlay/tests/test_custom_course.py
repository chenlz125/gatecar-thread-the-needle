from copy import deepcopy
import unittest

from custom_course import CustomCourse, default_map, validate_map
from simulation import Simulation


class FieldRulesTests(unittest.TestCase):
    def setUp(self):
        self.layout = default_map()

    def test_sample_and_invalid_dimensions(self):
        self.assertEqual(validate_map(self.layout), self.layout)
        cases = [
            ('gate-1', 'y', .55, '50 cm'),
            ('cylinder-1', 'x', 1.30, '50 cm'),
            ('bump-1', 'radius', .10, 'radius'),
            ('grid-1', 'pitch', .011, 'pitch'),
        ]
        for ident, field, value, message in cases:
            with self.subTest(ident=ident):
                layout = deepcopy(self.layout)
                next(obj for obj in layout['objects'] if obj['id'] == ident)[field] = value
                with self.assertRaisesRegex(ValueError, message):
                    validate_map(layout)

    def test_route_avoids_solid_objects_and_starts_at_spawn(self):
        course = CustomCourse(self.layout)
        self.assertEqual([gate['id'] for gate in course.gates], self.layout['gate_order'])
        self.assertEqual(list(course.points[0]), list(course.start[:2]))
        self.assertTrue(all(course.field.clear(x, y) for x, y in course.points))
        self.assertTrue(all(a['progress'] < b['progress'] for a, b in zip(course.gates, course.gates[1:])))

    def test_fixed_and_random_run_with_signal_interrupt(self):
        sim = Simulation()
        try:
            for order in ('fixed', 'random'):
                with self.subTest(order=order):
                    sim.reset(dict(course='custom',custom_order=order,custom_signal='pause'))
                    for _ in range(60):
                        self.assertLessEqual(sim.penalty_seconds, 0)
                        if sim.status not in ('ready','running'):
                            break
                        sim.step(100)
                    self.assertEqual(sim.status, 'passed')
                    self.assertEqual(len(sim.gate_passes), 3)
                    self.assertEqual(sim.snapshot()['speed'], 0)
                    ids = [gate['id'] for gate in sim.gates]
                    if order == 'fixed':
                        self.assertEqual(ids, self.layout['gate_order'])
                    else:
                        self.assertNotEqual(ids, self.layout['gate_order'])
        finally:
            sim.close()

    def test_switch_and_hold(self):
        for signal, visits, event in [
            ('switch', [1, 0, 2], '未过门，系统切换目标门'),
            ('hold', [0, 0, 1, 2], '当前门保持激活，需再穿一次'),
        ]:
            with self.subTest(signal=signal):
                sim = Simulation()
                try:
                    sim.reset(dict(course='custom', custom_order='fixed', custom_signal=signal))
                    for _ in range(75):
                        if sim.status not in ('ready','running'):
                            break
                        sim.step(100)
                    self.assertEqual(sim.status, 'passed')
                    self.assertEqual([index for index, _ in sim.gate_passes], visits)
                    self.assertEqual(sim.penalty_seconds, 0)
                    self.assertIn(event, [item['event'] for item in sim.events])
                finally:
                    sim.close()

    def test_spawn_at_gate_approach_and_overlapping_gate_diagnostic(self):
        layout=deepcopy(self.layout)
        layout['objects'][0]['x']=layout['objects'][1]['x']-.34
        self.assertGreater(CustomCourse(layout).length,1.)
        a,b=layout['objects'][1:3]
        a.update(x=1.,y=1.)
        b.update(x=1.,y=1.)
        with self.assertRaisesRegex(ValueError, 'gate-1.*gate-2.*重叠'):
            validate_map(layout)

    def test_demo_crosses_both_surfaces(self):
        sim=Simulation()
        try:
            sim.reset(dict(course='custom',custom_order='fixed'))
            pitches=[]
            for _ in range(100):
                if sim.status not in ('ready','running'):
                    break
                sim.step(35)
                pitches.append(abs(sim.snapshot()['terrain_visual_pitch_deg']))
            self.assertEqual(sim.status,'passed')
            self.assertLess(min(row['grip'] for row in sim.history),.7)
            self.assertLess(min(row['suction_factor'] for row in sim.history),.35)
            self.assertGreater(max(pitches),1)
            events=[event['event'] for event in sim.events]
            self.assertIn('进入栅格地',events)
            self.assertIn('进入圆形矮丘',events)
        finally:
            sim.close()

    def test_contact_blocks_gate_post_and_can_reverse_free(self):
        sim=Simulation()
        try:
            sim.reset(dict(course='custom',custom_order='fixed',controller='manual',manual_speed=.45))
            gx,gy=sim.gates[0]['centre']
            sim.x,sim.y,sim.yaw=gx-.25,gy+.205,0.
            sim.step(130)
            self.assertEqual(sim.status,'running')
            self.assertEqual(sim.penalty_seconds,0)
            self.assertTrue(any('接触门柱' in event['event'] for event in sim.events))
            stop_x=sim.x
            sim.cfg['manual_speed']=-.45
            sim.step(100)
            self.assertLess(sim.x,stop_x-.06)
        finally:
            sim.close()

    def test_cylinder_is_displaced_without_time_penalty(self):
        sim=Simulation()
        try:
            sim.reset(dict(course='custom',custom_order='fixed',controller='manual',manual_speed=.45))
            cylinder=sim.course.field.cylinders[0]
            x,y=cylinder['x'],cylinder['y']
            sim.x,sim.y,sim.yaw=x-.31,y,0.
            sim.step(120)
            self.assertEqual(sim.status,'running')
            self.assertGreater(cylinder['x'],x+.04)
            self.assertEqual(sim.penalty_seconds,0)
        finally:
            sim.close()

    def test_failed_import_preserves_existing_course(self):
        sim = Simulation()
        try:
            course = sim.course
            with self.assertRaises(ValueError):
                sim.reset(dict(course='custom',custom_map={}))
            self.assertIs(sim.course,course)
        finally:
            sim.close()

    def test_wrong_gate_crossing_adds_thirty_seconds(self):
        sim = Simulation()
        try:
            sim.reset(dict(course='custom',custom_order='fixed',controller='manual',manual_speed=.4))
            gate=sim.gates[1]
            sim.x, sim.y = gate['centre']
            sim.y -= .02
            sim.yaw = gate['heading']
            sim.vl = sim.vr = .4
            sim.step(25)
            self.assertEqual(sim.penalty_seconds,30)
            self.assertEqual(sim.gate_passes,[])
        finally:
            sim.close()


if __name__ == '__main__':
    unittest.main()

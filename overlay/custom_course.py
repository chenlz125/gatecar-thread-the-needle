"""Editable metre-based field and forward-only Ackermann route planning."""
from heapq import heappop, heappush
from itertools import combinations, count
from math import atan2, ceil, cos, hypot, pi, radians, sin, tan
from pathlib import Path
import json
import re
import random

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parent
# Dimensions refer to the rear axle and include the swept front wheels.
BODY_RADIUS = .13
WHEELBASE = .105
TRACK_WIDTH = .09
BODY_REAR = -.024
BODY_FRONT = .125
BODY_HALF_WIDTH = .060
GRID_LIFT = .006
POST_RADIUS = .025
GATE_FRAME_HALF_DEPTH = .025
RULE_CLEARANCE = .50
SPECS = {
    'start': {'angle': (-360, 360)},
    'gate': {'angle': (-360, 360), 'width': (.35, 1.5), 'height': (.2, 1)},
    'grid': {'angle': (-360, 360), 'width': (.1, 3), 'length': (.1, 3), 'pitch': (.004, .010)},
    'bump': {'radius': (.125, .125), 'height': (.015, .015)},
    'cylinder': {'radius': (.10, .10), 'height': (.20, .20)},
}


def default_map():
    return json.loads((ROOT / 'web/practice-map.json').read_text(encoding='utf-8-sig'))


def number(data, key, low, high):
    value = data.get(key)
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f'{key} 需为 {low:g}–{high:g} 范围内的数值')
    return value


def gate_footprint(item):
    """Top-view footprint including the modeled 50 mm-deep post feet."""
    heading = radians(item['angle'])
    x, y = item['x'], item['y']
    vx, vy = cos(heading), sin(heading)
    half_width = item['width'] / 2 + 2*POST_RADIUS
    return Polygon([
        (x + local_x*vx - local_y*vy, y + local_x*vy + local_y*vx)
        for local_x, local_y in [
            (-GATE_FRAME_HALF_DEPTH, -half_width), (GATE_FRAME_HALF_DEPTH, -half_width),
            (GATE_FRAME_HALF_DEPTH, half_width), (-GATE_FRAME_HALF_DEPTH, half_width),
        ]
    ])


def validate_map(data):
    if not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] != 1:
        raise ValueError('请选择版本 1 的场地图 JSON')
    width, height = (number(data, key, 2, 4) for key in ('width', 'height'))
    name = data.get('name')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
        raise ValueError('场地名称需为 1–60 字')
    objects = data.get('objects')
    if not isinstance(objects, list) or not 2 <= len(objects) <= 32:
        raise ValueError('场地需含 2–32 个元素')
    normalized = {}
    for obj in objects:
        if not isinstance(obj, dict):
            raise ValueError('无效场地元素')
        kind, uid = obj.get('type'), obj.get('id')
        if not isinstance(uid, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', uid) or uid in normalized:
            raise ValueError('元素编号无效或重复')
        if not isinstance(kind, str) or kind not in SPECS:
            raise ValueError('未知场地元素类型')
        item = dict(id=uid, type=kind, x=number(obj, 'x', 0, width), y=number(obj, 'y', 0, height))
        if kind == 'cylinder':
            obj = {**obj, 'radius': .10, 'height': .20}
        item.update({key: number(obj, key, *limits) for key, limits in SPECS[kind].items()})
        angle = radians(item.get('angle', 0))
        x, y = item['x'], item['y']
        if kind == 'grid':
            dx = (abs(cos(angle)) * item['length'] + abs(sin(angle)) * item['width']) / 2
            dy = (abs(sin(angle)) * item['length'] + abs(cos(angle)) * item['width']) / 2
        elif kind == 'gate':
            dx = abs(sin(angle)) * (item['width'] / 2 + 2*POST_RADIUS) + abs(cos(angle)) * GATE_FRAME_HALF_DEPTH + RULE_CLEARANCE
            dy = abs(cos(angle)) * (item['width'] / 2 + 2*POST_RADIUS) + abs(sin(angle)) * GATE_FRAME_HALF_DEPTH + RULE_CLEARANCE
        else:
            dx = dy = item.get('radius', BODY_RADIUS)
        if x < dx - 1e-9 or x + dx > width + 1e-9 or y < dy - 1e-9 or y + dy > height + 1e-9:
            detail = '门体外缘到场边需至少 50 cm' if kind == 'gate' else '超出场地边界'
            raise ValueError(f'{uid}：{detail}')
        normalized[uid] = item
    if sum(item['type'] == 'start' for item in normalized.values()) != 1:
        raise ValueError('需要且仅能设置一个发车点')
    gates = {uid for uid, item in normalized.items() if item['type'] == 'gate'}
    ordered_gates = [item for item in normalized.values() if item['type'] == 'gate']
    gate_shapes = [(obj['id'], gate_footprint(obj)) for obj in ordered_gates]
    for (left_id, left), (right_id, right) in combinations(gate_shapes, 2):
        if left.intersects(right):
            raise ValueError(f'{left_id} 与 {right_id} 的门体占地重叠，请移动或旋转一扇门')
    cylinders = [obj for obj in normalized.values() if obj['type'] == 'cylinder']
    for a, b in combinations(cylinders, 2):
        if hypot(a['x']-b['x'], a['y']-b['y']) < a['radius'] + b['radius'] - 1e-9:
            raise ValueError(f"{a['id']} 与 {b['id']} 的圆柱重叠")
    for obj in cylinders:
        for gate in ordered_gates:
            distance = hypot(obj['x']-gate['x'], obj['y']-gate['y']) - obj['radius']
            if distance < RULE_CLEARANCE - 1e-9:
                raise ValueError(f"{obj['id']} 离 {gate['id']} 中心仅 {distance*100:.1f} cm（量到圆柱外缘），需至少 50 cm")
    order = data.get('gate_order')
    if not isinstance(order, list) or not 1 <= len(order) <= 8 or any(not isinstance(uid, str) for uid in order) or len(order) != len(gates) or set(order) != gates:
        raise ValueError('请设置 1–8 扇门，穿门顺序须包含每扇门一次')
    return dict(version=1, name=name.strip(), width=width, height=height, objects=list(normalized.values()), gate_order=order)


def offset(pose, distance):
    x, y, yaw = pose
    return x + distance * cos(yaw), y + distance * sin(yaw), yaw


def angle_delta(angle):
    return (angle + pi) % (2 * pi) - pi


class Field:
    def __init__(self, data, radius):
        self.width, self.height = data['width'], data['height']
        self.radius = radius
        self.cylinders = [obj.copy() for obj in data['objects'] if obj['type'] == 'cylinder']
        self.posts = []
        by_id = {obj['id']: obj for obj in data['objects']}
        self.planes = []
        for uid in data['gate_order']:
            obj = by_id[uid]
            hx, hy = cos(radians(obj['angle'])), sin(radians(obj['angle']))
            x, y, half = obj['x'], obj['y'], obj['width'] / 2
            self.planes.append((uid, x, y, hx, hy, half))
            for side in (-1, 1):
                self.posts.append((x - side * hy * (half+POST_RADIUS), y + side * hx * (half+POST_RADIUS), POST_RADIUS))

    def inside(self, x, y):
        r = self.radius
        return r <= x <= self.width - r and r <= y <= self.height - r

    def post_clear(self, x, y):
        return all(hypot(x-cx, y-cy) >= self.radius + radius for cx, cy, radius in self.posts)

    def post_penetration(self, x, y, yaw):
        # Circle against the swept-width vehicle rectangle in its local frame.
        cos_yaw, sin_yaw = cos(yaw), sin(yaw)
        depth = 0.
        for cx, cy, radius in self.posts:
            dx, dy = cx-x, cy-y
            local_x = dx*cos_yaw + dy*sin_yaw
            local_y = dy*cos_yaw - dx*sin_yaw
            gap_x = max(BODY_REAR-local_x, local_x-BODY_FRONT, 0.)
            gap_y = max(abs(local_y)-BODY_HALF_WIDTH, 0.)
            depth = max(depth, radius-hypot(gap_x,gap_y))
        return depth

    def clear(self, x, y):
        return self.inside(x, y) and self.post_clear(x, y) and all(
            hypot(x-obj['x'], y-obj['y']) >= self.radius + obj['radius'] for obj in self.cylinders
        )

    def move_cylinders(self, x, y, yaw, travel):
        if not travel:
            return []
        contacts = []
        for obj in self.cylinders:
            dx, dy = obj['x'] - x, obj['y'] - y
            distance = hypot(dx, dy)
            overlap = self.radius + obj['radius'] - distance
            if overlap > 0:
                nx, ny = (dx/distance, dy/distance) if distance > 1e-9 else (cos(yaw), sin(yaw))
                shove = min(overlap, abs(travel))
                obj['x'] += nx*shove
                obj['y'] += ny*shove
                contacts.append(obj['id'])
        return contacts

    def segment(self, a, b, allowed_gate=None):
        x, y = b[:2]
        if not self.clear(x, y):
            return False
        for uid, cx, cy, hx, hy, half in self.planes:
            if uid == allowed_gate:
                continue
            u0 = (a[0] - cx) * hx + (a[1] - cy) * hy
            u1 = (x - cx) * hx + (y - cy) * hy
            if min(u0, u1) <= 0 <= max(u0, u1) and u0 != u1:
                t = u0 / (u0 - u1)
                lateral = (y * t + a[1] * (1-t) - cy) * hx - (x * t + a[0] * (1-t) - cx) * hy
                if abs(lateral) < half:
                    return False
        return True


def path_length(points):
    return sum(hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(points, points[1:]))


def connector(start, goal, max_curve, field):
    """Try cubic Bézier connections with the requested endpoint tangents."""
    distance = hypot(start[0] - goal[0], start[1] - goal[1])
    if distance < .015 or abs(angle_delta(atan2(goal[1]-start[1], goal[0]-start[0]) - start[2])) > 1.6:
        return None
    candidates = []
    for factor in (.33, .47, .64):
        a, b, c, d = start, offset(start, distance * factor), offset(goal, -distance * factor), goal
        steps = max(8, ceil(distance / .016))
        points = [start]
        for index in range(steps + 1):
            t = index / steps
            u = 1 - t
            x, y = (u**3*a[i] + 3*u*u*t*b[i] + 3*u*t*t*c[i] + t**3*d[i] for i in (0, 1))
            dx, dy = (3*(u*u*(b[i]-a[i]) + 2*u*t*(c[i]-b[i]) + t*t*(d[i]-c[i])) for i in (0, 1))
            ddx, ddy = (6*(u*(c[i]-2*b[i]+a[i]) + t*(d[i]-2*c[i]+b[i])) for i in (0, 1))
            velocity = hypot(dx, dy)
            point = (x, y, atan2(dy, dx))
            if velocity < 1e-7 or abs(dx*ddy - dy*ddx) > max_curve * velocity**3 or not field.segment(points[-1], point):
                break
            if index:
                points.append(point)
        else:
            candidates.append(points)
    return min(candidates, key=path_length, default=None)


def advance(pose, distance, curvature):
    if curvature == 0:
        return offset(pose, distance)
    x, y, yaw = pose
    end = yaw + distance * curvature
    return x + (sin(end)-sin(yaw))/curvature, y + (cos(yaw)-cos(end))/curvature, end


def leg(start, goal, max_curve, field):
    if hypot(start[0]-goal[0], start[1]-goal[1]) < 1e-6 and abs(angle_delta(start[2]-goal[2])) < 1e-6:
        return [start]

    def key(pose):
        x, y, yaw = pose
        return round(x/.075), round(y/.075), round(yaw/(pi/12)) % 24

    def heuristic(pose):
        return max(hypot(pose[0]-goal[0], pose[1]-goal[1]),
                   abs(angle_delta(pose[2]-goal[2])) / max_curve)

    sequence = count()
    queue = [(heuristic(start), next(sequence), 0., start, None)]
    best = {key(start): 0.}
    winner = None
    shortest = float('inf')
    for _ in range(14000):
        if not queue:
            break
        estimate, _, cost, pose, link = heappop(queue)
        if estimate >= shortest:
            break
        if cost > best[key(pose)]:
            continue
        result = connector(pose, goal, max_curve, field) if heuristic(pose) < 2.4 else None
        if result is not None:
            length = cost + path_length(result)
            if length < shortest:
                shortest = length
                winner = result, link
        for curvature in (-max_curve, -max_curve/2, 0, max_curve/2, max_curve):
            points = [advance(pose, .02 * step, curvature) for step in range(1, 8)]
            if not all(field.segment(a, b) for a, b in zip([pose, *points], points)):
                continue
            endpoint = points[-1]
            cell = key(endpoint)
            distance = cost + .14
            if distance < best.get(cell, float('inf')):
                best[cell] = distance
                heappush(queue, (distance + heuristic(endpoint), next(sequence), distance, endpoint, (points, link)))
    if winner is None:
        return None
    result, link = winner
    chunks = [result[1:]]
    while link is not None:
        points, link = link
        chunks.append(points)
    return [start, *(point for chunk in reversed(chunks) for point in chunk)]


class CustomCourse:
    kind = 'custom'

    def __init__(self, data, lateral_offset=0, yaw_offset=0, random_seed=None, repeat_first=False):
        self.layout = validate_map(data)
        self.objects = {obj['id']: obj for obj in self.layout['objects']}
        spawn = next(obj for obj in self.objects.values() if obj['type'] == 'start')
        heading = radians(spawn['angle'])
        self.start = (spawn['x'] - lateral_offset*sin(heading), spawn['y'] + lateral_offset*cos(heading), heading + radians(yaw_offset))
        order = self.layout['gate_order'][:]
        if random_seed is not None:
            random.Random(random_seed).shuffle(order)
        self.field = Field(self.layout, BODY_RADIUS)
        self.version = 0
        self.gates = [self.gate_payload(uid, i) for i, uid in enumerate(order)]
        self.gate = self.gates[0]
        self.bumps = [obj for obj in self.objects.values() if obj['type'] == 'bump']
        self.grids = [obj for obj in self.objects.values() if obj['type'] == 'grid']
        self.plan_from(self.start, [order[0], *order] if repeat_first else order)

    def gate_payload(self, uid, i):
        obj = self.objects[uid]
        return dict(id=uid, name=f'电磁门 {i+1}', centre=[obj['x'], obj['y']],
                    width=obj['width'], height=obj['height'], heading=radians(obj['angle']))

    def plan_from(self, start, order):
        planning_field = Field(self.layout, BODY_RADIUS + .018)
        planning_field.cylinders = self.field.cylinders
        if not planning_field.clear(*start[:2]):
            raise ValueError('起始位置离边界或障碍太近')
        max_curve = tan(radians(29)) / WHEELBASE
        path = [start]
        indices = []
        for ordinal, uid in enumerate(order, 1):
            obj = self.objects[uid]
            centre = obj['x'], obj['y'], radians(obj['angle'])
            before = offset(centre, -.34)
            crossing = [offset(centre, .02 * index) for index in range(-16, 18)]
            if not planning_field.clear(*before[:2]) or not all(
                planning_field.segment(a, b, uid) for a, b in zip([before, *crossing], crossing)
            ):
                raise ValueError(f'{uid}（第 {ordinal} 个目标）的门洞或两侧直行区空间不足；请移开附近元素或旋转门')
            route = leg(path[-1], before, max_curve, planning_field)
            if route is None:
                raise ValueError(f'无法规划到 {uid}（第 {ordinal} 个目标），请调整发车点、门朝向或障碍')
            path.extend(route[1:])
            indices.append(len(path) + 16)
            path.extend(crossing)
        self.points = np.asarray(path)[:, :2]
        self.s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(self.points, axis=0), axis=1))]
        self.length = float(self.s[-1])
        gate_indices = {gate['id']: i for i, gate in enumerate(self.gates)}
        self.visits = [gate_indices[uid] for uid in order]
        for gate in self.gates:
            occurrences = [index for index, ident in enumerate(order) if ident == gate['id']]
            if occurrences:
                gate['progress'] = float(self.s[indices[occurrences[0]]])
        self.version += 1

    def locate(self, xy, progress=None):
        # Search a local arc-length window to avoid jumping at route intersections.
        lo, hi = (0, len(self.s)) if progress is None else np.searchsorted(self.s, [progress-.30, progress+.42])
        deltas = self.points[lo:hi] - xy
        distances = np.einsum('ij,ij->i', deltas, deltas)
        index = int(np.argmin(distances))
        return float(self.s[index + lo]), float(np.sqrt(distances[index])), index + lo

    def target(self, progress, lookahead=.25):
        return self.points[min(len(self.s)-1, np.searchsorted(self.s, progress + lookahead))]

    def height(self, xy):
        x, y = xy
        return max((obj['height'] * (1+cos(pi*ratio))/2
                    for obj in self.bumps if (ratio := hypot(x-obj['x'], y-obj['y']) / obj['radius']) < 1), default=0.)

    def grid_height(self, x, y):
        for obj in self.grids:
            yaw = radians(obj['angle'])
            dx, dy = x-obj['x'], y-obj['y']
            u, v = dx*cos(yaw)+dy*sin(yaw), -dx*sin(yaw)+dy*cos(yaw)
            if abs(u) <= obj['length']/2 and abs(v) <= obj['width']/2:
                spacing = obj['pitch']+.002
                # Effective tire displacement over alternating lattice ribs.
                return GRID_LIFT+.00010*(cos(2*pi*u/spacing)+cos(2*pi*v/spacing))
        return 0.

    def on_grid(self, x, y):
        return self.grid_height(x,y) > 0.

    def is_road(self, xy, width, gap):
        # This competition-style room has open floor and no painted guide line.
        return np.zeros(xy.shape[:-1], dtype=bool)

    @staticmethod
    def surface_name(surface):
        height, pitch, roll, grid, _, _ = surface
        if height > GRID_LIFT*grid + .0003:
            return '圆形矮丘'
        if grid:
            return '栅格地'
        return '平地'

    def surface(self, x, y, yaw):
        # Sample the four wheel contact patches in the current direction of travel.
        fwd_x, fwd_y = cos(yaw), sin(yaw)
        wheels = [(x + along*fwd_x - side*fwd_y, y + along*fwd_y + side*fwd_x)
                  for along in (0., WHEELBASE) for side in (-TRACK_WIDTH/2, TRACK_WIDTH/2)]
        boards = [self.grid_height(*point) for point in wheels]
        heights = [self.height(point)+board for point, board in zip(wheels, boards)]
        grid_share = sum(board > 0 for board in boards)/4
        pitch = atan2((heights[2]+heights[3]-heights[0]-heights[1])/2, WHEELBASE)
        roll = atan2((heights[1]+heights[3]-heights[0]-heights[2])/2, TRACK_WIDTH)
        # A board's openings bleed suction. Values are training assumptions.
        suction = 1. - .78*grid_share
        grip = 1. - .42*grid_share
        return (sum(heights)/4, pitch, roll, grid_share, suction, grip)

    def element(self, progress, index):
        x, y = self.points[index]
        if self.height((x, y)) > .0005:
            return '突起地', 0
        if self.on_grid(x, y):
            return '栅格地', 0
        return '开放场地', 0

    def payload(self):
        return dict(kind=self.kind, layout=self.layout, points=self.points.tolist(), gates=self.gates, visits=self.visits, length_m=self.length, route_version=self.version)

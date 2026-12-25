import math

from .config import cfg, SPEEDS
from .util import CLK, clamp

LIMIT = 1.52


def speed(key):
    return SPEEDS[int(clamp(cfg['aim'][key], 0, len(SPEEDS) - 1))] * 30.0 / CLK.fps


def reach(scene):
    return clamp(min(25, scene.view.height - 6, scene.view.width // 2 - 4), 8, 25)


class KeyAim:
    def __init__(self):
        self.angle = 0.0
        self.face = 0
        self.last_mv = 0
        self.dist = None
        self.wall = None
        self.offset = None
        self.point = None

    def fight(self, scene, origin, facing, mv, left, right, up, down, blocked=None):
        self.offset = self.point = None
        if left != right:
            self.face = -1 if left else 1
        elif mv and mv != self.last_mv:
            self.face = 0
        self.last_mv = mv
        face = self.face or facing
        base = reach(scene)
        step = 0.1 * speed('aim') * (min(1.0, base / self.wall) if self.wall else 1.0)
        self.angle = clamp(self.angle + (up - down) * step, -LIMIT, LIMIT)

        def at(d):
            return origin[0] + face * math.cos(self.angle) * d, origin[1] + math.sin(self.angle) * d * 0.5

        self.wall = None
        if blocked is not None:
            d = 5
            while True:
                x, y = at(d)
                if not (0 <= x - scene.camera.transform.x < scene.view.width and 0 <= scene.camera.transform.y - y < scene.view.height):
                    break
                if blocked(x, y):
                    self.wall = d
                    break
                d += 2
        target = max(6, self.wall) if self.wall else base
        self.dist = target if self.dist is None else self.dist + (target - self.dist) * 0.5
        return at(self.dist)

    def cursor(self, scene, anchor, start, left, right, up, down):
        if self.offset is None:
            self.offset = [start[0] - anchor[0], start[1] - anchor[1]]
        step = 1.5 * speed('cursor')
        x = anchor[0] + self.offset[0] + (right - left) * step
        y = anchor[1] + self.offset[1] + (up - down) * step * 0.5
        x = clamp(x, scene.camera.transform.x + 1, scene.camera.transform.x + scene.view.width - 2)
        y = clamp(y, scene.camera.transform.y - scene.view.height + 2, scene.camera.transform.y - 1)
        self.offset = [x - anchor[0], y - anchor[1]]
        self.point = (x, y)
        return self.point

"""A stylised 3D (cartoon) Sourav who recites a shayari on a terrace at night. Everything is built from code in Blender.

blender -b --factory-startup -P scene.py -- OUT_DIR START END [STEP] [PERCENT] [SAMPLES]
Reads mouth.json (one 0..1 mouth opening per frame, 24 a second, made by mouth.py) from this folder. Frames come out as
PNG, so many machines can each render a part (.github/workflows/reel-3d.yml).
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

HERE = Path(__file__).resolve().parent
ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT, START, END = ARGS[0], int(ARGS[1]), int(ARGS[2])
STEP = int(ARGS[3]) if len(ARGS) > 3 else 1
PERCENT = int(ARGS[4]) if len(ARGS) > 4 else 100
SAMPLES = int(ARGS[5]) if len(ARGS) > 5 else 24
MOUTH = json.loads((HERE / 'mouth.json').read_text())
FPS, LAST = 24, len(MOUTH)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------- small helpers ----------
def material(name, color, rough=0.5, sss=0.0, metal=0.0, glow=0.0, coat=0.0, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Sheen Weight'].default_value = sheen
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = (0.10, 0.035, 0.018)
        b.inputs['Subsurface Scale'].default_value = 0.6
    if glow:
        b.inputs['Emission Color'].default_value = (*color, 1)
        b.inputs['Emission Strength'].default_value = glow
    return m


def finish(o, mat, parent=None, smooth=True):
    if mat:
        o.data.materials.append(mat)
    if smooth and o.type == 'MESH':
        for p in o.data.polygons:
            p.use_smooth = True
    if parent:
        o.parent = parent
    return o


def ball(loc, scale, mat=None, parent=None, rot=(0, 0, 0), seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = scale if hasattr(scale, '__len__') else (scale,) * 3
    return finish(o, mat, parent)


def tube(points, radii, mat, parent=None, res=8, flat=1.0):
    """A soft tapered strand through `points` with a radius at each."""
    c = bpy.data.curves.new('tube', 'CURVE')
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.resolution_u, c.use_fill_caps = '3D', 1.0, 5, res, True
    s = c.splines.new('NURBS')
    s.points.add(len(points) - 1)
    for p, xyz, r in zip(s.points, points, radii):
        p.co, p.radius = (*xyz, 1), r
    s.use_endpoint_u, s.order_u = True, min(4, len(points))
    o = bpy.data.objects.new('tube', c)
    scene.collection.objects.link(o)
    c.materials.append(mat)
    if parent:
        o.parent = parent
    return o


def clay(parts, mat, voxel, smooth=10, parent=None):
    """Melt overlapping balls and tubes into one smooth body, like clay."""
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    r = o.modifiers.new('melt', 'REMESH')
    r.mode, r.voxel_size, r.use_smooth_shade = 'VOXEL', voxel, True
    s = o.modifiers.new('soft', 'SMOOTH')
    s.factor, s.iterations = 0.5, smooth
    bpy.ops.object.convert(target='MESH')
    o.data.materials.clear()
    return finish(o, mat, parent)


def empty(loc, parent=None):
    o = bpy.data.objects.new('pivot', None)
    scene.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    return o


# ---------- colours ----------
SKIN = material('skin', (0.50, 0.255, 0.140), 0.48, sss=0.22)
LIP = material('lip', (0.40, 0.135, 0.105), 0.42, sss=0.15)
HAIR = material('hair', (0.012, 0.009, 0.008), 0.55, sheen=0.15)
BRISTLE = material('bristle', (0.010, 0.008, 0.007), 0.68, sheen=0.1)
WHITE = material('eye white', (0.86, 0.84, 0.80), 0.18, coat=0.6)
IRIS = material('iris', (0.085, 0.032, 0.012), 0.2, coat=1.0)
BLACK = material('pupil', (0.002, 0.002, 0.002), 0.08, coat=1.0)
TOOTH = material('teeth', (0.80, 0.76, 0.68), 0.25, coat=0.4)
INSIDE = material('mouth inside', (0.060, 0.010, 0.010), 0.6)
GOLD = material('gold', (0.95, 0.60, 0.18), 0.22, metal=1.0)
CLAY = material('kulhad', (0.42, 0.165, 0.075), 0.8)
TEA = material('tea', (0.33, 0.135, 0.045), 0.15, coat=0.6)

# stubble: the lower face a little darker and cooler
nt = SKIN.node_tree
co, sep = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ')
ramp, mix = nt.nodes.new('ShaderNodeValToRGB'), nt.nodes.new('ShaderNodeMix')
nt.links.new(co.outputs['Object'], sep.inputs[0])
rng = nt.nodes.new('ShaderNodeMapRange')
rng.inputs['From Min'].default_value, rng.inputs['From Max'].default_value = -1.15, -0.25
nt.links.new(sep.outputs['Z'], rng.inputs['Value'])
ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (0.55, 0.55, 0.55, 1)
ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.85, (0, 0, 0, 1)
nt.links.new(rng.outputs[0], ramp.inputs[0])
mix.data_type = 'RGBA'
mix.inputs['A'].default_value, mix.inputs['B'].default_value = (0.50, 0.255, 0.140, 1), (0.235, 0.120, 0.080, 1)
nt.links.new(ramp.outputs[0], mix.inputs['Factor'])
nt.links.new(mix.outputs['Result'], nt.nodes['Principled BSDF'].inputs['Base Color'])

# teal shirt with cream flowers
SHIRT = material('shirt', (0.02, 0.20, 0.21), 0.75, sheen=0.4)
nt = SHIRT.node_tree
co, vor = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeTexVoronoi')
wob, add = nt.nodes.new('ShaderNodeTexNoise'), nt.nodes.new('ShaderNodeVectorMath')
vor.inputs['Scale'].default_value, wob.inputs['Scale'].default_value = 3.4, 9
scl = nt.nodes.new('ShaderNodeVectorMath')
scl.operation, scl.inputs[1].default_value = 'SCALE', (0, 0, 0)
scl.inputs['Scale'].default_value = 0.10
nt.links.new(co.outputs['Object'], wob.inputs['Vector'])
nt.links.new(wob.outputs['Color'], scl.inputs[0])
nt.links.new(co.outputs['Object'], add.inputs[0])
nt.links.new(scl.outputs[0], add.inputs[1])
nt.links.new(add.outputs[0], vor.inputs['Vector'])
ramp = nt.nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.interpolation = 'CONSTANT'
e = ramp.color_ramp.elements
e[0].position, e[0].color = 0.0, (0.72, 0.30, 0.10, 1)
e[1].position, e[1].color = 0.10, (0.80, 0.72, 0.56, 1)
n = e.new(0.27)
n.color = (0.035, 0.300, 0.270, 1)
n = e.new(0.33)
n.color = (0.02, 0.215, 0.225, 1)
nt.links.new(vor.outputs['Distance'], ramp.inputs[0])
nt.links.new(ramp.outputs[0], nt.nodes['Principled BSDF'].inputs['Base Color'])

# ---------- the head (its own space: face looks to -Y, centre of the skull at 0) ----------
body = empty((0, 0, 0))
neck = empty((0, 0.10, 2.62), body)
head = empty((0, -0.05, 0.98), neck)

skull = clay([
    ball((0, 0.10, 0.22), (0.80, 0.90, 0.80)),        # skull
    ball((0, -0.06, -0.10), (0.72, 0.76, 0.74)),      # face
    ball((0, -0.16, -0.62), (0.53, 0.58, 0.46)),      # long narrow jaw
    ball((0, -0.52, -0.88), (0.25, 0.22, 0.18)),      # chin
    ball((0.38, -0.50, -0.20), (0.24, 0.22, 0.17)),   # cheekbones
    ball((-0.38, -0.50, -0.20), (0.24, 0.22, 0.17)),
    ball((0, -0.66, 0.26), (0.50, 0.15, 0.13)),       # brow
], SKIN, 0.035, 14, head)
nose = clay([
    tube([(0, -0.74, 0.18), (0, -0.90, -0.05), (0, -1.03, -0.24)], [0.075, 0.095, 0.125], SKIN),
    ball((0, -1.03, -0.27), (0.145, 0.13, 0.115)),
    ball((0.115, -0.90, -0.29), (0.095, 0.11, 0.085)),
    ball((-0.115, -0.90, -0.29), (0.095, 0.11, 0.085)),
    ball((0, -0.72, -0.10), (0.16, 0.16, 0.30)),
], SKIN, 0.02, 7, head)
for side in (1, -1):
    ear = clay([
        ball((side * 0.80, 0.05, -0.08), (0.075, 0.17, 0.25), rot=(0.15, 0, side * 0.35)),
        ball((side * 0.80, 0.01, -0.28), (0.065, 0.09, 0.10)),
    ], SKIN, 0.02, 5, head)
    ball((side * 0.845, 0.00, -0.05), (0.035, 0.09, 0.14), LIP, head, rot=(0.15, 0, side * 0.35))
    bpy.ops.mesh.primitive_torus_add(location=(side * 0.835, -0.03, -0.42), major_radius=0.075, minor_radius=0.017,
                                     rotation=(0, math.pi / 2, 0.5))
    finish(bpy.context.object, GOLD, head)

# eyes: ball, iris and pupil turn together; lids are caps that rotate down for a blink
gaze, lids = [], []
for side in (1, -1):
    eye = empty((side * 0.300, -0.575, 0.045), head)
    turn = empty((0, 0, 0), eye)
    ball((0, 0, 0), (0.205, 0.205, 0.185), WHITE, turn)
    ball((0, -0.128, 0), (0.108, 0.085, 0.108), IRIS, turn)
    ball((0, -0.176, 0), (0.057, 0.046, 0.057), BLACK, turn)
    ball((side * -0.02 + 0.035, -0.212, 0.045), 0.017, material('spark', (1, 1, 1), 0.2, glow=3), turn, seg=12)
    gaze.append(turn)
    for upper in (True, False):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=1, location=(0, 0, 0))
        lid = bpy.context.object
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(lid.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < 0.0], context='VERTS')
        bm.to_mesh(lid.data)
        bm.free()
        lid.scale = (0.228, 0.226, 0.208)
        if not upper:
            lid.rotation_euler = (math.pi, 0, 0)
        so = lid.modifiers.new('thick', 'SOLIDIFY')
        so.thickness, so.offset = (0.07 if upper else 0.022), 1
        finish(lid, SKIN if upper else SKIN, eye)
        lids.append((lid, upper))
    # strong eyebrow, slightly raised at the outer third
    for dz, w in ((0, 1.0), (0.030, 0.75)):
        tube([(side * 0.095, -0.785, 0.255 + dz * .5), (side * 0.25, -0.790, 0.315 + dz), (side * 0.43, -0.715, 0.325 + dz),
              (side * 0.605, -0.560, 0.235 + dz * .3)], [0.036 * w, 0.056 * w, 0.050 * w, 0.010], BRISTLE, head)
    # lash line
    tube([(side * 0.12, -0.735, 0.10), (side * 0.27, -0.800, 0.155), (side * 0.42, -0.755, 0.13), (side * 0.50, -0.66, 0.05)],
         [0.006, 0.013, 0.013, 0.005], HAIR, head)

# mouth: opens below the moustache
cavity = ball((0, -0.700, -0.600), (0.185, 0.075, 0.05), INSIDE, head)
teeth = ball((0, -0.735, -0.560), (0.135, 0.050, 0.032), TOOTH, head)
lower = tube([(-0.19, -0.655, -0.60), (-0.09, -0.765, -0.635), (0, -0.790, -0.645), (0.09, -0.765, -0.635), (0.19, -0.655, -0.60)],
             [0.018, 0.043, 0.050, 0.043, 0.018], LIP, head)
upper_lip = tube([(-0.20, -0.655, -0.585), (-0.09, -0.775, -0.545), (0, -0.790, -0.555), (0.09, -0.775, -0.545), (0.20, -0.655, -0.585)],
                 [0.012, 0.030, 0.028, 0.030, 0.012], LIP, head)

# the handlebar moustache: three layered strands a side, tips curled up
for side in (1, -1):
    for n, (dz, dy, r) in enumerate(((0, 0, 1.0), (0.040, 0.025, 0.72), (-0.035, 0.018, 0.70))):
        tube([(side * 0.015, -0.90 + dy, -0.425 + dz), (side * 0.13, -0.925 + dy, -0.470 + dz), (side * 0.27, -0.84 + dy, -0.535 + dz),
              (side * 0.40, -0.70 + dy, -0.535 + dz * .6), (side * 0.50, -0.625, -0.465), (side * 0.525, -0.625, -0.385),
              (side * 0.475, -0.665, -0.355)],
             [0.055 * r, 0.090 * r, 0.084 * r, 0.052 * r, 0.027, 0.016, 0.006], BRISTLE, head)

# hair: a cap with short sides, and thick swept-up locks on top
cap = ball((0, 0.17, 0.33), (0.835, 0.905, 0.775), HAIR, head)
bm = __import__('bmesh').new()
bm.from_mesh(cap.data)
__import__('bmesh').ops.delete(bm, geom=[v for v in bm.verts if v.co.y < -0.62 or (v.co.z < -0.42) or (v.co.z < 0.18 and v.co.y < -0.12)],
                              context='VERTS')
bm.to_mesh(cap.data)
bm.free()
cap.modifiers.new('thick', 'SOLIDIFY').thickness = 0.05
for _ in range(430):
    a, d = random.uniform(0, 2 * math.pi), math.sqrt(random.random())
    x, y = 0.80 * d * math.cos(a), 0.12 + 0.86 * d * math.sin(a)
    edge = 1 - (x / 0.835) ** 2 - ((y - 0.17) / 0.905) ** 2
    if edge <= 0.03 or y < -0.60:
        continue
    z = 0.33 + 0.775 * math.sqrt(edge) - 0.02
    front = max(0, min(1, (0.25 - y) / 0.8))                 # longest at the forehead
    top = max(0, 1 - (abs(x) / 0.74) ** 2.6)                 # short at the sides
    lift = (0.07 + 0.20 * top + 0.20 * front * top) * random.uniform(0.75, 1.2)
    sweep = (0.10 + 0.24 * top) * random.uniform(0.6, 1.3)   # over to one side
    out = Vector((x * 0.25, (y - 0.17) * 0.18, 0))
    wide = (0.030 + 0.030 * top) * random.uniform(0.8, 1.25)
    tube([(x, y, z), (x + out.x + sweep * .25, y + out.y - 0.10 * front, z + lift * .72),
          (x + out.x + sweep * .75, y + out.y + 0.02, z + lift), (x + out.x + sweep * 1.25, y + out.y + 0.14, z + lift * .80)],
         [wide, wide * 1.05, wide * .7, 0.004], HAIR, head, res=5)
for side in (1, -1):  # sideburns
    for n in range(52):
        y, z = -0.42 + 0.0105 * n + random.uniform(-.02, .02), (0.62 if n % 2 else 0.42) - 0.006 * n
        long = random.uniform(.24, .36) * (1.5 if 18 < n < 34 and not n % 2 else 1)
        w = math.sqrt(max(0, 1 - ((y - .10) / .90) ** 2 - ((z - .22) / .80) ** 2))
        x2 = 0.72 * math.sqrt(max(0, 1 - ((y + .06) / .76) ** 2 - ((z - long + .10) / .74) ** 2))
        tube([(side * (0.80 * w + .005), y, z), (side * (max(x2, 0.80 * w * .93) + .012), y + .03, z - long * .6), (side * (x2 + .002), y + .05, z - long)],
             [0.040, 0.034, 0.005], BRISTLE, head, res=4)

# ---------- body ----------
throat = clay([tube([(0, 0.12, 2.0), (0, 0.10, 2.5), (0, 0.02, 3.0)], [0.40, 0.33, 0.33], SKIN)], SKIN, 0.05, 4, body)
torso = clay([
    ball((0, 0.12, 1.15), (0.93, 0.58, 1.05)),
    ball((0, 0.10, 1.72), (1.02, 0.50, 0.46)),
    ball((0.86, 0.10, 1.70), (0.37, 0.37, 0.36)),
    ball((-0.86, 0.10, 1.70), (0.37, 0.37, 0.36)),
    ball((0, 0.12, 2.02), (0.60, 0.40, 0.28)),
    ball((0, 0.15, 0.30), (0.90, 0.60, 0.80)),
], SHIRT, 0.05, 10, body)
for side in (1, -1):  # open collar
    tube([(side * 0.42, 0.42, 2.34), (side * 0.47, 0.02, 2.30), (side * 0.30, -0.36, 2.10), (side * 0.12, -0.50, 1.86)],
         [0.09, 0.11, 0.12, 0.03], SHIRT, body)
tube([(0, -0.52, 1.80), (0, -0.60, 1.45), (0, -0.60, 0.7)], [0.02, 0.022, 0.02], material('placket', (0.012, 0.09, 0.10), 0.8), body)
for z in (1.62, 1.28, 0.94):
    ball((0, -0.605, z), (0.035, 0.018, 0.035), TOOTH, body, seg=16)


def arm(side, elbow, wrist, parent):
    clay([tube([(side * 0.95, 0.08, 1.70), (side * 1.12, -0.02, 1.25), elbow], [0.33, 0.29, 0.25], SHIRT),
          tube([elbow, tuple((a + b) / 2 for a, b in zip(elbow, wrist))], [0.25, 0.225], SHIRT)], SHIRT, 0.045, 6, parent)
    clay([tube([elbow, tuple((a * .45 + b * .55) for a, b in zip(elbow, wrist)), wrist], [0.17, 0.155, 0.125], SKIN)], SKIN, 0.04, 3, parent)


# his right hand (screen left) rests round a clay cup of tea; the other hand moves with the words
cup_hand = empty((0, 0, 0), body)
arm(-1, (-1.12, -0.28, 0.72), (-0.52, -0.98, 0.98), cup_hand)
cup = Vector((-0.40, -1.20, 1.10))
bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.150, radius2=0.215, depth=0.42, location=cup)
finish(bpy.context.object, CLAY, cup_hand)
bpy.context.object.modifiers.new('round', 'BEVEL').width = 0.02
bpy.ops.mesh.primitive_torus_add(location=cup + Vector((0, 0, 0.21)), major_radius=0.200, minor_radius=0.022)
finish(bpy.context.object, CLAY, cup_hand)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.185, depth=0.01, location=cup + Vector((0, 0, 0.212)))
finish(bpy.context.object, TEA, cup_hand)
fingers = [ball((-0.55, -1.08, 1.05), (0.13, 0.17, 0.20))]
for n in range(4):
    z = 1.21 - n * 0.095
    fingers.append(tube([(-0.62, -1.10, z), (-0.59, -1.33, z), (-0.40, -1.435, z - .01), (-0.24, -1.37, z - .01)],
                        [0.055, 0.056, 0.052, 0.042], SKIN))
fingers.append(tube([(-0.52, -0.99, 1.16), (-0.36, -0.965, 1.22), (-0.20, -1.06, 1.24)], [0.065, 0.058, 0.045], SKIN))
clay(fingers, SKIN, 0.018, 4, cup_hand)

talk_hand = empty((1.12, -0.25, 0.70), body)
part = empty((-1.12, 0.25, -0.70), talk_hand)
arm(1, (1.12, -0.28, 0.72), (0.98, -0.98, 1.18), part)
palm = [ball((0.96, -1.13, 1.32), (0.17, 0.085, 0.19), rot=(0.35, 0, 0.15))]
for n, (x, tilt, long) in enumerate(((1.10, .16, .27), (1.01, .05, .32), (0.92, -.05, .31), (0.83, -.17, .24))):
    palm.append(tube([(x, -1.18, 1.43), (x + tilt * .5, -1.27, 1.43 + long * .55), (x + tilt * .9, -1.29, 1.43 + long)],
                     [0.050, 0.048, 0.038], SKIN))
palm.append(tube([(0.84, -1.10, 1.24), (0.70, -1.18, 1.32), (0.63, -1.24, 1.43)], [0.062, 0.054, 0.042], SKIN))
clay(palm, SKIN, 0.018, 4, part)
bpy.ops.mesh.primitive_torus_add(location=(1.0, -0.93, 1.13), major_radius=0.150, minor_radius=0.026, rotation=(0.95, 0, 0.1))
finish(bpy.context.object, GOLD, part)

# ---------- the terrace at night ----------
WALL = material('wall', (0.17, 0.085, 0.060), 0.9)
nt = WALL.node_tree
br, tc = nt.nodes.new('ShaderNodeTexBrick'), nt.nodes.new('ShaderNodeTexCoord')
br.inputs['Color1'].default_value, br.inputs['Color2'].default_value = (0.21, 0.085, 0.052, 1), (0.13, 0.050, 0.034, 1)
br.inputs['Mortar'].default_value, br.inputs['Scale'].default_value = (0.06, 0.045, 0.04, 1), 1.6
mp = nt.nodes.new('ShaderNodeMapping')
mp.inputs['Rotation'].default_value = (math.pi / 2, 0, 0)
nt.links.new(tc.outputs['Object'], mp.inputs[0])
nt.links.new(mp.outputs[0], br.inputs['Vector'])
nt.links.new(br.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
bump = nt.nodes.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.5
nt.links.new(br.outputs['Fac'], bump.inputs['Height'])
bump.invert = True
nt.links.new(bump.outputs[0], nt.nodes['Principled BSDF'].inputs['Normal'])


def box(loc, size, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, mat, smooth=False)


box((0, 2.6, 0.85), (14, 0.35, 1.9), WALL)
box((0, 2.6, 1.86), (14, 0.50, 0.14), material('coping', (0.22, 0.17, 0.14), 0.8))
box((0, 0, -0.6), (30, 12, 0.1), material('floor', (0.07, 0.05, 0.045), 0.7))
CITY = material('city', (0.012, 0.016, 0.035), 0.9)
for n in range(34):
    x, y, h = -17 + n + random.uniform(-.4, .4), random.uniform(18, 26), random.uniform(1.2, 5.2)
    box((x, y, h / 2 - 1), (random.uniform(.8, 1.7), 1, h), CITY)
    for _ in range(int(h * 2.4)):
        warm = random.choice([(1, .55, .2), (1, .72, .38), (1, .42, .14), (.6, .75, 1)])
        ball((x + random.uniform(-.5, .5), y - .62, random.uniform(-.4, h - 1.2)), 0.055,
             bpy.data.materials.get(str(warm)) or material(str(warm), warm, glow=9), seg=8)
WOOD = material('wood', (0.20, 0.085, 0.035), 0.42, coat=0.3)
nt = WOOD.node_tree
wv, tc, cr = nt.nodes.new('ShaderNodeTexWave'), nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeValToRGB')
wv.bands_direction = 'Y'
wv.inputs['Scale'].default_value, wv.inputs['Distortion'].default_value, wv.inputs['Detail'].default_value = 1.6, 5, 3
cr.color_ramp.elements[0].color, cr.color_ramp.elements[1].color = (0.085, 0.032, 0.013, 1), (0.25, 0.105, 0.042, 1)
nt.links.new(tc.outputs['Object'], wv.inputs['Vector'])
nt.links.new(wv.outputs['Color'], cr.inputs[0])
nt.links.new(cr.outputs[0], nt.nodes['Principled BSDF'].inputs['Base Color'])
box((0, -1.75, 0.34), (7, 1.9, 0.16), WOOD)
box((0, -1.6, -0.2), (6.4, 1.4, 0.9), material('table side', (0.05, 0.02, 0.01), 0.7))
BULB = material('bulb', (1.0, 0.56, 0.20), glow=14)
WIRE = material('wire', (0.01, 0.01, 0.01), 0.8)
for row, (y, top, sag) in enumerate(((2.0, 5.15, .75), (3.6, 5.9, .9))):
    pts = [(x, y, top - sag * (1 - (x / 4.6) ** 2)) for x in [-4.6 + i * .46 for i in range(21)]]
    tube(pts, [0.012] * len(pts), WIRE)
    for x, yy, z in pts[::2]:
        ball((x, yy, z - 0.10), (0.070, 0.070, 0.090), BULB, seg=16)
box((1.25, -1.95, 0.455), (0.95, 0.68, 0.07), material('diary', (0.25, 0.028, 0.026), 0.55))
box((1.25, -1.95, 0.500), (0.90, 0.64, 0.03), material('paper', (0.75, 0.68, 0.53), 0.8))
tube([(0.98, -2.12, 0.535), (1.45, -1.80, 0.535)], [0.022, 0.022], GOLD)
moon = ball((2.5, 30, 12.2), 1.15, material('moon', (1.0, 0.93, 0.78), glow=2.2))
POT = material('pot', (0.33, 0.12, 0.06), 0.8)
LEAF = material('leaf', (0.025, 0.10, 0.030), 0.55)
for px in (-2.35, 2.55):
    bpy.ops.mesh.primitive_cone_add(vertices=40, radius1=0.24, radius2=0.34, depth=0.5, location=(px, 2.45, 2.18))
    finish(bpy.context.object, POT)
    for n in range(26):
        a, r, h = random.uniform(0, 6.28), random.uniform(.2, .62), random.uniform(.45, 1.05)
        tube([(px, 2.45, 2.4), (px + math.cos(a) * r * .5, 2.45 + math.sin(a) * r * .5, 2.4 + h * .8),
              (px + math.cos(a) * r, 2.45 + math.sin(a) * r, 2.4 + h * .75)], [0.018, 0.050, 0.006], LEAF, res=5)

world = bpy.data.worlds.new('night')
scene.world = world
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes['Background']
tc, sep, ramp = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ'), nt.nodes.new('ShaderNodeValToRGB')
nt.links.new(tc.outputs['Generated'], sep.inputs[0])
nt.links.new(sep.outputs['Z'], ramp.inputs[0])
e = ramp.color_ramp.elements
e[0].position, e[0].color = 0.0, (0.115, 0.050, 0.075, 1)
e[1].position, e[1].color = 0.55, (0.006, 0.012, 0.045, 1)
n = e.new(0.16)
n.color = (0.030, 0.030, 0.095, 1)
nt.links.new(ramp.outputs[0], bg.inputs[0])
bg.inputs[1].default_value = 1.0
for n in range(110):  # stars
    ball((random.uniform(-14, 14), 34, random.uniform(5, 26)), random.uniform(.010, .026),
         bpy.data.materials.get('star') or material('star', (.85, .9, 1), glow=6), seg=6)


def light(kind, loc, target, power, color, size):
    l = bpy.data.lights.new(kind, 'AREA')
    l.energy, l.color, l.size = power, color, size
    o = bpy.data.objects.new(kind, l)
    scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


light('key', (-3.4, -4.2, 5.6), (0, -0.3, 3.2), 330, (1.0, 0.76, 0.52), 1.8)
light('fill', (3.8, -4.6, 3.0), (0, -0.2, 2.8), 75, (0.55, 0.68, 1.0), 3.5)
light('rim right', (2.9, 2.0, 5.4), (0, 0, 3.4), 330, (0.50, 0.66, 1.0), 1.4)
light('rim left', (-2.9, 1.9, 4.8), (0, 0, 3.2), 260, (1.0, 0.58, 0.26), 1.2)
light('eyes', (0.3, -5.4, 4.2), (0, -0.5, 3.6), 32, (1.0, 0.90, 0.80), 0.8)

# ---------- the acting ----------
def noise(t, seed, speed=1.0):
    return sum(math.sin(t * speed * f + seed * p) / (n + 1) for n, (f, p) in enumerate(((0.9, 1.3), (1.7, 2.9), (2.9, 4.1)))) / 1.8


blinks, t = [], 1.3
while t < LAST / FPS:
    blinks.append(t)
    t += random.uniform(2.1, 4.2)
soft = [sum(MOUTH[max(0, i - 9):i + 10]) / len(MOUTH[max(0, i - 9):i + 10]) for i in range(LAST)]
for f in range(1, LAST + 1):
    t, open_, energy = (f - 1) / FPS, MOUTH[f - 1], soft[f - 1]

    def key(o, path):
        o.keyframe_insert(path, frame=f)
    head.rotation_euler = Euler((0.03 + 0.045 * noise(t, 1, .8) - 0.075 * energy, 0.045 * noise(t, 2, .6), 0.10 * noise(t, 3, .45)))
    key(head, 'rotation_euler')
    body.scale.z = 1 + 0.006 * math.sin(t * 1.7)
    body.rotation_euler = Euler((0, 0.012 * noise(t, 5, .4), 0.03 * noise(t, 6, .35)))
    key(body, 'scale'), key(body, 'rotation_euler')
    talk_hand.rotation_euler = Euler((0.16 - 0.62 * energy + 0.08 * noise(t, 8, 1.1), 0.13 * noise(t, 9, .8), 0.18 * noise(t, 10, .7)))
    key(talk_hand, 'rotation_euler')
    look = Euler((0.05 * noise(t, 11, .5), 0, 0.10 * round(noise(t, 12, .55) * 2) / 2))
    for g in gaze:
        g.rotation_euler = look
        key(g, 'rotation_euler')
    shut = max([max(0, 1 - abs(t - b) / 0.10) for b in blinks] + [0])
    for lid, upper in lids:
        base = -0.46 if upper else math.pi + 0.50  # rest: relaxed upper lid
        lid.rotation_euler.x = base + ((0.98 * shut) if upper else (-0.42 * shut - 0.08 * open_))
        key(lid, 'rotation_euler')
    cavity.scale = (0.175 - 0.035 * open_, 0.085, 0.020 + 0.105 * open_)
    cavity.location.z = -0.592 - 0.085 * open_
    key(cavity, 'scale'), key(cavity, 'location')
    teeth.scale.z = 0.012 + 0.024 * min(1, open_ * 2.2)
    key(teeth, 'scale')
    lower.location = (0, 0.012 * open_, -0.185 * open_)
    lower.scale.x = 1 - 0.16 * open_
    key(lower, 'location'), key(lower, 'scale')

# ---------- camera ----------
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.lens, cam.data.sensor_fit = 58, 'VERTICAL'
cam.data.sensor_height = 36
focus = empty((0, -0.75, 3.62))
cam.data.dof.use_dof, cam.data.dof.focus_object, cam.data.dof.aperture_fstop = True, focus, 0.9
for f in range(1, LAST + 1, 6):
    k = (f - 1) / LAST
    k = k * k * (3 - 2 * k)
    cam.location = (-0.85 + 1.25 * k, -9.4 + 2.5 * k, 3.45 + 0.10 * k)
    aim = Vector((0.02, -0.2, 2.78 + 0.50 * k))
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.keyframe_insert('location', frame=f)
    cam.keyframe_insert('rotation_euler', frame=f)

# ---------- render ----------
r = scene.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y, r.fps = 2 * round(5.4 * PERCENT), 2 * round(9.6 * PERCENT), FPS
r.image_settings.file_format = 'PNG'
r.use_persistent_data = True
c = scene.cycles
c.device, c.samples, c.use_adaptive_sampling, c.adaptive_threshold = 'CPU', SAMPLES, True, 0.03
c.use_denoising, c.denoiser = True, 'OPENIMAGEDENOISE'
c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 5, 3, 3, 2
c.sample_clamp_indirect = 4
c.caustics_reflective = c.caustics_refractive = False
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.35
for f in range(START, min(END, LAST) + 1, STEP):
    scene.frame_set(f)
    r.filepath = f'{OUT}/f{f:04d}.png'
    bpy.ops.render.render(write_still=True)
    print('FRAME', f, flush=True)

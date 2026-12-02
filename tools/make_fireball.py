#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generate media/models/Fireball.gltf: a self-contained, parted, animated fireball.

Usage: python3 tools/make_fireball.py vendor/barehands/media/models/Fireball.gltf
"""
import base64, json, math, struct, sys

out_path = sys.argv[1]
buf = bytearray()
views, accessors = [], []


def add(data, fmt, count, kind, target=None, minmax=None):
    while len(buf) % 4:
        buf.append(0)
    offset = len(buf)
    buf.extend(struct.pack('<' + fmt * (len(data)), *data))
    view = {'buffer': 0, 'byteOffset': offset, 'byteLength': len(buf) - offset}
    if target:
        view['target'] = target
    views.append(view)
    acc = {'bufferView': len(views) - 1, 'componentType': 5126 if fmt == 'f' else 5123,
           'count': count, 'type': kind}
    if minmax:
        acc['min'], acc['max'] = minmax
    accessors.append(acc)
    return len(accessors) - 1


def mesh_data(shape, rings=16, segs=24):
    """Unit sphere, or a teardrop pointing +Y ("flame")."""
    pos, nor, idx = [], [], []
    for r in range(rings + 1):
        v = r / rings
        phi = v * math.pi                      # 0 at top (+Y) .. pi at bottom
        y, rad = math.cos(phi), math.sin(phi)
        if shape == 'flame':
            # pinch the top into a licking tip, keep a round belly
            t = (y + 1) / 2                    # 0 bottom .. 1 top
            rad *= (1 - t) ** 0.9 * 1.25 + 0.02
            y = y * 1.35 + 0.25 * t
        for s in range(segs + 1):
            th = s / segs * 2 * math.pi
            x, z = rad * math.cos(th), rad * math.sin(th)
            pos += [x, y, z]
            n = math.sqrt(x * x + y * y + z * z) or 1
            nor += [x / n, y / n, z / n]
    for r in range(rings):
        for s in range(segs):
            a = r * (segs + 1) + s
            b = a + segs + 1
            idx += [a, b, a + 1, b, b + 1, a + 1]
    xs, ys, zs = pos[0::3], pos[1::3], pos[2::3]
    mm = ([min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)])
    p = add(pos, 'f', len(pos) // 3, 'VEC3', 34962, mm)
    n = add(nor, 'f', len(nor) // 3, 'VEC3', 34962)
    i = add(idx, 'H', len(idx), 'SCALAR', 34963)
    return p, n, i


def material(name, color, emissive, strength, alpha=1.0):
    m = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': color + [alpha],
         'metallicFactor': 0.0, 'roughnessFactor': 0.6},
         'emissiveFactor': emissive, 'extensions': {'KHR_materials_emissive_strength': {'emissiveStrength': strength}}}
    if alpha < 1:
        m['alphaMode'] = 'BLEND'
        m['doubleSided'] = True
    return m


materials = [
    material('Hot core', [1.0, 0.78, 0.3], [1.0, 0.62, 0.15], 1.4),
    material('Glow', [1.0, 0.22, 0.02], [0.9, 0.16, 0.0], 1.0, alpha=0.4),
    material('Flame', [0.95, 0.18, 0.02], [0.85, 0.12, 0.0], 1.0),
    material('Flame tip', [1.0, 0.45, 0.04], [1.0, 0.35, 0.02], 1.1),
    material('Ember', [1.0, 0.6, 0.12], [1.0, 0.5, 0.08], 1.4),
]
sphere, flame = mesh_data('sphere'), mesh_data('flame')
meshes = []


def mesh(geom, mat):
    p, n, i = geom
    meshes.append({'primitives': [{'attributes': {'POSITION': p, 'NORMAL': n}, 'indices': i, 'material': mat}]})
    return len(meshes) - 1


m_core, m_glow = mesh(sphere, 0), mesh(sphere, 1)
m_flame, m_tip, m_ember = mesh(flame, 2), mesh(flame, 3), mesh(sphere, 4)


def quat(axis, angle):
    s = math.sin(angle / 2)
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2)]


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


nodes = [
    {'name': 'Core', 'mesh': m_core, 'scale': [0.3] * 3},
    {'name': 'Glow', 'mesh': m_glow, 'scale': [0.5] * 3},
]
flame_ids = []
for k in range(8):                       # a ring of flames licking outward and up
    th = k / 8 * 2 * math.pi
    out = [math.cos(th), 0, math.sin(th)]
    # tilt +Y (the tip) toward the outward direction, 55 degrees, then spin to face it
    tilt = quat([0, 0, -1], math.radians(55))
    spin = quat([0, 1, 0], -th)
    nodes.append({'name': f'Flame {k + 1}', 'mesh': m_flame if k % 2 else m_tip,
                  'translation': [out[0] * 0.32, 0.05 + 0.06 * (k % 3), out[2] * 0.32],
                  'rotation': qmul(spin, tilt), 'scale': [0.16, 0.3 + 0.05 * (k % 3), 0.16]})
    flame_ids.append(len(nodes) - 1)
crown = []
for k, (x, z, h) in enumerate([(0, 0, 0.42), (0.12, 0.05, 0.3), (-0.1, -0.08, 0.32)]):   # rising tips
    nodes.append({'name': f'Crown {k + 1}', 'mesh': m_tip, 'translation': [x, 0.3, z], 'scale': [0.13, h, 0.13]})
    crown.append(len(nodes) - 1)
tail = []
for k, (y, z, length) in enumerate([(0.0, 0.0, 0.62), (0.12, 0.08, 0.48), (-0.1, -0.06, 0.5),
                                    (0.05, -0.14, 0.4), (-0.04, 0.15, 0.42)]):   # a comet tail streaming to -X,
    # so the fireball has a front and a back and every turn is visible
    point_back = qmul(quat([0, 0, 1], math.radians(90)), quat([0, 1, 0], math.radians(15 * k)))
    nodes.append({'name': f'Tail {k + 1}', 'mesh': m_flame if k % 2 == 0 else m_tip,
                  'translation': [-0.28 - 0.4 * length, y, z], 'rotation': point_back,
                  'scale': [0.15 - 0.015 * k, length, 0.15 - 0.015 * k]})
    tail.append(len(nodes) - 1)
ember_ids = []
for k in range(10):                      # embers drifting in a tilted orbit
    th = k / 10 * 2 * math.pi
    rr = 0.72 + 0.12 * (k % 3)
    nodes.append({'name': f'Ember {k + 1}', 'mesh': m_ember,
                  'translation': [rr * math.cos(th), 0.25 * math.sin(3 * th), rr * math.sin(th)],
                  'scale': [0.035 + 0.01 * (k % 2)] * 3})
    ember_ids.append(len(nodes) - 1)
nodes.append({'name': 'Flames', 'children': flame_ids + crown + tail})
flames_group = len(nodes) - 1
nodes.append({'name': 'Embers', 'children': ember_ids, 'rotation': quat([1, 0, 0], math.radians(12))})
embers_group = len(nodes) - 1
nodes.append({'name': 'Fireball', 'children': [0, 1, flames_group, embers_group]})
root = len(nodes) - 1

# Animations: the core breathes, the flames swirl, the embers orbit the other way.
keys = [0, 1, 2, 3, 4]
period = 4.0
times = add([period * k / 4 for k in keys], 'f', 5, 'SCALAR', minmax=([0.0], [period]))
pulse_t = add([0, 0.5, 1.0, 1.5, 2.0], 'f', 5, 'SCALAR', minmax=([0.0], [2.0]))
orbit = [c for k in keys for c in qmul(quat([1, 0, 0], math.radians(12)), quat([0, 1, 0], -2 * math.pi * k / 4))]
pulse = [c for s in [0.3, 0.34, 0.3, 0.33, 0.3] for c in [s] * 3]
glow = [c for s in [0.5, 0.56, 0.5, 0.54, 0.5] for c in [s] * 3]
a_orbit = add(orbit, 'f', 5, 'VEC4')
a_pulse = add(pulse, 'f', 5, 'VEC3')
a_glow = add(glow, 'f', 5, 'VEC3')
# No constant swirl: a turn should read as the presenter's command, not idle motion.
animation = {'name': 'Burn', 'samplers': [
    {'input': times, 'output': a_orbit, 'interpolation': 'LINEAR'},
    {'input': pulse_t, 'output': a_pulse, 'interpolation': 'LINEAR'},
    {'input': pulse_t, 'output': a_glow, 'interpolation': 'LINEAR'}],
    'channels': [
    {'sampler': 0, 'target': {'node': embers_group, 'path': 'rotation'}},
    {'sampler': 1, 'target': {'node': 0, 'path': 'scale'}},
    {'sampler': 2, 'target': {'node': 1, 'path': 'scale'}}]}

gltf = {'asset': {'version': '2.0', 'generator': 'Jarvis procedural fireball'},
        'extensionsUsed': ['KHR_materials_emissive_strength'],
        'scene': 0, 'scenes': [{'nodes': [root]}], 'nodes': nodes, 'meshes': meshes, 'materials': materials,
        'animations': [animation], 'accessors': accessors, 'bufferViews': views,
        'buffers': [{'byteLength': len(buf), 'uri': 'data:application/octet-stream;base64,' + base64.b64encode(bytes(buf)).decode()}]}
with open(out_path, 'w') as f:
    json.dump(gltf, f, separators=(',', ':'))
print(f'{out_path}: {len(nodes)} nodes, {len(meshes)} meshes, {len(buf)} bytes of geometry')

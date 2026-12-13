#!/usr/bin/env python3
"""Print how Rebocap rotates the chest and left thigh in world axes (axis-angle relative
to the pose at start). Used to pin down the axis mapping to SlimeVR."""
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor"))
import rebocap_ws_sdk  # noqa: E402

JOINTS = {9: "胸", 1: "左太もも"}
latest = {}


def on_pose(sdk, trans, pose24, static_index, ts):
    for j in JOINTS:
        latest[j] = pose24[j]


def mul(a, b):  # quaternions as (x, y, z, w)
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def conj(q):
    return (-q[0], -q[1], -q[2], q[3])


def axis_angle(q):
    x, y, z, w = q
    if w < 0:
        x, y, z, w = -x, -y, -z, -w
    s = math.sqrt(x * x + y * y + z * z)
    ang = math.degrees(2 * math.atan2(s, w))
    if s < 1e-6:
        return (0.0, 0.0, 0.0), 0.0
    return (x / s, y / s, z / s), ang


coord = sys.argv[1] if len(sys.argv) > 1 else "BlenderCoordinate"
sdk = rebocap_ws_sdk.RebocapWsSdk(getattr(rebocap_ws_sdk.CoordinateType, coord), use_global_rotation=True)
sdk.set_pose_msg_callback(on_pose)
if sdk.open(7690, host="127.0.0.1", name="reborn_app", uid=0) != 0:
    sys.exit("Rebocap に接続できません")
print(f"座標系 {coord}。Aポーズで正面を向いて静止してください（3秒後に基準を取ります）", flush=True)
time.sleep(3)
while len(latest) < len(JOINTS):
    time.sleep(0.1)
base = dict(latest)
print("基準を取りました。1) 上半身を左にひねって数秒保持 → 戻す  2) 左脚を前に上げて数秒保持 → 下ろす", flush=True)
end = time.time() + 40
try:
    while time.time() < end:
        parts = []
        for j, name in JOINTS.items():
            (ax, ay, az), ang = axis_angle(mul(latest[j], conj(base[j])))
            parts.append(f"{name}: {ang:5.1f}° 軸({ax:+.2f},{ay:+.2f},{az:+.2f})" if ang > 15 else f"{name}: --")
        print("  ".join(parts), flush=True)
        time.sleep(0.5)
finally:
    sdk.close()

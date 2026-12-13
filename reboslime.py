#!/usr/bin/env python3
"""ReboSlime (Linux fork): Rebocap -> SlimeVR Server.

Receives the 24 solved joint rotations from the Rebocap host over the official
WebSocket SDK (port 7690) and forwards the selected joints to SlimeVR Server as
IMU trackers over the SlimeVR UDP protocol. SlimeVR then solves positions itself.

The Linux SDK lives in vendor/rebocap_ws_sdk (see fetch-sdk.sh).
"""
import argparse
import json
import os
import socket
import struct
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))
import rebocap_ws_sdk  # noqa: E402

CONFIG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
VERSION = CONFIG["version"]
FW_STRING = "ReboSlime"
MAC = b"RBSLM1"

# Rebocap/SMPL joint index -> SlimeVR TrackerPosition id (sent as the default body
# assignment so SlimeVR assigns trackers automatically).
JOINT_TO_POSITION = {
    0: 6,    # Pelvis     -> HIP
    3: 5,    # Spine1     -> WAIST
    6: 4,    # Spine2     -> CHEST
    9: 3,    # Spine3     -> UPPER_CHEST
    1: 7, 2: 8,      # L/R_Hip   -> L/R upper leg
    4: 9, 5: 10,     # L/R_Knee  -> L/R lower leg
    7: 11, 8: 12,    # L/R_Ankle -> L/R foot
    13: 19, 14: 20,  # L/R_Collar   -> L/R shoulder
    16: 15, 17: 16,  # L/R_Shoulder -> L/R upper arm
    18: 13, 19: 14,  # L/R_Elbow    -> L/R lower arm
    20: 17, 21: 18,  # L/R_Wrist    -> L/R hand
}


# Joints that Rebocap interpolates rather than measures (no physical tracker).
VIRTUAL_JOINTS = {3}  # Spine1

# How Rebocap quaternions are mapped into the SlimeVR firmware frame (right-handed, Z up).
# All "blender*" modes ask the SDK for Blender coordinates (right-handed, Z up).
# Live test 2026-12-13: blender-raw had both twist (yaw) and leg swing (pitch) reversed,
# which points at Rebocap's global rotation being the inverse of what SlimeVR expects,
# so the default sends the conjugate. The -mx/-my variants are proper mirror-frame
# changes kept for A/B testing if roll turns out wrong.
_BL = rebocap_ws_sdk.CoordinateType.BlenderCoordinate
AXIS_MODES = {
    "blender": (_BL, lambda x, y, z, w: (-x, -y, -z, w)),
    "blender-raw": (_BL, lambda x, y, z, w: (x, y, z, w)),
    "blender-mx": (_BL, lambda x, y, z, w: (x, -y, -z, w)),
    "blender-my": (_BL, lambda x, y, z, w: (-x, y, -z, w)),
    # upstream ReboSlime mapping from Unity coordinates
    "legacy": (rebocap_ws_sdk.CoordinateType.UnityCoordinate, lambda x, y, z, w: (x, -z, -y, w)),
}


def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


class SlimeLink:
    """Minimal SlimeVR UDP client: one device with several IMU sensors."""

    def __init__(self, host, port, ids):
        self.addr = (host, port)
        self.ids = ids
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.5)
        self.counter = 0
        self.lock = threading.Lock()
        self.connected = threading.Event()
        self.last_rx = 0.0
        threading.Thread(target=self._rx_loop, daemon=True).start()

    def _send(self, header, payload=b""):
        with self.lock:
            pkt = struct.pack(">IQ", header, self.counter) + payload
            self.counter += 1
            try:
                self.sock.sendto(pkt, self.addr)
            except OSError:
                pass

    def handshake(self):
        # board, imu, mcu, imu info x3, protocol build (>= 9: sensors are announced by packet 15)
        p = struct.pack(">IIIIIII", 0, 0, 0, 0, 0, 0, 19)
        fw = FW_STRING.encode()
        p += struct.pack("B", len(fw)) + fw + MAC
        self._send(3, p)

    def add_sensors(self):
        for sid in self.ids:
            for _ in range(3):  # UDP: resend to be safe
                # id, status 1=OK, imu type, sensor config, rest-calibrated, position, data type
                self._send(15, struct.pack(">BBBHBBB", sid, 1, 0, 0, 1,
                                           JOINT_TO_POSITION.get(sid, 0), 0))

    def rotation(self, sid, qx, qy, qz, qw):
        self._send(17, struct.pack(">BBffffB", sid, 1, qx, qy, qz, qw, 0))

    def _rx_loop(self):
        while True:
            try:
                data, _ = self.sock.recvfrom(256)
            except (socket.timeout, OSError):
                continue
            self.last_rx = time.monotonic()
            if data[:1] == b"\x03" and b"Hey OVR" in data:
                if not self.connected.is_set():
                    log("SlimeVR Server が応答しました")
                    self.connected.set()
                    self.add_sensors()
                continue
            if len(data) < 4:
                continue
            ptype = struct.unpack(">I", data[:4])[0]
            if ptype == 10:  # ping: echo back the ping id
                with self.lock:
                    try:
                        self.sock.sendto(data, self.addr)
                    except OSError:
                        pass
            elif ptype == 1:  # heartbeat
                self._send(0)

    def ensure_connected(self):
        """Handshake until SlimeVR answers; re-handshake if it goes silent."""
        if self.connected.is_set() and time.monotonic() - self.last_rx > 5:
            log("SlimeVR Server からの応答が途切れました。再接続します")
            self.connected.clear()
        if not self.connected.is_set():
            self.handshake()


def main():
    ap = argparse.ArgumentParser(description="Rebocap -> SlimeVR bridge")
    ap.add_argument("-n", "--points", default="8", choices=sorted(CONFIG["imus"], key=int),
                    help="Rebocap の装着点数（既定: 8）")
    ap.add_argument("--axis", choices=sorted(AXIS_MODES), default="blender-raw",
                    help="座標変換（既定: blender-raw。legacy は上流 ReboSlime と同じ変換）")
    ap.add_argument("--no-virtual", action="store_true",
                    help="Rebocap が補間しただけの関節（Spine1=腰の中間点）を送らない")
    ap.add_argument("--rebocap-host", default="127.0.0.1")
    ap.add_argument("--rebocap-port", type=int, default=7690)
    ap.add_argument("--slime-host", default=CONFIG["slime_ip"])
    ap.add_argument("--slime-port", type=int, default=CONFIG["slime_port"])
    args = ap.parse_args()

    ids = [i for i in CONFIG["imus"][args.points] if not (args.no_virtual and i in VIRTUAL_JOINTS)]
    coord_type, convert = AXIS_MODES[args.axis]
    names = [rebocap_ws_sdk.REBOCAP_JOINT_NAMES[i] for i in ids]
    log(f"ReboSlime v{VERSION} (Linux)  {args.points} 点モード / 座標 {args.axis}: "
        + ", ".join(f"{i}={n}" for i, n in zip(ids, names)))

    slime = SlimeLink(args.slime_host, args.slime_port, ids)
    state = {"closed": threading.Event(), "frames": 0}

    def on_pose(sdk, trans, pose24, static_index, ts):
        state["frames"] += 1
        if not slime.connected.is_set():
            return
        for i in ids:
            slime.rotation(i, *convert(*pose24[i]))

    def on_close(sdk):
        state["closed"].set()

    sdk = None
    last_report = time.monotonic()
    warned_no_pose = False
    try:
        rebocap_warned = False
        while True:
            slime.ensure_connected()
            if sdk is None:
                sdk = rebocap_ws_sdk.RebocapWsSdk(coord_type, use_global_rotation=True)
                sdk.set_pose_msg_callback(on_pose)
                sdk.set_exception_close_callback(on_close)
                state["closed"].clear()
                ret = sdk.open(args.rebocap_port, host=args.rebocap_host, name="reborn_app", uid=0)  # Rebocap rejects other client names (auth error 3)
                if ret != 0:
                    msg = {1: "接続状態エラー", 2: "接続失敗（Rebocap は起動している？）", 3: "認証失敗"}.get(ret, ret)
                    if not rebocap_warned:
                        log(f"Rebocap に接続できません: {msg}。待機して再試行します")
                        rebocap_warned = True
                    sdk.close()
                    sdk = None
                    time.sleep(3)
                    continue
                log(f"Rebocap に接続しました（{args.rebocap_host}:{args.rebocap_port}）")
                rebocap_warned = False
                last_report = time.monotonic()
                warned_no_pose = False

            if state["closed"].is_set():
                log("Rebocap との接続が切れました。再接続します")
                sdk.close()
                sdk = None
                time.sleep(1)
                continue

            now = time.monotonic()
            if now - last_report >= 10:
                if state["frames"] == 0 and not warned_no_pose:
                    log("Rebocap から姿勢データが来ていません。Rebocap でキャリブレーションしてください")
                    warned_no_pose = True
                elif state["frames"]:
                    log(f"受信 {state['frames'] / (now - last_report):.0f} fps"
                        + ("" if slime.connected.is_set() else "（SlimeVR 未接続のため転送待ち）"))
                    warned_no_pose = False
                state["frames"] = 0
                last_report = now
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if sdk is not None:
            sdk.close()


if __name__ == "__main__":
    main()

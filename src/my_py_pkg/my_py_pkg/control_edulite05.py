#!/usr/bin/env python3
"""Điều khiển động cơ RobStride EDULITE 05 (Motor ID mặc định: 6) trực tiếp qua MCS CANable2 (slcan, 1 Mbps)."""

import argparse
import glob
import os
import select
import struct
import sys
import termios
import time

MASTER_ID = 0xFD

# Communication Types (RobStride Private Protocol)
COMM_GET_ID = 0x00
COMM_FEEDBACK = 0x02
COMM_ENABLE = 0x03
COMM_STOP = 0x04
COMM_READ_PARAM = 0x11
COMM_WRITE_PARAM = 0x12

# Parameter Indices
IDX_RUN_MODE = 0x7005
IDX_SPD_REF = 0x700A
IDX_LOC_REF = 0x7016
IDX_LIMIT_SPD = 0x7017
IDX_LIMIT_CUR = 0x7018
IDX_MECHPOS = 0x7019
IDX_VBUS = 0x701C


def find_canable_port() -> str:
    by_id = glob.glob("/dev/serial/by-id/*CANable2*")
    if by_id:
        return os.path.realpath(by_id[0])
    acms = sorted(glob.glob("/dev/ttyACM*"))
    if acms:
        return os.path.realpath(acms[0])
    raise FileNotFoundError("Không tìm thấy cổng CANable2 (/dev/ttyACM*).")


class RobStrideSLCAN:
    def __init__(self, port: str, motor_id: int = 6):
        self.port = port
        self.motor_id = motor_id
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        attrs = termios.tcgetattr(self.fd)
        attrs[0] = attrs[1] = attrs[3] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        termios.tcflush(self.fd, termios.TCIOFLUSH)

        # Mở CANable2 ở 1 Mbps (S8)
        os.write(self.fd, b"C\r")
        time.sleep(0.04)
        os.write(self.fd, b"S8\r")
        time.sleep(0.04)
        os.write(self.fd, b"O\r")
        time.sleep(0.04)
        termios.tcflush(self.fd, termios.TCIFLUSH)

    def close(self) -> None:
        try:
            os.write(self.fd, b"C\r")
        except OSError:
            pass
        os.close(self.fd)

    def send_ext(self, comm_type: int, data: bytes, data2: int = MASTER_ID) -> None:
        ext_id = (comm_type << 24) | (data2 << 8) | self.motor_id
        cmd = f"T{ext_id:08X}{len(data):1X}{data.hex().upper()}\r".encode("ascii")
        os.write(self.fd, cmd)

    def recv_frames(
        self,
        wait_s: float = 0.08,
        stop_on_first: bool = False,
        expected_comm: int | None = None,
    ) -> list[tuple[int, bytes]]:
        frames: list[tuple[int, bytes]] = []
        buf = b""
        deadline = time.monotonic() + wait_s
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            if not select.select([self.fd], [], [], rem)[0]:
                break
            try:
                chunk = os.read(self.fd, 4096)
            except BlockingIOError:
                continue
            if not chunk:
                break
            buf += chunk
            while b"\r" in buf:
                line, buf = buf.split(b"\r", 1)
                line = line.strip(b"\x07\n ")
                if not line:
                    continue
                try:
                    text = line.decode("ascii")
                except UnicodeDecodeError:
                    continue
                if text.startswith("T") and len(text) >= 10:
                    can_id = int(text[1:9], 16)
                    dlc = int(text[9], 16)
                    data = bytes.fromhex(text[10 : 10 + dlc * 2])
                    frames.append((can_id, data))
                    if stop_on_first:
                        if expected_comm is None or ((can_id >> 24) & 0x1F) == expected_comm:
                            return frames
        return frames

    def write_param_u8(self, index: int, value: int) -> None:
        # Byte 0-1: index, Byte 2-3: 0x0000, Byte 4: uint8 value, Byte 5-7: 0
        data = struct.pack("<HHB3x", index, 0, value)
        self.send_ext(COMM_WRITE_PARAM, data)
        self.recv_frames(0.03, stop_on_first=True)

    def write_param_f32(self, index: int, value: float) -> None:
        data = struct.pack("<HHf", index, 0, value)
        self.send_ext(COMM_WRITE_PARAM, data)
        self.recv_frames(0.03, stop_on_first=True)

    def read_param_f32(self, index: int) -> float | None:
        termios.tcflush(self.fd, termios.TCIFLUSH)
        data = struct.pack("<H6x", index)
        self.send_ext(COMM_READ_PARAM, data)
        for can_id, payload in self.recv_frames(0.1, stop_on_first=True, expected_comm=COMM_READ_PARAM):
            if ((can_id >> 24) & 0x1F) == COMM_READ_PARAM and len(payload) == 8:
                rx_idx = struct.unpack("<H", payload[0:2])[0]
                if rx_idx == index:
                    return struct.unpack("<f", payload[4:8])[0]
        return None

    def read_param_u8(self, index: int) -> int | None:
        termios.tcflush(self.fd, termios.TCIFLUSH)
        data = struct.pack("<H6x", index)
        self.send_ext(COMM_READ_PARAM, data)
        for can_id, payload in self.recv_frames(0.1, stop_on_first=True, expected_comm=COMM_READ_PARAM):
            if ((can_id >> 24) & 0x1F) == COMM_READ_PARAM and len(payload) == 8:
                rx_idx = struct.unpack("<H", payload[0:2])[0]
                if rx_idx == index:
                    return payload[4]
        return None

    def enable(self) -> list[tuple[int, bytes]]:
        self.send_ext(COMM_ENABLE, bytes(8))
        return self.recv_frames(0.05, stop_on_first=True)

    def stop(self, clear_fault: bool = False) -> list[tuple[int, bytes]]:
        data = bytes([1 if clear_fault else 0] + [0] * 7)
        self.send_ext(COMM_STOP, data)
        return self.recv_frames(0.05, stop_on_first=True)

    def print_status(self) -> None:
        vbus = self.read_param_f32(IDX_VBUS)
        pos = self.read_param_f32(IDX_MECHPOS)
        mode = self.read_param_u8(IDX_RUN_MODE)
        fb = self.stop(clear_fault=False)
        temp_str = "N/A"
        fault_str = "N/A"
        for can_id, payload in fb:
            if ((can_id >> 24) & 0x1F) == COMM_FEEDBACK and len(payload) == 8:
                temp_raw = struct.unpack(">H", payload[6:8])[0]
                temp_str = f"{temp_raw / 10.0:.1f} °C"
                fault_bits = (can_id >> 16) & 0x3F
                fault_str = "OK (0)" if fault_bits == 0 else f"LỖI (0x{fault_bits:02X})"
        print(f"=== Trạng thái RobStride EDULITE 05 (ID={self.motor_id}) ===")
        print(f"  Điện áp VBUS : {vbus:.2f} V" if vbus is not None else "  Điện áp VBUS : N/A")
        print(f"  Góc hiện tại : {pos:.3f} rad" if pos is not None else "  Góc hiện tại : N/A")
        print(f"  Nhiệt độ     : {temp_str}")
        print(f"  Chế độ (mode): {mode}")
        print(f"  Trạng thái   : {fault_str}")

    def run_speed(self, speed_rad_s: float, duration_s: float, limit_cur: float = 2.0) -> None:
        print(f"Đặt chế độ tốc độ (Speed Mode): {speed_rad_s:.2f} rad/s trong {duration_s:.1f}s (giới hạn dòng {limit_cur:.1f}A)...")
        try:
            self.stop(clear_fault=True)
            time.sleep(0.05)
            self.write_param_u8(IDX_RUN_MODE, 2)  # 2 = Velocity/Speed Mode
            self.write_param_f32(IDX_LIMIT_CUR, limit_cur)
            self.write_param_f32(IDX_SPD_REF, 0.0)
            self.enable()
            time.sleep(0.05)
            self.write_param_f32(IDX_SPD_REF, speed_rad_s)

            end_time = time.monotonic() + duration_s
            while time.monotonic() < end_time:
                pos = self.read_param_f32(IDX_MECHPOS)
                vbus = self.read_param_f32(IDX_VBUS)
                if pos is not None and vbus is not None:
                    print(f"  [Đang quay] góc={pos:.3f} rad | VBUS={vbus:.2f} V")
                time.sleep(0.25)
        finally:
            print("Đang dừng động cơ an toàn...")
            self.write_param_f32(IDX_SPD_REF, 0.0)
            time.sleep(0.05)
            self.stop(clear_fault=False)
            print("Đã dừng động cơ.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Điều khiển RobStride EDULITE 05 qua CANable2")
    parser.add_argument("--id", type=int, default=6, help="Motor ID (mặc định: 6)")
    parser.add_argument("--status", action="store_true", help="Đọc trạng thái động cơ")
    parser.add_argument("--speed", type=float, default=None, help="Quay ở tốc độ mục tiêu (rad/s)")
    parser.add_argument("--duration", type=float, default=3.0, help="Thời gian quay (giây, mặc định: 3.0)")
    parser.add_argument("--limit-cur", type=float, default=2.0, help="Giới hạn dòng tối đa (A, mặc định: 2.0)")
    parser.add_argument("--stop", action="store_true", help="Dừng / nhả động cơ ngay")
    args = parser.parse_args()

    try:
        port = find_canable_port()
        motor = RobStrideSLCAN(port, motor_id=args.id)
    except Exception as exc:
        print(f"[LỖI] {exc}", file=sys.stderr)
        return 1

    try:
        if args.stop:
            motor.stop(clear_fault=True)
            print(f"Đã gửi lệnh DỪNG tới Motor ID={args.id}.")
        elif args.speed is not None:
            motor.run_speed(args.speed, args.duration, args.limit_cur)
        else:
            motor.print_status()
    except KeyboardInterrupt:
        motor.stop(clear_fault=False)
        print("\nĐã dừng khẩn cấp bằng Ctrl+C.")
    finally:
        motor.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
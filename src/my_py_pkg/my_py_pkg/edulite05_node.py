
#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32

# Lưu ý: copy file control_edulite05.py vào chung thư mục my_py_pkg/my_py_pkg/
from my_py_pkg.control_edulite05 import (
    IDX_LIMIT_CUR,
    IDX_MECHPOS,
    IDX_RUN_MODE,
    IDX_SPD_REF,
    RobStrideSLCAN,
    find_canable_port,
)

IDX_LOC_REF = 0x7016
IDX_LIMIT_SPD = 0x7017


class Edulite05Node(Node):
    def __init__(self):
        super().__init__("edulite05_driver")

        # Khai báo parameter để đổi ID/giới hạn dòng từ launch file mà không cần sửa code
        self.declare_parameter("motor_id", 6)
        self.declare_parameter("limit_cur", 2.0)
        self.declare_parameter("limit_spd", 4.0)

        motor_id = self.get_parameter("motor_id").value
        self.limit_cur_ = float(self.get_parameter("limit_cur").value)
        self.limit_spd_ = float(self.get_parameter("limit_spd").value)

        # 1. Kết nối phần cứng
        port = find_canable_port()
        self.motor_ = RobStrideSLCAN(port, motor_id=motor_id)
        self.motor_.stop(clear_fault=True)
        self.current_mode_ = None  # Theo dõi mode hiện tại (1: Position, 2: Speed)

        # 2. Subscriber nhận lệnh tốc độ (rad/s) và vị trí (rad)
        self.vel_sub_ = self.create_subscription(
            Float32, "motor/cmd_vel", self.cmd_vel_callback, 10
        )
        self.pos_sub_ = self.create_subscription(
            Float32, "motor/cmd_pos", self.cmd_pos_callback, 10
        )

        # 3. Publisher phát góc hiện tại ở tần số 20 Hz (0.05s)
        self.pos_pub_ = self.create_publisher(Float32, "motor/position", 10)
        self.timer_ = self.create_timer(0.05, self.publish_state)

        self.get_logger().info(f"Edulite05 (ID={motor_id}) connected on {port}")

    def switch_mode(self, mode: int):
        if self.current_mode_ == mode:
            return
        self.motor_.stop(clear_fault=False)
        self.motor_.write_param_u8(IDX_RUN_MODE, mode)
        self.motor_.write_param_f32(IDX_LIMIT_CUR, self.limit_cur_)
        if mode == 1:  # Position Mode
            self.motor_.write_param_f32(IDX_LIMIT_SPD, self.limit_spd_)
        self.motor_.enable()
        self.current_mode_ = mode
        self.get_logger().info(f"Switched to mode {mode}")

    def cmd_vel_callback(self, msg: Float32):
        self.switch_mode(2)
        self.motor_.write_param_f32(IDX_SPD_REF, float(msg.data))

    def cmd_pos_callback(self, msg: Float32):
        self.switch_mode(1)
        self.motor_.write_param_f32(IDX_LOC_REF, float(msg.data))

    def publish_state(self):
        pos = self.motor_.read_param_f32(IDX_MECHPOS)
        if pos is not None:
            msg = Float32()
            msg.data = float(pos)
            self.pos_pub_.publish(msg)

    def shutdown_motor(self):
        self.get_logger().info("Stopping motor safely...")
        try:
            self.motor_.write_param_f32(IDX_SPD_REF, 0.0)
            self.motor_.stop(clear_fault=False)
            self.motor_.close()
        except Exception as exc:
            self.get_logger().error(f"Error while closing motor: {exc}")


def main(args=None):
    rclpy.init(args=args)
    node = Edulite05Node()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown_motor()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
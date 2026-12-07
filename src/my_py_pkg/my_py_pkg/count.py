#! /usr/bin/env python3
import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32


class Count(Node):
    def __init__(self):
        super().__init__("cuont")
        self.sub_ = self.create_subscription(
               Int32, "/number", self.callback_count, 10)
        self.counter_=0
    def callback_count(self, msg:Int32):
        self.counter_+=msg.data
        self.get_logger().info(f"Received: {msg.data} Total:{self.counter_}")

def main(args=None):
    rclpy.init(args=args)
    node = Count()
    rclpy.spin(node)
    rclpy.shutdown()
if __name__=="__main__":
    main()












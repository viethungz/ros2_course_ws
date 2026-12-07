#! /usr/bin/env python3
import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32


class Number(Node):
    def __init__(self):
        super().__init__("number")
        self.number_ = 0
        self.pub_ = self.create_publisher(Int32, "/number", 10)
        self.timer_ = self.create_timer(1, self.publish_news)
        self.get_logger().info("Number publisher has been started.")
    def publish_news(self):
        if self.number_==100:
            self.timer_.cancel()
            return

        self.number_ += 1
        msg=Int32()
        msg.data=self.number_
        self.pub_.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = Number()
    rclpy.spin(node)
    rclpy.shutdown()
if __name__=="__main__":
    main()












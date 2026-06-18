import rclpy # type: ignore
from rclpy.node import Node # type: ignore
from geometry_msgs.msg import PoseStamped # type: ignore
from sensor_msgs.msg import Image # type: ignore
from cv_bridge import CvBridge # type: ignore
import tf2_geometry_msgs # type: ignore
from nav2_msgs.action import NavigateToPose # type: ignore
from rclpy.action import ActionClient # type: ignore
from action_msgs.msg import GoalStatus # type: ignore
from tf2_ros import Buffer, TransformListener # type: ignore
from visualization_msgs.msg import Marker # type: ignore

import asyncio
import math
import cv2

class Navigator(Node):
    def __init__(self):
        super().__init__("vlm_navigator")

        # Initialization
        self.bridge = CvBridge()

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        # Publishers and subscribers
        self.rgb_sub_ = self.create_subscription(Image, "rgb", self.rgb_cb, 10)
        self.depth_sub_ = self.create_subscription(Image, "depth", self.depth_cb, 10)
        self.nav_client = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.marker_pub = self.create_publisher(Marker, "goal_debug_marker", 10)
        self.image_pub = self.create_publisher(Image, 'targets', 10)

        # Local state
        self.latest_rgb = None
        self.latest_depth = None
        self.current_goal_handle = None 

    def rgb_cb(self, img):
        self.latest_rgb = self.bridge.imgmsg_to_cv2(img, "rgb8")

    def depth_cb(self, img):
        self.latest_depth = self.bridge.imgmsg_to_cv2(img, "32FC1")

    def publish_debug_marker(self, goal_stamped):
        marker = Marker()
        marker.header = goal_stamped.header
        marker.ns = "vlm_goals"
        marker.id = 0
        marker.type = Marker.SPHERE
        marker.action = Marker.ADD
        
        marker.pose = goal_stamped.pose
        
        marker.scale.x = 0.2  # 20cm sphere
        marker.scale.y = 0.2
        marker.scale.z = 0.2
        
        marker.color.a = 1.0  # Opacity
        marker.color.r = 1.0  # Red
        marker.color.g = 0.0
        marker.color.b = 0.0

        self.marker_pub.publish(marker)

    def publish_debug_image(self, rgb_frame, bboxes, target_name):
        """Draws the bbox and publishes to ROS2 topic"""
        debug_img = rgb_frame.copy()

        for i, bbox in enumerate(bboxes):
            # Scale factors (matching your 1280x720 logic)
            xmin, ymin, xmax, ymax = bbox
            p1 = (int(xmin * 1.28), int(ymin * 0.72))
            p2 = (int(xmax * 1.28), int(ymax * 0.72))

            # Draw on the frame (Green box, thickness 2)
            debug_img = cv2.rectangle(debug_img, p1, p2, (0, 255, 0), 2)

            if len(bboxes) == 1:
                cv2.putText(debug_img, f"{target_name}", (p1[0] + 5, p1[1] + 15), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            else:
                cv2.putText(debug_img, f"{i + 1}", (p1[0] + 5, p1[1] + 15), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        # Convert to ROS Image Message
        msg = self.bridge.cv2_to_imgmsg(debug_img, encoding="rgb8")
        self.image_pub.publish(msg)
    
    def calculate_target_goal(self, depth, angle_rad):
        # 1. Create a pose in the robot's local frame (bumblebee_left_optical)
        local_goal = PoseStamped()
        local_goal.header.frame_id = "bumblebee_left_optical"
        local_goal.header.stamp = self.get_clock().now().to_msg()
        
        # Convert polar to Cartesian (bumblebee_left_optical)
        local_goal.pose.position.z = float(depth)
        local_goal.pose.position.x = float(depth * math.tan(-angle_rad)) 
        local_goal.pose.position.y = 0.0 # Object is at lens height

        local_goal.pose.orientation.w = 1.0
        
        # 2. Transform to Global Map Frame
        try:
            # Get the latest transform from map to bumblebee_left_optical
            transform = self.tf_buffer.lookup_transform(
                "map", "bumblebee_left_optical", rclpy.time.Time())
            
            # Transform the local goal to a global goal
            global_goal = PoseStamped()
            global_goal.header.frame_id = "map"
            global_goal.header.stamp = local_goal.header.stamp
            global_goal.pose = tf2_geometry_msgs.do_transform_pose(local_goal.pose, transform)

            global_goal.pose.orientation.x = 0.0
            global_goal.pose.orientation.y = 0.0
            global_goal.pose.orientation.z = 0.0
            global_goal.pose.orientation.w = 1.0
            
            self.publish_debug_marker(global_goal)
            return global_goal
            
        except Exception as e:
            print(f"TF Transform failed: {e}")
            return None
        
    def calculate_movement_goal(self, direction, move_amt):
        local_goal = PoseStamped()
        local_goal.header.frame_id = "base_link"
        local_goal.header.stamp = self.get_clock().now().to_msg()
        
        local_goal.pose.position.x = 0.0
        local_goal.pose.position.y = 0.0
        local_goal.pose.position.z = 0.0

        local_goal.pose.orientation.x = 0.0
        local_goal.pose.orientation.y = 0.0
        local_goal.pose.orientation.z = 0.0
        local_goal.pose.orientation.w = 1.0

        if direction == "forward":
            local_goal.pose.position.x = move_amt
        elif direction == "backward":
            local_goal.pose.position.x = -move_amt
        elif direction == "left":
            local_goal.pose.position.y = move_amt
        elif direction == "right":
            local_goal.pose.position.y = -move_amt
        elif direction == "clockwise":
            local_goal.pose.orientation.z = -math.radians(move_amt)
        elif direction == "anticlockwise":
            local_goal.pose.orientation.z = math.radians(move_amt)
        
        try:
            transform = self.tf_buffer.lookup_transform(
                "map", "base_link", rclpy.time.Time())
            
            # Transform the local goal to a global goal
            global_goal = PoseStamped()
            global_goal.header.frame_id = "map"
            global_goal.header.stamp = local_goal.header.stamp
            global_goal.pose = tf2_geometry_msgs.do_transform_pose(local_goal.pose, transform)
            
            self.publish_debug_marker(global_goal)
            return global_goal
            
        except Exception as e:
            print(f"TF Transform failed: {e}")
            return None
    
    def _wrap_ros_future(self, ros_future):
        """Helper to make ROS futures awaitable in asyncio."""
        loop = asyncio.get_event_loop()
        asyncio_future = loop.create_future()
        
        def ros_callback(fut):
            if not asyncio_future.done():
                loop.call_soon_threadsafe(asyncio_future.set_result, fut.result())
            
        ros_future.add_done_callback(ros_callback)
        return asyncio_future
    
    async def execute_nav_goal(self, pose):
        """Sends goal and WAITS for completion."""
        goal_msg = NavigateToPose.Goal()
        goal_msg.pose.header.frame_id = "map"
        goal_msg.pose.header.stamp = self.get_clock().now().to_msg()
        goal_msg.pose.pose = pose

        print("Waiting for Nav2 Server...")
        self.nav_client.wait_for_server()
        
        print("Sending Goal...")
        send_goal_future = self.nav_client.send_goal_async(goal_msg)

        try:
            goal_handle = await self._wrap_ros_future(send_goal_future)
            self.current_goal_handle = goal_handle

            if not goal_handle.accepted:
                print("Goal rejected by Nav2.")
                return

            print("Goal accepted. Moving to target...")
            result_future = goal_handle.get_result_async()
            result = await self._wrap_ros_future(result_future)

            if result.status == GoalStatus.STATUS_SUCCEEDED:
                print("Target reached successfully!")
            else:
                print(f"Navigation failed with status: {result.status}")
        
        except asyncio.CancelledError:
            print("[CANCEL] Navigation task cancelled natively. Stopping robot...")
            if self.current_goal_handle is not None:
                await self._wrap_ros_future(self.current_goal_handle.cancel_goal_async())
                print("[CANCEL] Nav2 goal cancellation requested successfully.")
            raise
        
        finally:
            self.current_goal_handle = None

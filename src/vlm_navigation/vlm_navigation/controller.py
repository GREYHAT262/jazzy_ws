import os
import sys
import select
import signal
import subprocess
import threading
import readline
import asyncio
import rclpy # type: ignore
import cv2

from vlm_navigation.vlm import VisionLanguageModel
from vlm_navigation.audio_transcriber import AudioTranscriber
from vlm_navigation.navigator import Navigator
from vlm_navigation.utils import extract_bboxes, get_center, get_distance, get_angle

class Controller:
    def __init__(self):
        self.process = None
        self.nav = None
        self.vlm = VisionLanguageModel()
        self.audio = AudioTranscriber()

        self.is_processing = False
        self.current_task = None

        # Enable cancellation after command given
        self.can_check_cancel = asyncio.Event()
        self.can_check_cancel.set()

    def start_processes(self):
        """Starts the launch file components as subprocesses."""
        print("Starting SLAM and Navigation stack...")
        launch_cmd = ["ros2", "launch", "vlm_navigation", "nav.py"]
        
        self.process = subprocess.Popen(
            launch_cmd, 
            stdout=subprocess.DEVNULL, 
            stderr=subprocess.DEVNULL,
            start_new_session=True 
        )

    def stop_processes(self):
        if self.process:
            print("Tearing down system process pipelines safely...")
            os.killpg(os.getpgid(self.process.pid), signal.SIGINT)
            try:
                self.process.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                os.killpg(os.getpgid(self.process.pid), signal.SIGKILL)

    async def get_command_type(self, cmd):
        prompt = f"The command is {cmd}. Return 'direction' exactly if the command involves moving a certain amount in a certain direction. Return 'search' exactly if the command involves finding a particular target."

        try:
            cmd_type = await self.vlm.prompt_vlm(prompt)
            return cmd_type
        except asyncio.TimeoutError:
            print("\nVLM took too long to respond. Assuming command type cannot be determined.")
            return
        except Exception as e:
            print(f"Failed to identify command type: {e}")
            return
        
    async def move(self, cmd):
        prompt = f"The command is {cmd}. Return a string of format 'DIRECTION, AMOUNT' exactly, where DIRECTION can only be forward, backward, left, right, clockwise or anticlockwise, and AMOUNT is the amount to move in meters (for forward, backward, left and right) or the amount to turn in degrees (for clockwise and anticlockwise). Turning or rotating left is anticlockwise. Turning or rotating right is clockwise. For example, 'rotate right 20 degrees' translates to 'clockwise, 20'."

        try:
            self.is_processing = True
            movement = await self.vlm.prompt_vlm(prompt)
            movement = movement.split(',')
            direction = movement[0].lower().strip()
            amount = movement[1].lower().strip()
            goal = self.nav.calculate_movement_goal(direction, float(amount))

            if goal:
                print(f"The goal is at x: {goal.pose.position.x}, y: {goal.pose.position.y}, angle: {goal.pose.orientation.z}")
                await self.nav.execute_nav_goal(goal.pose)
        except asyncio.TimeoutError:
            print("\nVLM took too long to respond. Assuming movement cannot be determined.")
            return
        except Exception as e:
            print(f"Failed to determine movement: {e}")
            return
        finally:
            self.is_processing = False
            self.current_task = None

    async def get_image_description(self, image):
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        prompt = "What is in this image? Return name with colour of the object only."

        try:
            target_name = await self.vlm.prompt_vlm(prompt, rgb)
            self.is_processing = True
            return target_name
        except asyncio.TimeoutError:
            print("\nVLM took too long to respond. Assuming object cannot be identified.")
            self.is_processing = False
            return
        except Exception as e:
            print(f"Failed to identify object in image: {e}")
            self.is_processing = False
            return
        
    @staticmethod
    async def get_choice(target_name, length):
        question = f"Which {target_name} do you want to navigate to? Choose 1 to {length}. Or 'none' to skip. "
        reminder = f"Only integers in the range 1 - {length} are accepted"
        
        choice = await asyncio.get_event_loop().run_in_executor(None, input, question)

        if choice.lower() == 'none':
            return

        while not choice.isdigit() or int(choice) < 1 or int(choice) > length:
            print(reminder)
            choice = await asyncio.get_event_loop().run_in_executor(None, input, question)

        choice_num = int(choice)
        return choice_num

    async def navigate_to_target(self, target_name=None, target_image=None):
        try:
            if self.nav.latest_rgb is None or self.nav.latest_depth is None:
                print("Waiting for images...")
                return

            self.is_processing = True
            rgb_frame = self.nav.latest_rgb.copy()
            depth_frame = self.nav.latest_depth.copy()

            if target_image:
                if not os.path.exists(target_image):
                    print(f"File not found: {target_image}")
                    return
                
                img = cv2.imread(target_image)
                if img is None:
                    print(f"Error: Could not decode image at {target_image}. Is it a valid image file?")
                    return
                
                target_name = await self.get_image_description(img)

            try:
                if not target_name:
                    return
                
                print(f"Searching for: {target_name}...")
                prompt = f"Detect all {target_name} in the image. Return the bounding box for each as 'xmin, ymin, xmax, ymax'. List them one per line. If there is no such object, return 'Not Found' exactly."
                response = await self.vlm.prompt_vlm(prompt, rgb_frame)

                if 'Not Found' in response:
                    print("Target cannot be found")
                    return
                
                bboxes = extract_bboxes(response)
                self.nav.publish_debug_image(rgb_frame, bboxes, target_name)

                if len(bboxes) > 1:
                    # Disable cancellation to input choice
                    self.can_check_cancel.clear()
                    choice_num = await self.get_choice(target_name, len(bboxes))
                    self.can_check_cancel.set()

                    if choice_num is None:
                        print("Skipping target navigation by user request.")
                        return
                    
                    self.nav.publish_debug_image(rgb_frame, [bboxes[choice_num - 1]], target_name)
                else:
                    choice_num = 1
                
                cx, cy = get_center(bboxes[choice_num - 1])
                dist = get_distance(depth_frame, cx, cy) - 0.8
                angle = get_angle(cx)
                
                goal = self.nav.calculate_target_goal(dist, angle)
                if goal:
                    print(f"The goal is at x: {goal.pose.position.x}, y: {goal.pose.position.y}, angle: {goal.pose.orientation.z}")
                    await self.nav.execute_nav_goal(goal.pose)

            except asyncio.TimeoutError:
                print("\nVLM took too long to respond. Assuming target not found.")
            except Exception as e:
                print(f"Failed to find or reach target: {e}")
        
        except asyncio.CancelledError:
            print(f"[CANCEL] Process cancelled while seeking or navigating to target.")
        finally:
            self.is_processing = False
            self.current_task = None

    async def cancel_request(self):
        if self.current_task and not self.current_task.done():
            print("Initiating Cancellation Request...")
            self.current_task.cancel() 
            
            try:
                await self.current_task
            except asyncio.CancelledError:
                pass
            print("Action successfully cancelled. Robot returned to standby.")
    
    async def execute_command(self, cmd):
        cmd_type = await self.get_command_type(cmd)
        if not cmd_type:
            print("Command type not found.")
            return
        cmd_type = cmd_type.lower().strip()
                        
        if cmd_type == 'direction':
            self.current_task = asyncio.create_task(self.move(cmd))
            await asyncio.sleep(0.05)
        elif cmd_type == 'search':
            self.current_task = asyncio.create_task(self.navigate_to_target(target_name=cmd))
            await asyncio.sleep(0.05)
        else:
            print("Invalid command")

    async def input_loop(self):
        """Wait for input, process, then wait for input again."""
        loop = asyncio.get_event_loop()
        mode = None

        mode_question = "Choose 'text' (t), 'voice' (v), 'image' (i) or 'quit' (q): "
        text_question = "[TEXT] Enter instruction (or 'q' to exit and 's' to change input mode): "
        voice_question = "[VOICE] Press ENTER to start recording (or 'q' to exit and 's' to change input mode): "
        image_question = "[IMAGE] Enter image path (or 'q' to exit and 's' to change input mode): "

        busy_message_printed = False
        
        while rclpy.ok():
            if self.is_processing:
                await self.can_check_cancel.wait()

                if not self.is_processing:
                    busy_message_printed = False
                    continue

                if not busy_message_printed:
                    print("ROBOT BUSY | Type 'c' and press ENTER to cancel current process.")
                    busy_message_printed = True

                dr, _, _ = await loop.run_in_executor(None, select.select, [sys.stdin], [], [], 0.1)
                if dr:
                    interrupt = sys.stdin.readline().strip().lower()
                    if interrupt == 'c' and self.is_processing:
                        await self.cancel_request()
                        busy_message_printed = False
                
                await asyncio.sleep(0.1)
                continue

            if not self.is_processing:
                if mode is None:
                    user_input = await loop.run_in_executor(None, input, mode_question)
                    mode = user_input.strip().lower()

                if mode == "q":
                    break

                elif mode == "t":
                    cmd = await loop.run_in_executor(None, input, text_question)
                    cmd = cmd.strip().lower()

                    if cmd == 'q': 
                        break
                    if cmd == 's':
                        mode = None
                        continue

                    if cmd:
                        await self.execute_command(cmd)

                elif mode == "v":
                    start = await loop.run_in_executor(None, input, voice_question)
                    start = start.strip().lower()

                    if start == 'q': 
                        break
                    if start == 's':
                        mode = None
                        continue
                    
                    cmd = await loop.run_in_executor(None, self.audio.record_and_transcribe)
                    if cmd:
                        await self.execute_command(cmd)

                elif mode == "i":
                    path = await loop.run_in_executor(None, input, image_question)
                    path = path.strip().lower()

                    if path == 'q': 
                        break
                    if path == 's':
                        mode = None
                        continue

                    if path:
                        self.current_task = asyncio.create_task(self.navigate_to_target(target_image=path.strip()))
                        await asyncio.sleep(0.05)

                else:
                    print("Invalid mode. Please enter 't', 'v', 'i', or 'q'.")
                    mode = None
                    continue

def main(args=None):
    rclpy.init(args=args)
    controller = Controller()
    controller.start_processes()
    controller.nav = Navigator()

    executor = rclpy.executors.MultiThreadedExecutor()
    executor.add_node(controller.nav)

    spin_thread = threading.Thread(target=executor.spin, daemon=True)
    spin_thread.start()

    try:
        asyncio.run(controller.input_loop())
    except KeyboardInterrupt:
        print("\nShutdown requested...")
    finally:
        controller.stop_processes()
        controller.nav.destroy_node()
        rclpy.shutdown()

if __name__ == "__main__":
    main()
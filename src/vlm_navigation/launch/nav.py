import os
from ament_index_python.packages import get_package_share_directory # type: ignore
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription # type: ignore
from launch.launch_description_sources import PythonLaunchDescriptionSource # type: ignore
from launch_ros.actions import Node # type: ignore

def generate_launch_description():
    # -------------------------------------------------------------------------
    # 1. POINTCLOUD TO LASERSCAN NODE
    # -------------------------------------------------------------------------
    pcl_to_scan = Node(
        package='pointcloud_to_laserscan',
        executable='pointcloud_to_laserscan_node',
        name='pointcloud_to_laserscan',
        remappings=[
            ('cloud_in', '/pointcloud'), # The topic coming from Isaac/Sim
            ('scan', '/scan')           # The topic SLAM Toolbox listens to
        ],
        parameters=[{
            'target_frame': 'base_link',
            'transform_tolerance': 0.01,
            'min_height': -0.05,  # Ignore floor (base_link is 0.0635m above floor)
            'max_height': 2.0,  # Ignore ceiling
            'angle_min': -3.1415, # -180 degrees
            'angle_max': 3.1415,  # 180 degrees
            'angle_increment': 0.0087, # Mapped to roughly 0.5 degrees
            'scan_time': 0.3333,
            'range_min': 0.05,
            'range_max': 50.0,
            'use_sim_time': True,
        }],
        output='screen'
    )

    # -------------------------------------------------------------------------
    # 2. SLAM TOOLBOX CONFIGURATION
    # -------------------------------------------------------------------------
    # Locate the official slam_toolbox package and its launch file
    slam_toolbox_dir = get_package_share_directory('slam_toolbox')
    slam_launch_file = os.path.join(slam_toolbox_dir, 'launch', 'online_async_launch.py')

    slam_config = "/jazzy_ws/src/vlm_navigation/params/slam_toolbox_params.yaml"

    start_slam_toolbox = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(slam_launch_file),
        launch_arguments={
            'slam_params_file': slam_config
        }.items()
    )

    # -------------------------------------------------------------------------
    # 3. NAV2 CONFIGURATION
    # -------------------------------------------------------------------------
    # Locate Nav2 launch file
    nav2_dir = get_package_share_directory('nav2_bringup')
    nav2_launch_file = os.path.join(nav2_dir, 'launch', 'navigation_launch.py')

    nav2_config = "/jazzy_ws/src/vlm_navigation/params/nav2_params.yaml"

    start_nav2 = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(nav2_launch_file),
        launch_arguments={
            'use_sim_time': 'True',
            'params_file': nav2_config, 
            'autostart': 'True'
        }.items()
    )

    # -------------------------------------------------------------------------
    # 4. LAUNCH RVIZ2
    # -------------------------------------------------------------------------
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="screen",
        arguments=["-d", "/jazzy_ws/src/vlm_navigation/rviz/nav.rviz", "--ros-args", "-p", "use_sim_time:=true"]
    )

    # -------------------------------------------------------------------------
    # 5. RETURN LAUNCH DESCRIPTION
    # -------------------------------------------------------------------------
    return LaunchDescription([
        pcl_to_scan,
        start_slam_toolbox,
        start_nav2,
        rviz_node
    ])
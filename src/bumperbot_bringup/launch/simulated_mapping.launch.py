from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    bringup = FindPackageShare('bumperbot_bringup')
    slam_toolbox = FindPackageShare('slam_toolbox')

    simulation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution([
            bringup, 'launch', 'simulated_robot.launch.py',
        ])),
        launch_arguments={
            'world_name': LaunchConfiguration('world_name'),
            'headless': LaunchConfiguration('headless'),
            'use_gazebo_odometry': LaunchConfiguration('use_gazebo_odometry'),
        }.items(),
    )

    mapping = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution([
            slam_toolbox, 'launch', 'online_async_launch.py',
        ])),
        launch_arguments={'use_sim_time': 'true'}.items(),
    )

    rviz = Node(
        package='rviz2',
        executable='rviz2',
        condition=IfCondition(LaunchConfiguration('rviz')),
        arguments=['-d', PathJoinSubstitution([bringup, 'config', 'mapping.rviz'])],
        parameters=[{'use_sim_time': True}],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'world_name', default_value='small_warehouse',
            description='Tên world Gazebo, ví dụ small_warehouse hoặc small_house.',
        ),
        DeclareLaunchArgument(
            'headless', default_value='false',
            description='Đặt true để chỉ chạy server Gazebo và cảm biến.',
        ),
        DeclareLaunchArgument(
            'rviz', default_value='true',
            description='Mở RViz để xem bản đồ và dữ liệu LiDAR.',
        ),
        DeclareLaunchArgument(
            'use_gazebo_odometry', default_value='true',
            description='Lấy odometry từ tư thế Gazebo khi quét bản đồ.',
        ),
        simulation,
        mapping,
        rviz,
    ])

from pathlib import Path

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    config_dir = Path(get_package_share_directory('bumperbot_controller')) / 'config'
    use_sim_time = ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool)

    joy_node = Node(
        package='joy',
        executable='joy_node',
        name='joystick',
        parameters=[str(config_dir / 'joy_config.yaml'), {'use_sim_time': use_sim_time}],
    )

    joy_teleop = Node(
        package='joy_teleop',
        executable='joy_teleop',
        parameters=[str(config_dir / 'joy_teleop.yaml'), {'use_sim_time': use_sim_time}],
    )

    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        joy_node,
        joy_teleop,
    ])

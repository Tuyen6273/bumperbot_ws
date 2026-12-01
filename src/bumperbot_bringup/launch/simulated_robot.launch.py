import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import LaunchConfigurationNotEquals
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

def generate_launch_description():
    description_pkg_path = get_package_share_directory('bumperbot_description')
    controller_pkg_path = get_package_share_directory('bumperbot_controller')

    gazebo = IncludeLaunchDescription(
        os.path.join(description_pkg_path, 
                     'launch', 'gazebo.launch.py')
    )

    controller = IncludeLaunchDescription(
        os.path.join(controller_pkg_path, 
                     'launch', 'controller.launch.py'
        ),
        launch_arguments= {
            "use_simple_controller": "False",
            "use_sim_time": "True",
        }.items()
    )

    joystick = IncludeLaunchDescription(
        os.path.join(controller_pkg_path, 'launch', 'joystick_teleop.launch.py'),
        launch_arguments={'use_sim_time': 'true'}.items(),
    )

    detector = Node(
        package='bumperbot_bringup',
        executable='faster_rcnn_detector',
        condition=LaunchConfigurationNotEquals('checkpoint', ''),
        additional_env={'PYTHONNOUSERSITE': '1'},
        parameters=[{
            'checkpoint': ParameterValue(LaunchConfiguration('checkpoint'), value_type=str),
            'architecture': LaunchConfiguration('architecture'),
            'max_hz': ParameterValue(LaunchConfiguration('max_hz'), value_type=float),
            'use_sim_time': True,
        }],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'checkpoint', default_value='',
            description='Đường dẫn tới checkpoint để bật nhận diện.',
        ),
        DeclareLaunchArgument(
            'architecture', default_value='fasterrcnn_resnet50_fpn',
            description='Tên model torchvision đã train hoặc fast_rcnn cho RoI Pooling 5x5.',
        ),
        DeclareLaunchArgument(
            'max_hz', default_value='3.0',
            description='Số khung hình xử lý tối đa mỗi giây theo thời gian thực.',
        ),
        gazebo,
        controller,
        joystick,
        detector,
    ])

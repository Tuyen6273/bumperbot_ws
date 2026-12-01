from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    bringup = FindPackageShare('bumperbot_bringup')
    nav2_bringup = FindPackageShare('nav2_bringup')

    simulation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution([
            bringup, 'launch', 'simulated_robot.launch.py',
        ])),
        launch_arguments={
            'world_name': LaunchConfiguration('world_name'),
            'headless': LaunchConfiguration('headless'),
            'use_gazebo_odometry': LaunchConfiguration('use_gazebo_odometry'),
            'checkpoint': LaunchConfiguration('checkpoint'),
            'architecture': LaunchConfiguration('architecture'),
        }.items(),
    )

    # Nav2 phát /cmd_vel (Twist), trong khi bumperbot_controller nhận
    # /bumperbot_controller/cmd_vel (TwistStamped).
    twist_relay = Node(
        package='bumperbot_controller',
        executable='twist_relay.py',
        name='twist_relay',
        parameters=[{'use_sim_time': True}],
        remappings=[
            ('bumperbot_controller/cmd_vel_unstamped', '/cmd_vel'),
        ],
        output='screen',
    )

    # Đợi vài giây để Gazebo, /clock, /scan và TF ổn định rồi mới bật Nav2.
    nav2 = TimerAction(
        period=5.0,
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(PathJoinSubstitution([
                    nav2_bringup, 'launch', 'bringup_launch.py',
                ])),
                launch_arguments={
                    'use_sim_time': 'true',
                    'autostart': 'true',
                    'map': LaunchConfiguration('map'),
                    'params_file': LaunchConfiguration('params_file'),
                }.items(),
            ),
        ],
    )

    rviz = Node(
        package='rviz2',
        executable='rviz2',
        condition=IfCondition(LaunchConfiguration('rviz')),
        arguments=[
            '-d', PathJoinSubstitution([nav2_bringup, 'rviz', 'nav2_default_view.rviz']),
        ],
        parameters=[{'use_sim_time': True}],
        output='screen',
    )

    object_counter = Node(
        package='bumperbot_bringup',
        executable='yolo_world_counter.py',
        name='yolo_world_counter',
        condition=IfCondition(LaunchConfiguration('enable_counter')),
        parameters=[{
            'use_sim_time': True,
            'model': LaunchConfiguration('yolo_model'),
            'confidence': ParameterValue(LaunchConfiguration('confidence'), value_type=float),
            'min_hits': ParameterValue(LaunchConfiguration('min_hits'), value_type=int),
            'max_hz': ParameterValue(LaunchConfiguration('max_hz'), value_type=float),
        }],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'world_name',
            default_value='small_warehouse',
            description='Tên world Gazebo, ví dụ small_warehouse hoặc small_house.',
        ),
        DeclareLaunchArgument(
            'map',
            default_value='/home/tuyen/bumperbot_ws/src/map/small_warehouse_sim.yaml',
            description='Đường dẫn tuyệt đối tới file bản đồ .yaml đã lưu.',
        ),
        DeclareLaunchArgument(
            'params_file',
            default_value=PathJoinSubstitution([bringup, 'config', 'nav2_params.yaml']),
            description='Đường dẫn tới file cấu hình tham số Nav2.',
        ),
        DeclareLaunchArgument(
            'headless',
            default_value='false',
            description='Đặt true để chỉ chạy server Gazebo và cảm biến.',
        ),
        DeclareLaunchArgument(
            'rviz',
            default_value='true',
            description='Mở RViz với giao diện Nav2 để đặt mục tiêu 2D Goal Pose.',
        ),
        DeclareLaunchArgument(
            'use_gazebo_odometry',
            default_value='true',
            description='Lấy odometry từ tư thế Gazebo khi chạy điều hướng mô phỏng.',
        ),
        DeclareLaunchArgument(
            'enable_counter',
            default_value='true',
            description='Đặt true để bật node YOLO detect và đếm vật thể theo bản đồ.',
        ),
        DeclareLaunchArgument(
            'yolo_model',
            default_value='/home/tuyen/bumperbot_ws/ModelAI/results/runs/yolo26n_warehouse_gazebo/weights/best.pt',
            description='Đường dẫn tới file trọng số YOLO đã train (best.pt).',
        ),
        DeclareLaunchArgument(
            'checkpoint',
            default_value='',
            description='Đường dẫn tới checkpoint Fast R-CNN / Faster R-CNN (.pt/.pth).',
        ),
        DeclareLaunchArgument(
            'architecture',
            default_value='fasterrcnn_resnet50_fpn',
            description='Kiến trúc cho faster_rcnn_detector (ví dụ: fast_rcnn).',
        ),
        DeclareLaunchArgument(
            'confidence',
            default_value='0.45',
            description='Ngưỡng độ tin cậy tối thiểu để chấp nhận phát hiện.',
        ),
        DeclareLaunchArgument(
            'min_hits',
            default_value='2',
            description='Số lần thấy liên tiếp tối thiểu để chốt đếm 1 vật thể mới.',
        ),
        DeclareLaunchArgument(
            'max_hz',
            default_value='5.0',
            description='Tần số suy luận tối đa mỗi giây.',
        ),
        simulation,
        twist_relay,
        nav2,
        rviz,
        object_counter,
    ])

from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import (
    DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, SetEnvironmentVariable,
)
from launch.conditions import IfCondition, UnlessCondition
import os 
from os import pathsep
from launch.launch_description_sources import PythonLaunchDescriptionSource
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
from launch_ros.parameter_descriptions import ParameterValue
from launch.substitutions import (
    Command, LaunchConfiguration, PathJoinSubstitution, PythonExpression,
)

def generate_launch_description():
    bumperbot_description_dir = get_package_share_directory("bumperbot_description")
    ros_distro=os.environ.get("ROS_DISTRO") # tim ra phien ban ROS dang su dung, de tuong thich voi cac phien ban khac nhau
    is_ignition = "true" if ros_distro == "humble" else "false" # kiem tra xem co phai dang dung ROS2 Humble hay khong, de tuong thich voi cac phien ban khac nhau
    model_arg = DeclareLaunchArgument(
        name="model",
        default_value=os.path.join(bumperbot_description_dir,
                                    "urdf", "bumperbot.urdf.xacro"),
        description="Truyền đường dẫn file urdf vào đây"
    )

    world_name_arg= DeclareLaunchArgument(
        name="world_name",
        default_value="empty",
        description="Tên file world"
    )
    headless_arg = DeclareLaunchArgument(
        name="headless",
        default_value="false",
        description="Đặt true để chỉ chạy server Gazebo và cảm biến.",
    )
    spawn_z_arg = DeclareLaunchArgument(
        "spawn_z", default_value="0.06",
        description="Độ cao ban đầu của robot theo mét trong world Gazebo.",
    )
    use_gazebo_odometry = LaunchConfiguration("use_gazebo_odometry")
    gazebo_odometry_arg = DeclareLaunchArgument(
        "use_gazebo_odometry", default_value="false",
        description="Dùng tư thế của robot trong Gazebo để xuất odometry và TF.",
    )

    world_path = PathJoinSubstitution([
        bumperbot_description_dir,
        "worlds",
        PythonExpression(["'", LaunchConfiguration('world_name'), ".world'"])
    ])

    model_path = str(Path(bumperbot_description_dir).parent.resolve())
    model_path += pathsep + os.path.join(bumperbot_description_dir, "models", "models")

    robot_description = ParameterValue(Command([
        "xacro ", 
        LaunchConfiguration("model"), " is_ignition:=", is_ignition,
        " use_gazebo_odometry:=", use_gazebo_odometry,
    ]), value_type=str)

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        parameters=[{"robot_description": robot_description}, {"use_sim_time": True}]
    )

    gazebo_resource_path = SetEnvironmentVariable(
        name="GZ_SIM_RESOURCE_PATH",
        value= model_path
    )

    ign_resource_path = SetEnvironmentVariable(
    name="IGN_GAZEBO_RESOURCE_PATH",
    value=model_path
    )

    gazebo_server = IncludeLaunchDescription(PythonLaunchDescriptionSource([
        os.path.join(
            get_package_share_directory("ros_gz_sim"), "launch"), "/gz_sim.launch.py"]),
        launch_arguments={
            "gz_args": [world_path, " -v 4 -r -s --headless-rendering"],
        }.items(),
    )
    gazebo_command = ["ign", "gazebo"] if is_ignition == "true" else ["gz", "sim"]
    gazebo_gui = ExecuteProcess(
        cmd=[*gazebo_command, "-g", "-v", "4"],
        condition=UnlessCondition(LaunchConfiguration("headless")),
        output="screen",
    )
    gz_spawn_entity = Node( # dùng để đẩy robot vào bên trong gazebo 
        package="ros_gz_sim",
        executable ="create", 
        output="screen",
        arguments=["-topic", "robot_description", "-name", "bumperbot",
                   "-z", LaunchConfiguration("spawn_z")],

    )

    gz_ros2_bridge = Node( # tao ra một bridge giữa ROS2 và Gazebo, để ROS2 có thể giao tiếp với Gazebo
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/imu@sensor_msgs/msg/Imu[gz.msgs.IMU",
            "/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            "/camera/image_raw@sensor_msgs/msg/Image[gz.msgs.Image",
            "/camera/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
        ],
        remappings=[
            ("/imu", "/imu/out")
        ]
    )
    gazebo_odometry_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        name="gazebo_odometry_bridge",
        condition=IfCondition(use_gazebo_odometry),
        arguments=[
            "/model/bumperbot/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry",
            "/model/bumperbot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V",
        ],
        remappings=[("/model/bumperbot/odometry", "/odom"), ("/model/bumperbot/pose", "/tf")],
    )
    return LaunchDescription([
        model_arg,
        world_name_arg,
        headless_arg,
        spawn_z_arg,
        gazebo_odometry_arg,
        robot_state_publisher,
        gazebo_resource_path,
        ign_resource_path,
        gazebo_server,
        gazebo_gui,
        gz_spawn_entity,
        gz_ros2_bridge,
        gazebo_odometry_bridge,
    ])
'''
SetEnvironmentVariable được sử dụng để thiết lập biến môi trường bên trong Ros2
launch file , nó được sử dụng để cho gazebo biết nơi tìm tài nguyên của robot, ví
dụ như file URDF, mesh stl, ... 
* IncludeLaunchDescription: Để khởi động một file launch này trong file launch hiện
tại , ta cần import class IncludeLaunchDescription từ module launch.actions
'''




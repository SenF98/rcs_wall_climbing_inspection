# Wall Climbing Inspection Onboarding

## 环境

- Ubuntu 22.04
- ROS 2 Humble
- Python 3.10
- `colcon` 与 `vcstool`

## 首次搭建

```bash
mkdir -p ~/wall_climbing_ws/src && cd ~/wall_climbing_ws
git clone <project-repository> src/rcs_wall_climbing_inspection
vcs import src/_deps < src/rcs_wall_climbing_inspection/releases/project/rcs-wall-climbing-inspection.repos
rosdep install --from-paths src --ignore-src -y
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
source install/setup.zsh
```

## 运行

规划节点必须先提供以下服务：

- `/applyPlannerConfig_srv`
- `/generateCoveragePath_srv`

然后启动项目：

```bash
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

数据库中的 `wall_climbing_latest_path` 永远最多保存一行，固定主键为 `1`。

# Wall Climbing Inspection Onboarding

## 环境

- Ubuntu 22.04
- ROS 2 Humble
- Python 3.10
- `colcon` 与 `vcstool`

## Workspace 约定

`rcs_wall_climbing_inspection` Git 仓库根目录就是 Wall workspace。不要再创建
`~/wall_climbing_ws/src/rcs_wall_climbing_inspection` 外层 workspace，也不要从管理目录
`~/code/rcs` 运行 colcon。依赖只导入本仓 `src/_deps/`，构建输出只写入本仓。

## 首次搭建

```bash
mkdir -p ~/code/rcs
cd ~/code/rcs
git clone https://github.com/SenF98/rcs_wall_climbing_inspection.git
cd rcs_wall_climbing_inspection

mkdir -p src/_deps
vcs import src/_deps < releases/project/rcs-wall-climbing-inspection.repos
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

## 切换应用 workspace

Wall、Rail 和 Platform 各自拥有独立的 `build/`、`install/`、`log/`。不要在同一个 shell
叠加 source 多个应用 workspace；切换项目时开启新 shell，先 source ROS 2 underlay，再
进入目标仓库并 source 该仓自己的 `install/setup.zsh`。

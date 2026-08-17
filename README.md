# rcs_wall_climbing_inspection

爬壁机器人覆盖路径规划非标项目仓。项目依赖 `rcs_platform`，只负责六项规划参数、
覆盖路径生成和最新成功路径存储，不在本仓实现规划算法或底盘控制。

本仓库根目录就是 Wall 的独立 colcon workspace。应用源码保留在本仓 `src/`，release
manifest 锁定的 Platform 与接口仓导入本仓 `src/_deps/`，并独立生成 `build/`、`install/`
和 `log/`。Scheduler 不是本 ROS workspace 的构建依赖；交付若包含 Scheduler，应在客户
BOM 中另行 pin 精确 commit 或 delivery tag。

## 功能

- 接收起点、扫描区域和扫描间距参数
- 调用 `/applyPlannerConfig_srv` 应用参数
- 调用 `/generateCoveragePath_srv` 生成 `nav_msgs/Path`
- 只保存最新一条成功路径，失败时保留上一条记录
- 通过 transient-local ROS topic 发布最新成功路径
- 通过 HTTP 生成路径和查询最新路径

## HTTP API

- `POST /rcs/api/v1/wall-climbing/coverage-path/generate`
- `GET /rcs/api/v1/wall-climbing/coverage-path/latest`

## ROS 契约

- `hit_nav_interfaces/srv/ApplyPlannerConfig`
- `hit_nav_interfaces/srv/GenerateCoveragePath`
- `/wall_climbing/coverage_path/latest` (`nav_msgs/msg/Path`，reliable、transient-local、depth 1)

项目不订阅 ROS topic。最新路径仅在成功生成后发布一次；项目启动时如果数据库中
已有最新路径，也会重新发布一次，供后启动的订阅者读取。

## 首次搭建、构建与运行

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
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

不要从外层 `~/code/rcs` 管理目录运行 colcon。切换到 Rail 或 Platform 时开启新 shell，
不要叠加 source 不同应用 workspace 的 install。

## Core / Platform 版本升级

当前交付组合为 Wall `0.1.0`、Platform `0.4.0`、Core `0.8.0`。升级 Core 时必须先在
`rcs_platform` 完成测试、提交和 `platform/vX.Y.Z` tag，再同时更新本仓 release `.repos` 的
完整 SHA、BOM 的 Platform/Core 映射和 compatibility 的 semver 范围。`test_version.py` 会阻止
三份元数据漂移。交付 tag 使用 `wall/vX.Y.Z`，tag 发布后不移动。

Core `0.8.0` 改变站点参数数据库 schema；从 Core `0.7.x` 及更早版本升级必须重新
provision，不支持原地 migration。依赖验证始终从本仓 manifest 重建 `src/_deps`，不提交
symlink，也不在 `_deps` 中修改 Core。

## 验证

```bash
cd src/rcs_wall_climbing_inspection
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q test
pyright --project pyrightconfig.json
ruff check --no-cache rcs_wall_climbing_inspection test
```

## IDE / Pyright

直接打开本仓库根目录作为 IDE/Pylance 的项目根，并使用根目录的 `pyrightconfig.json`；不要打开管理目录 `~/code/rcs` 代替本仓库，也不要把并列的 Platform checkout 加入分析路径。

从本仓库根运行：

```bash
pyright --project pyrightconfig.json
```

配置会解析本仓源码、release manifest 导入到 `src/_deps/` 的 Platform，以及本仓 `install/` 中生成的接口包。`src/_deps/rcs_platform` 是当前应用 release pin 的依赖快照；如果其中不存在某个 Core 符号（例如某些版本没有 `CoreRuntime`），这是版本/API 差异，不通过 IDE 配置伪造兼容导出。

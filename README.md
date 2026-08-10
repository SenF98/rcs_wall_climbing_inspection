# rcs_wall_climbing_inspection

爬壁机器人覆盖路径规划非标项目仓。项目依赖 `rcs_platform`，只负责六项规划参数、
覆盖路径生成和最新成功路径存储，不在本仓实现规划算法或底盘控制。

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

## 构建与运行

```bash
vcs import src/_deps < releases/project/rcs-wall-climbing-inspection.repos
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
source install/setup.zsh
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

## 验证

```bash
cd src/rcs_wall_climbing_inspection
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q test
pyright --project pyrightconfig.json
ruff check --no-cache rcs_wall_climbing_inspection test
```

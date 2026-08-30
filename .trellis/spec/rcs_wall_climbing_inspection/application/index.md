# Wall-Climbing Application

## Applies To

`rcs_wall_climbing_inspection/src/rcs_wall_climbing_inspection`。该项目只拥有六项规划输入、
外部规划 ROS adapter、最新成功路径持久化/发布和对应 HTTP API，不实现规划算法或底盘控制。

## Read Before Editing

- [ROS, HTTP And Persistence](./ros-http-and-persistence.md)
- [Quality](./quality.md)
- [Compatibility And Release](../../guides/compatibility-and-release.md)

## Pre-Development Checklist

- [ ] ROS imports 保持在 `application.py`、`planner_gateway.py`、`path_publisher.py` adapter 边界。
- [ ] 只 import Core 的 `main`、`project` 和 `extensions.*` public API。
- [ ] 保持“失败不覆盖上一条成功路径”的 service transaction 顺序。
- [ ] 检查 service/topic 名称、QoS、HTTP prefix 与 compatibility.yaml。
- [ ] schema 变化记录重新 provision 要求。

## Quality Check

按 [Quality](./quality.md) 运行 architecture、service、HTTP contract、publisher、query tests，
再运行 Pyright basic、Ruff 和 colcon build。

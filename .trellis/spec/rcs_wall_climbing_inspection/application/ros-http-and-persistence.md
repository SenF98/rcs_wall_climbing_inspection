# ROS, HTTP And Persistence

## Application Lifecycle

`WallClimbingApplication.start()` 创建项目 schema、planner gateway、latest-path publisher 和
`CoveragePathService`；数据库有历史成功路径时启动即重新发布。`stop()` 对称销毁 client 和
publisher。每进程只组合一个项目。

## ROS Adapter Contract

- `/applyPlannerConfig_srv`：应用 `PlannerConfig`；
- `/generateCoveragePath_srv`：生成 `nav_msgs/Path`；
- `/wall_climbing/coverage_path/latest`：reliable、transient-local、depth 1；
- ROS imports 只允许在 `application.py`、`planner_gateway.py`、`path_publisher.py`，由
  `test/test_architecture.py` 强制。

`planner_gateway.py` 把 Pydantic input 显式转换为 generated ROS type，并把 unavailable、timeout、
failed 统一转为 Core dependency error。不要让 generated type 进入 router/service/model。

## Service Ordering

`CoveragePathService.generate()` 在 generation lock 内按顺序：

1. 调外部 planner；
2. 拒绝空路径；
3. 原子替换数据库中的 singleton latest path；
4. 只在持久化成功后发布。

任何 ROS 失败都必须保留上一条成功记录。不能先删除/覆盖旧记录再等待 planner，也不能在失败
时发布空路径。参考 `service.py`、`test/test_service.py`。

## Persistence

`wall_climbing_latest_path` 固定主键 `1`，最多一行；正尺寸和 pose count 由 DB constraints 与
Pydantic 输入共同保证。`replace_latest_path()` 使用 ORM transaction 原子更新，序列化/反序列化
集中在 `queries.py`。

## HTTP Contract

- `POST /rcs/api/v1/wall-climbing/coverage-path/generate`
- `GET /rcs/api/v1/wall-climbing/coverage-path/latest`

router 只调用 `CoveragePathService` 并使用 Core `ResponseModel/success`。尺寸必须为正；无最新路径
时保持既有成功 envelope 语义。参考 `router.py`、`test/test_http_contract.py`。

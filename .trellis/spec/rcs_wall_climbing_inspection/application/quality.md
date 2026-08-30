# Quality

## Workspace Provisioning

依赖是 submodule，fresh checkout 只需递归 populate：

```bash
git submodule update --init --recursive
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
```

`--recursive` 是必需的：`src/rcs_platform` 自己还带 `src/hit_nav_interfaces` 和
`src/vcu_interfaces` 两层。漏掉它会得到空的 interfaces 目录和 colcon 缺包报错。

依赖必须来自本仓 gitlink，不能用并列的 Platform 开发仓或另一个应用 install 替代。

## Verification Commands

在 fresh shell 中只 source ROS underlay 与 Wall 自己的 install，再从管理目录进入 ROS package：

```bash
source /opt/ros/humble/setup.zsh
source rcs_wall_climbing_inspection/install/setup.zsh
cd rcs_wall_climbing_inspection/src/rcs_wall_climbing_inspection
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q test
pyright --project pyrightconfig.json
ruff check --no-cache rcs_wall_climbing_inspection test
```

Pyright 的 project path 必须解析本仓 `src/rcs_platform` 和本仓 `install/` 中生成的
interface types；不得回退到并列的 Platform 开发 checkout 或旧顶层 aggregate install。

该 package 当前 Pyright 模式是 `basic`；不要在无独立类型治理任务时把 spec 写成 strict 已启用。
ROS generated types 的局部未知类型通过文件级 directive 处理。

## Required Test Selection

- 架构/import 变化：`test/test_architecture.py`
- 业务顺序/失败语义：`test/test_service.py`
- ROS 转换/timeout：planner gateway tests（增加新 adapter 时补齐）
- topic/QoS/恢复发布：`test/test_path_publisher.py`
- HTTP input/envelope：`test/test_http_contract.py`
- singleton/schema/query：`test/test_queries.py`
- release metadata：`test/test_version.py`

## Integration Build

从 Wall 仓库根运行：

```bash
cd ~/code/rcs/rcs_wall_climbing_inspection
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
```

真实 planner service 集成验证需要先启动 README 列出的两个 ROS services。

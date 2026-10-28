# rcs_wall_climbing_inspection

爬壁机器人覆盖路径规划非标项目仓。项目依赖 `rcs_platform`，只负责六项规划参数、
覆盖路径生成和最新成功路径存储，不在本仓实现规划算法或底盘控制。

本仓库根目录就是 Wall 的独立 colcon workspace。应用源码保留在本仓 `src/`，Platform 以
git submodule 锁定在 `src/rcs_platform`（接口仓随 Platform 递归带入），并独立生成
`build/`、`install/` 和 `log/`。Scheduler 不是本 ROS workspace 的构建依赖；交付若包含
Scheduler，应在客户 BOM 中另行 pin 精确 commit 或 delivery tag。

## 功能

- 接收起点、扫描区域和扫描间距参数
- 调用 `/applyPlannerConfig_srv` 应用参数
- 调用 `/generateCoveragePath_srv` 生成 `nav_msgs/Path`
- 只保存最新一条成功路径，失败时保留上一条记录
- 通过 transient-local ROS topic 发布最新成功路径
- 通过 HTTP 生成路径和查询最新路径
- 通过 Platform 统一重定位接口发布 `/initialpose`

## HTTP API

- `POST /rcs/api/v1/wall-climbing/coverage-path/generate`
- `GET /rcs/api/v1/wall-climbing/coverage-path/latest`
- `POST /rcs/api/v1/robot/global-localization`（前端 main 使用的统一入口）
- `POST /rcs/api/v1/wall-climbing/localization/initial-pose`（保留的旧入口）

重定位发布 `geometry_msgs/msg/PoseWithCovarianceStamped` 到 `/initialpose`。
统一入口支持局部初始位姿：`use_global_localization: false`，或省略该字段。
请求全局搜索（`true`）返回 400；该话题协议无法表达全局搜索。
统一请求中的 `layer_id`（也接受 `layerId`）由 Wall 兼容接收，不参与话题发布校验，
也不执行切图；`/initialpose` 消息没有对应字段。无需配置 `WALL_LOCALIZATION_LAYER_ID`，
旧配置即使保留也不再读取。
没有发现话题订阅者时返回 503；成功返回的 `data.status: published` 只表示消息已发布，
不表示定位已收敛。前端 main 暂仍显示“重定位成功”，应按此提交语义理解。

## ROS 契约

- `hit_nav_interfaces/srv/ApplyPlannerConfig`
- `hit_nav_interfaces/srv/GenerateCoveragePath`
- `/wall_climbing/coverage_path/latest` (`nav_msgs/msg/Path`，reliable、transient-local、depth 1)
- `/initialpose` (`geometry_msgs/msg/PoseWithCovarianceStamped`，reliable、volatile、depth 10)

项目不订阅 ROS topic。最新路径仅在成功生成后发布一次；项目启动时如果数据库中
已有最新路径，也会重新发布一次，供后启动的订阅者读取。

## 首次搭建、构建与运行

```bash
mkdir -p ~/code/rcs
cd ~/code/rcs
git clone --recurse-submodules https://github.com/SenF98/rcs_wall_climbing_inspection.git
cd rcs_wall_climbing_inspection

# 已 clone 但漏了 --recurse-submodules
git submodule update --init --recursive

rosdep install --from-paths src --ignore-src -y
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
source install/setup.zsh
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

不要从外层 `~/code/rcs` 管理目录运行 colcon。切换到 Rail 或 Platform 时开启新 shell，
不要叠加 source 不同应用 workspace 的 install。

## Core / Platform 版本升级

当前源码组合为 Wall `0.4.2`、Platform/Core `0.18.2`，Project API `5`、Core schema `9`、
VCU interfaces `2.0.0`。从 Wall `0.3.0` 及更早版本升级时，不能直接复用旧数据库或旧 VCU；
部署前必须按 [升级步骤](docs/platform-upgrade-0.18.1.md) 备份、导出真实操作码，
确认 VCU 2.0 联调通过并重新 provision 数据库。`0.4.1` 到 `0.4.2` 仅修复话题重定位的
层号限制，不需要再次迁移数据库或升级 Platform。

操作码不再由 Core 数据库管理。部署可以设置 `WALL_OPERATION_CATALOG_PATH` 指向确认过的
完整 JSON 目录，由 Wall 以 transient-local 方式发布到 `/common/opcode_schema_json`；
未设置时由外部节点发布，收到目录前 Core 操作码相关接口返回 503。不要同时启动两个
发布不同目录的节点。本仓不内置猜测的旧码或轨道巡检目录。

升级 Platform/Core 时必须先在
`rcs_platform` 同步 `version.py` 与 `package.xml`，完成测试、提交并创建同版本
`vX.Y.Z` tag；再把本仓 submodule 更新到该发布 commit：

```bash
git -C src/rcs_platform fetch origin --tags
git -C src/rcs_platform checkout vX.Y.Z
git submodule update --init --recursive   # 同步 Platform 自己的接口 pin
git add src/rcs_platform
```

若 Core 的 API semver 范围变化，同步 compatibility；`test_version.py` 会校验实际 checkout
的 Core 版本落在声明范围内。已有交付 tag（如 `v0.3.0`）发布后不移动。

声明 SemVer、Git tag 和 gitlink 记录的不可变 commit pin 是三个不同视图。用
`git submodule status --recursive` 查看当前 pin 及其对应 tag。

Core `0.10.1` 的 schema 4 到本版 schema 9 没有受支持的原地迁移路径，必须重新
provision，不能仅修改版本号绕过检查。不要在 `src/rcs_platform` 中修改 Core——submodule 处于 detached
HEAD，就地提交不会进入任何分支。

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

配置会解析本仓源码、submodule 锁定在 `src/` 的 Platform，以及本仓 `install/` 中生成的接口包。`src/rcs_platform` 是当前应用 release pin 的依赖快照；如果其中不存在某个 Core 符号（例如某些版本没有 `CoreRuntime`），这是版本/API 差异，不通过 IDE 配置伪造兼容导出。

## ARM64 deb 打包

推送 `vX.Y.Z` tag 会触发 `.github/workflows/build-deb-arm64.yml`，
在 GitHub 原生 ARM64 runner 上构建 deb 并上传到对应的 GitHub Release。
不用 Docker + QEMU 交叉构建：原生 runner 直接产出 arm64 产物，而且用的容器镜像
与 `ci.yml` 一致，打包和测试共享同一个环境定义。

源码里的版本声明是权威，tag 只做核对：

```bash
./scripts/check-release-version.sh v0.4.0   # 打印 0.4.0 或非零退出
```

打包契约集中在 `packaging/package.env`，构建逻辑在 `scripts/`：

| 脚本 | 职责 |
| --- | --- |
| `check-release-version.sh` | tag 与源码声明版本必须一致 |
| `validate-package-config.sh` | 打包配置自身的完整性 |
| `resolve-deb-deps.py` | ROS 依赖 → apt 名；**排除** `python3-*` |
| `pack-deb.sh` | 从 `install/` 加离线 wheelhouse 打包 |
| `verify-deb.sh` | 校验成品的元数据、文件布局和 wheelhouse |

### 包是自包含的

这个 deb 里带着本仓 `src/rcs_platform` submodule 里那份 Core、两个接口子模块及
`slam_center_msgs`，装到 `/opt/rcs/wall`。它不依赖先装 `rcs-platform`，也不与之冲突：
dpkg 的冲突判定只看文件路径，三个组件的前缀互不相同，实测文件零重叠。

### 离线安装

目标机器不联网，所以运行时 Python 依赖以预编译 arm64 wheel 打进包内
(`/opt/rcs/wall/wheelhouse`)，`postinst` 用 `pip install --no-index` 从本地安装。
`--only-binary=:all:` 让缺少预编译 wheel 变成构建期失败，而不是把需要编译的
sdist 发到没有工具链的机器上。

依赖来源是分开的：ROS 包走 apt (`Depends:`)，Python 包走 wheelhouse。
`python3-*` 绝不进 `Depends:` —— apt 的版本跨了 breaking 大版本，
`verify-deb.sh` 会拦下任何漏进去的 `python3-*`。

```bash
sudo apt install ./rcs-wall-climbing-inspection_0.4.0_arm64.deb
source /opt/rcs/wall/setup.bash
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

# Wall 0.4.2 / Platform 0.18.2 升级

本文件是本次执行方案。此前的 `platform-upgrade-0.10.1-to-0.18.0.md` 是历史评估，
不代表本次最终选择。上游 `v0.18.2` 在 2026-10-28 发布，锁定提交为 `398537c`；
重定位扩展先在同级 Platform 源仓库提交和推送，再由 Wall 拉取更新。
不依赖浮动的 main，不移动旧交付 tag。

## 变更与上线门槛

| 项目 | 旧交付 | 本次源码 |
| --- | --- | --- |
| Wall | 0.3.0 | 0.4.2 |
| Platform/Core | 0.10.1 | 0.18.2 |
| Project API | 3 | 5 |
| 数据库 schema | 4 | 9 |
| vcu_interfaces | 1.0.0 | 2.0.0 |
| 操作码来源 | operation_config 表 / HTTP CRUD | ROS 完整目录快照 / 只读 HTTP |

Wall 新增 API 5 的空参数资源声明，规划、最新路径和旧重定位入口保持兼容。
0.4.1 将话题重定位接入 Platform 统一入口，并增加订阅者及模式校验。
0.4.2 移除 0.4.1 额外引入的地图层号限制及环境变量要求；Platform 仍固定为 0.18.2，
从 0.4.1 升级无需再次迁移数据库。
Core 新增依赖 `slam_center_msgs`；离线 wheelhouse 新增 `numpy` 和 `lz4`。
0.18.1 按 PCD 规范解码 LZF，保留 LZ4 兼容读取旧文件。

上线必须由部署负责人确认：真实操作码已导出和审核；VCU 已按新消息重编译并联调；
旧站点、任务、楼层和地图数据如仍需使用，已有单独转换方案。代码测试通过不能代替这些确认。

## 1. 备份与导出（在旧服务停止后）

下面路径是默认值，先核对车上的实际配置。不要在开发机上替车端操作数据库。

```bash
DB="$HOME/data/rcs/v2/wall_climbing_inspection/db/rcs.db"
BACKUP="$HOME/wall-upgrade-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"
# SQLite backup 同时处理可能残留的 WAL，不用运行中 cp 单个 db 文件。
sqlite3 "$DB" ".backup '$BACKUP/rcs.db'"
sqlite3 "$BACKUP/rcs.db" 'PRAGMA table_info(operation_config);'
sqlite3 -json "$BACKUP/rcs.db" \
  'SELECT id, operation_code, operation_name, description,
          params_schema_json AS params_schema
     FROM operation_config ORDER BY operation_code;' \
  > "$BACKUP/operation-config-export.json"
```

此导出适用于 schema 4 的 `params_schema_json` 列；更早的 `params_json` 位置参数库不能
直接转换。还要备份实际配置和地图目录，保留旧 deb 及对应 VCU 程序用于联合回退。

## 2. 将真实操作码转成目录

导出 JSON 顶层是数组，`params_schema` 仍是字符串。逐条用 JSON 解析它，并为每条操作码
补充经 VCU/前端确认的稳定英文 `operation_enum`，最后包成 `{"operations": [...]}`。
不得根据 operation_code 猜测 enum，不得把轨道的 80/81/82/83 定义套用到 Wall。

目录每条记录需要：

- `id`、`operation_code`：整数，各自唯一。
- `operation_name`、`operation_enum`：字符串，enum 唯一且后续保持稳定。
- `description`：字符串或 null，可省略。
- `params_schema`：自包含 Draft 7 对象，根 `type: object`、
  `additionalProperties: false`，不允许 `$ref`。

完整目录保存在部署配置目录，例如 `/etc/rcs/wall/operation_schemas.json`，不放在
`/opt/rcs/wall` 的包文件中，以免升级覆盖客户数据。没有实际操作码时由部署方决定目录
内容，本仓不默认发布空快照来掩盖缺失配置。

## 3. 选择一个目录发布者

让 Wall 发布时，在启动环境中设置：

```bash
export WALL_OPERATION_CATALOG_PATH=/etc/rcs/wall/operation_schemas.json
source /opt/rcs/wall/setup.bash
ros2 run rcs_wall_climbing_inspection rcs_wall_climbing_inspection
```

systemd 部署在服务的 `Environment=` / `EnvironmentFile=` 中设置同一个变量；
交互 shell 的 export 不会自动传给 systemd。目录在启动时读取、校验并发布一次，
QoS 是 KEEP_LAST(1)、RELIABLE、TRANSIENT_LOCAL，修改文件后重启 Wall。
目录文件不可读或内容无效时启动失败，并释放已创建资源。

若已有 VCU/配置节点发布 `/common/opcode_schema_json`，不设置该变量，并确保外部节点
采用相同消息和 QoS；避免两个发布者发送不同快照。Core 在收到合法目录前返回 503，
不会从旧 operation_config 表恢复目录。检查 `GET /rcs/api/v1/operation-configs` 的
实际结果，不能仅凭 Wall 进程启动成功判定部署完成。

## 4. 数据库重新 provision

从 schema 4 到 9 无受支持的原地迁移路径。停止旧服务、完成备份与导出后，将旧数据库
及其 WAL/SHM 作为一组保留在备份目录，使新服务能在原配置路径创建空库。
不要在旧库上运行仅支持 schema 7→8→9 的迁移脚本，也不要修改 core_schema_version
假装升级完成。核对新库 `core_schema_version` 的 version 是 9。

`wall_climbing_latest_path` 可重新生成；如必须保留，可在新库建表后停服务，单独转换
这一张表。其他数据需要单独 ETL：site_info 的 dir/layer 已删除，站点参数必须匹配
新目录中的命名参数 schema，SiteNature 7/8 语义及楼层地图目录也已变化。

## 5. VCU 联合升级

- 用 Platform 锁定的 `vcu_interfaces 2.0.0`、`hit_nav_interfaces 1.0.0` 重编译 VCU。
- `/vcu/task_lists` 的元素改为 `hit_nav_interfaces/TaskStruct`，旧 TaskStruct 被删除。
- 核对 `name=0`、`pose.x/y/theta`、`operate`、JSON `param`、`TaskStatus`；
  不再依赖旧 point_num 或来自 layer 的 theta。
- `/vcu/task_control`、`/vcu/task_query`、手动速度控制、状态订阅仍需做回归联调。
- 前端如使用操作码 POST/PATCH/DELETE、站点 dir/layer 或旧 TaskInfo，需同步适配。

## 6. 统一重定位入口

前端 main 调用 `POST /rcs/api/v1/robot/global-localization`。Wall 启动时向 Platform
注册话题后端，将局部重定位请求发布到 `/initialpose`，不会调用 `/slam/set_map`。
前端应选择对应底图并使用“局部重定位”；
`use_global_localization: false` 或省略该字段时发布初始位姿，显式 `true` 返回 400。
`layer_id`（也接受 `layerId`）为统一请求的兼容字段，Wall 不用它校验或切换地图；
只将 `x、y、theta` 转换为 `map` 坐标系下的初始位姿。
不再需要 `WALL_LOCALIZATION_LAYER_ID`，已有设置会被忽略。
Platform 默认 `/slam/set_map` 服务后端仍保留原有层号处理，不受此修复影响。

没有发现 `/initialpose` 订阅者时，统一入口及保留的旧入口都返回 503。
成功响应保留 `data.success: true`，并给出 `status: published`、`transport: topic`、
`target: /initialpose`。消息已发布不代表定位已完成，也不保证订阅端已处理消息。
当前前端 main 的成功提示尚未根据提交状态区分，需要在测试时结合定位反馈判断。

## 7. 源码验证与回退

所有代码改动完成后集中执行：

```bash
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-up-to rcs_wall_climbing_inspection
source install/setup.bash
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest src/rcs_wall_climbing_inspection/test -q
pyright --project pyrightconfig.json
ruff check --no-cache src/rcs_wall_climbing_inspection
./scripts/validate-package-config.sh
./scripts/check-release-version.sh v0.4.2
```

ARM64 成品还需走原生 ARM64 CI 的 wheelhouse 和 verify-deb 校验。回退时停止新服务，
恢复旧 Wall deb、旧配置、备份数据库/地图及旧 VCU；不可让旧 Core 打开新 schema 9 库。

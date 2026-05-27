# 生产环境运维指南 (Tmux + GPU 监控)

基于你的 256 核 + RTX 5090 硬件，建议使用以下方式进行日常运维和负载监控。

## 1. 启动服务
在服务器 `backend` 目录下运行：
```bash
docker-compose up -d --build
```

## 2. 使用 Tmux 分屏监控 (推荐)
为了在关闭 SSH 窗口后依然能保持监控，请使用以下 `tmux` 组合：

1.  **创建/进入会话**：
    ```bash
    tmux attach -t rnai || tmux new -s rnai
    ```
2.  **分屏操作** (常用的快捷键)：
    *   `Ctrl + B` 然后按 `%`：左右分屏。
    *   `Ctrl + B` 然后按 `"`：上下分屏。
    *   `Ctrl + B` 然后按 `方向键`：切换窗口。

3.  **建议布局**：
    *   **窗口 1 (日志)**：`docker logs -f rnai-backend`
    *   **窗口 2 (GPU)**：`nvidia-smi -l 1` (每秒刷新一次显卡状态)
    *   **窗口 3 (命令行)**：用于临时进入容器或执行维护脚本。

## 3. 实时 GPU 监控
由于 5090 性能极强，你可以通过以下命令在容器内确认 GPU 是否被正确调用：
```bash
docker exec -it rnai-backend nvidia-smi
```

---

## 4. 常见维护操作

### 重启后端服务 (不重建容器)
```bash
docker restart rnai-backend
```

### 进入容器内部进行调试
```bash
docker exec -it rnai-backend /bin/bash
```

### 查看 Supervisor 状态
```bash
docker exec -it rnai-backend supervisorctl status
```

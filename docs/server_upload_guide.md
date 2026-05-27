# 🚀 RNAi 数据库全栈部署与上线手册 (2026 版)

本指南旨在指导你将已经优化好的 RNAi 数据库系统（包含重构后的目录结构）完整部署到生产服务器（256 核 + RTX 5090）。

---

## 🏗️ 整体部署方案 (Architecture Overview)

*   **前端**：使用 Quasar 打包为静态资源，通过宝塔面板（Nginx）直接托管。
*   **后端**：封装在 Docker 容器中，暴露 `5000` 端口，由 Nginx 进行反向代理。
*   **通信**：前端访问 `/api` 路径，Nginx 将其转发至本地 `127.0.0.1:5000`。
*   **数据**：数据库文件 `rnai.db` 与图片文件夹 `public/picture` 通过物理路径映射实现持久化。

---

## 第一阶段：前端构建与同步 (Frontend)

1.  **本地打包**：
    在项目根目录下执行：
    ```bash
    pnpm run build
    ```
    > 打包完成后，你会得到一个 `dist/spa` 文件夹，这就是你最终要上传的网页。

2.  **上传至服务器**：
    *   在宝塔面板创建一个新的静态网站（例如 `rnai-db.com`）。
    *   将本地 `dist/spa` 文件夹下**所有的内容**（包括 `index.html`, `js`, `css`, `picture` 等）上传到该网站的根目录下（通常是 `/www/wwwroot/你的域名/`）。

---

## 第二阶段：后端 Docker 部署 (Backend)

1.  **上传后端源码**：
    将项目中的 `backend/` 文件夹整体上传到服务器的一个独立目录（例如 `/www/wwwroot/rnai_backend/`）。

2.  **环境配置 (`.env`)**：
    在服务器的 `backend/` 目录下创建或修改 `.env` 文件：
    ```env
    DEEPSEEK_API_KEY=你的实际密钥
    FLASK_ENV=production
    ```

3.  **启动容器**：
    在服务器 `backend/` 目录下执行：
    ```bash
    docker-compose up -d --build
    ```
    > [!TIP]
    > **GPU 确认**：启动后，运行 `docker exec -it rnai-backend nvidia-smi` 确认显卡是否已正确挂载。

---

## 第三阶段：Nginx 反向代理配置 (Networking)

为了让前端能够访问到后端接口，你需要在宝塔面板的 **“网站设置” -> “反向代理”** 中添加一条规则：

*   **代理名称**：`api_proxy`
*   **目标 URL**：`http://127.0.0.1:5000`
*   **发送域名**：`$host`
*   **内容替换**：无
*   **配置生效后**：所有发送到 `你的域名/api` 的请求，都会被自动转交给 Docker 里的后端处理。

---

## 第四阶段：日常运维与监控 (Operations)

为了充分利用你的 RTX 5090 性能并保持系统稳定，建议使用 **Tmux** 进行持续监控：

1.  **进入监控会话**：
    ```bash
    tmux attach -t rnai || tmux new -s rnai
    ```

2.  **推荐分屏布局**：
    *   **左屏**：监控后端实时日志：`docker logs -f rnai-backend`
    *   **右上**：监控显卡负载：`nvidia-smi -l 1`
    *   **右下**：执行数据维护脚本（见 `docs/data_maintenance.md`）。

---

## ⚡ 常见问题排查 (Troubleshooting)

*   **前端报 404**：检查浏览器里的请求地址，确认是否带了正确的 `/api` 前缀。
*   **前端报 502/504**：说明 Nginx 代理生效了，但后端挂了。请检查 Docker 日志确认报错原因。
*   **上传图片不显示**：
    *   **本地开发**：图片应放在 `public/picture/`。
    *   **生产环境**：确保服务器上 `rnai.db` 映射路径正确，并确认 `public/picture` 文件夹已同步上传。

---

> [!IMPORTANT]
> **更新代码后**：
> *   若是前端修改：重新 `build` 并覆盖 `dist/spa` 内容。
> *   若是后端修改：执行 `docker-compose restart rnai-backend`。如果修改了 `requirements.txt` 或 `Dockerfile`，则需要重新 `up --build`。
